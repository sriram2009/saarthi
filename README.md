# SAARTHI – crowd-sourced village bus status

No GPS, no SIM tracking: a bus's location comes only from stop codes people report.

## Run
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python app.py          # http://localhost:5000
    pytest

Set `DATABASE_URL` to switch to PostgreSQL (e.g. `postgresql://user:pw@host/saarthi`).

## SMS / call commands
- `JOIN <STOP>` – register your number at a stop (unknown code → list of valid codes)
- `BUS <bus> <STOP>` – report a sighting; a missed call from a conductor to a stop's number does the same
- `STATUS <STOP>` – last seen stop and ETA; a missed call from anyone else gets this as an SMS reply

## Rules (saarthi/engine.py)
- Conductors/volunteers: verified at once. Others: pending until a *different* number reports the same bus+stop within 10 min.
- Too fast (elapsed < 40% of usual travel time since last verified stop): rejected, sender score −20.
- Duplicates and stops already passed: ignored.
- Rate limit: 5 reports per number per hour.

## Gateway hooks
- `POST /sms` `{from, text}` and `POST /missed-call` `{from, to}` – connect your SMS / IVR provider here.
- Outgoing messages are written to the `outbox` table; send them via your gateway in `engine.send`.
- Seed data (route, stops, a conductor and a volunteer) is in `saarthi/seed.py`.
