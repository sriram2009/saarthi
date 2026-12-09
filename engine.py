"""SAARTHI rules. No GPS: location comes only from stop codes in reports."""
from datetime import datetime, timedelta
from .models import db, Stop, Bus, Reporter, Subscriber, Sighting, Outbox

CORROBORATE_WINDOW = timedelta(minutes=10)
MIN_SPEED_RATIO = 0.40
RATE_LIMIT = 5
RATE_WINDOW = timedelta(hours=1)
DUPLICATE_WINDOW = timedelta(minutes=10)
TRIP_RESET = timedelta(hours=3)   # a verified sighting older than this starts a new trip
SCORE_PENALTY = 20


def _stops():
    return Stop.query.order_by(Stop.seq).all()


def valid_codes():
    return ", ".join(s.code for s in _stops())


def travel_minutes(a: Stop, b: Stop) -> int:
    lo, hi = sorted((a.seq, b.seq))
    return sum(s.mins_from_prev for s in _stops() if lo < s.seq <= hi)


def send(phone, body):
    db.session.add(Outbox(phone=phone, body=body))


def last_verified(bus_code, now):
    s = (Sighting.query.filter_by(bus_code=bus_code, status="verified")
         .order_by(Sighting.created_at.desc()).first())
    if s and now - s.created_at > TRIP_RESET:
        return None
    return s


def handle_sms(phone, text, now=None):
    now = now or datetime.utcnow()
    parts = (text or "").strip().upper().split()
    if not parts:
        return reply(phone, "Send JOIN <STOP>, BUS <bus> <STOP> or STATUS <STOP>.")
    cmd = parts[0]
    if cmd == "JOIN" and len(parts) == 2:
        return join(phone, parts[1])
    if cmd == "BUS" and len(parts) == 3:
        return report(phone, parts[1], parts[2], "sms", now)
    if cmd == "STATUS" and len(parts) == 2:
        return reply(phone, status_text(parts[1], now))
    return reply(phone, "Unknown command. Send JOIN <STOP>, BUS <bus> <STOP> or STATUS <STOP>.")


def reply(phone, body):
    send(phone, body)
    db.session.commit()
    return body


def join(phone, code):
    stop = Stop.query.filter_by(code=code).first()
    if not stop:
        return reply(phone, f"Unknown stop {code}. Valid codes: {valid_codes()}")
    sub = Subscriber.query.filter_by(phone=phone).first()
    if sub:
        sub.stop_code = code
    else:
        db.session.add(Subscriber(phone=phone, stop_code=code))
    return reply(phone, f"Registered at {stop.name} ({code}). You will get bus updates by SMS.")


def missed_call(phone, called_number, now=None):
    now = now or datetime.utcnow()
    stop = Stop.query.filter_by(call_number=called_number).first()
    if not stop:
        return "ignored: unknown number"
    rep = Reporter.query.filter_by(phone=phone).first()
    bus = rep.bus_code if rep and rep.bus_code else None
    if not bus:
        # Missed call from a non-conductor: treat as a status request (call-back SMS).
        return reply(phone, status_text(stop.code, now))
    return report(phone, bus, stop.code, "call", now)


def _reject(phone, bus, code, channel, now, reason, penalise=False):
    db.session.add(Sighting(bus_code=bus, stop_code=code, phone=phone, channel=channel,
                            status="rejected", reason=reason, created_at=now))
    if penalise:
        rep = Reporter.query.filter_by(phone=phone).first()
        if not rep:
            rep = Reporter(phone=phone, role="public", score=100)
            db.session.add(rep)
        rep.score = max(0, (rep.score or 100) - SCORE_PENALTY)
    return reply(phone, f"Report not accepted: {reason}")


def report(phone, bus_code, code, channel="sms", now=None):
    now = now or datetime.utcnow()
    stop = Stop.query.filter_by(code=code).first()
    if not stop:
        return reply(phone, f"Unknown stop {code}. Valid codes: {valid_codes()}")
    if not Bus.query.filter_by(code=bus_code).first():
        return reply(phone, f"Unknown bus {bus_code}.")

    recent = Sighting.query.filter(Sighting.phone == phone,
                                   Sighting.created_at > now - RATE_WINDOW).count()
    if recent >= RATE_LIMIT:
        return reply(phone, "Too many reports. Please try again later.")

    dup = Sighting.query.filter(Sighting.phone == phone, Sighting.bus_code == bus_code,
                                Sighting.stop_code == code, Sighting.status != "rejected",
                                Sighting.created_at > now - DUPLICATE_WINDOW).first()
    if dup:
        return reply(phone, "Already received. Thank you.")

    last = last_verified(bus_code, now)
    if last:
        last_stop = Stop.query.filter_by(code=last.stop_code).first()
        if stop.seq < last_stop.seq:
            return _reject(phone, bus_code, code, channel, now, "bus already passed this stop")
        if stop.seq == last_stop.seq:
            return reply(phone, "Already received. Thank you.")
        usual = travel_minutes(last_stop, stop)
        elapsed = (now - last.created_at).total_seconds() / 60
        if elapsed < MIN_SPEED_RATIO * usual:
            return _reject(phone, bus_code, code, channel, now,
                           "bus could not travel that fast", penalise=True)

    rep = Reporter.query.filter_by(phone=phone).first()
    trusted = rep is not None and rep.role in ("conductor", "volunteer")
    s = Sighting(bus_code=bus_code, stop_code=code, phone=phone, channel=channel,
                 status="pending", created_at=now)
    db.session.add(s)

    if trusted:
        s.status = "verified"
        db.session.flush()
        notify(bus_code, stop, now)
        return reply(phone, f"Thank you. Bus {bus_code} at {stop.name} verified.")

    other = Sighting.query.filter(Sighting.bus_code == bus_code, Sighting.stop_code == code,
                                  Sighting.status == "pending", Sighting.phone != phone,
                                  Sighting.created_at >= now - CORROBORATE_WINDOW).all()
    if other:
        for o in other:
            o.status = "verified"
        s.status = "verified"
        db.session.flush()
        notify(bus_code, stop, now)
        return reply(phone, f"Thank you. Bus {bus_code} at {stop.name} verified.")
    return reply(phone, "Thank you. Waiting for one more person to confirm.")


def eta_minutes(bus_code, target: Stop, now):
    last = last_verified(bus_code, now)
    if not last:
        return None, None
    seen = Stop.query.filter_by(code=last.stop_code).first()
    if target.seq < seen.seq:
        return seen, -1
    mins = travel_minutes(seen, target) - (now - last.created_at).total_seconds() / 60
    return seen, max(0, round(mins))


def notify(bus_code, seen_stop, now):
    for sub in Subscriber.query.all():
        target = Stop.query.filter_by(code=sub.stop_code).first()
        if target and target.seq > seen_stop.seq:
            mins = travel_minutes(seen_stop, target)
            send(sub.phone, f"Bus {bus_code} seen at {seen_stop.name} {now:%H:%M}. "
                            f"Reaches {target.name} in about {mins} min.")


def status_text(code, now=None):
    now = now or datetime.utcnow()
    target = Stop.query.filter_by(code=code).first()
    if not target:
        return f"Unknown stop {code}. Valid codes: {valid_codes()}"
    lines = []
    for bus in Bus.query.order_by(Bus.code).all():
        seen, mins = eta_minutes(bus.code, target, now)
        if seen is None:
            lines.append(f"Bus {bus.code}: no recent report")
        elif mins == -1:
            lines.append(f"Bus {bus.code}: already passed {target.name}")
        else:
            lines.append(f"Bus {bus.code}: last seen {seen.name}, ~{mins} min to {target.name}")
    return "; ".join(lines)


def snapshot(now=None):
    now = now or datetime.utcnow()
    stops = _stops()
    buses = []
    for bus in Bus.query.order_by(Bus.code).all():
        last = last_verified(bus.code, now)
        buses.append({"code": bus.code, "name": bus.name,
                      "last_stop": last.stop_code if last else None,
                      "seen_at": last.created_at.isoformat() + "Z" if last else None,
                      "etas": {s.code: eta_minutes(bus.code, s, now)[1] for s in stops}})
    return {"stops": [{"code": s.code, "name": s.name, "lat": s.lat, "lng": s.lng,
                       "call_number": s.call_number} for s in stops],
            "buses": buses}
