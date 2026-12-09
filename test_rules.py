from datetime import datetime, timedelta
import pytest
from saarthi import create_app
from saarthi import engine
from saarthi.models import db, Sighting, Reporter, Outbox

T0 = datetime(2026, 12, 6, 8, 0)
CONDUCTOR, VOLUNTEER = "+919000000001", "+919000000002"
A, B, C = "+911", "+912", "+913"


@pytest.fixture
def app():
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "TESTING": True})
    with app.app_context():
        yield app
        db.drop_all()


def m(n):
    return T0 + timedelta(minutes=n)


def statuses():
    return [s.status for s in Sighting.query.order_by(Sighting.id)]


def test_join_known_and_unknown(app):
    assert "Registered" in engine.handle_sms(A, "JOIN RMP", T0)
    r = engine.handle_sms(A, "JOIN XYZ", T0)
    assert "KND" in r and "TWN" in r


def test_conductor_verified_immediately(app):
    engine.handle_sms(CONDUCTOR, "BUS 101 KND", T0)
    assert statuses() == ["verified"]


def test_unknown_pending_until_second_number(app):
    engine.handle_sms(A, "BUS 101 RMP", T0)
    assert statuses() == ["pending"]
    engine.handle_sms(B, "BUS 101 RMP", m(9))
    assert statuses() == ["verified", "verified"]


def test_second_report_after_10_min_stays_pending(app):
    engine.handle_sms(A, "BUS 101 RMP", T0)
    engine.handle_sms(B, "BUS 101 RMP", m(11))
    assert statuses() == ["pending", "pending"]


def test_same_number_twice_does_not_verify(app):
    engine.handle_sms(A, "BUS 101 RMP", T0)
    engine.handle_sms(A, "BUS 101 RMP", m(2))
    assert statuses() == ["pending"]


def test_too_fast_rejected_and_score_lowered(app):
    engine.handle_sms(CONDUCTOR, "BUS 101 KND", T0)
    # KND->SVP usual 27 min; 40% = 10.8 min. 10 min is too fast.
    engine.handle_sms(A, "BUS 101 SVP", m(10))
    assert statuses()[-1] == "rejected"
    assert Reporter.query.filter_by(phone=A).first().score < 100


def test_at_40_percent_accepted(app):
    engine.handle_sms(CONDUCTOR, "BUS 101 KND", T0)
    engine.handle_sms(VOLUNTEER, "BUS 101 SVP", m(11))
    assert statuses()[-1] == "verified"


def test_passed_stop_ignored(app):
    engine.handle_sms(CONDUCTOR, "BUS 101 SVP", T0)
    engine.handle_sms(A, "BUS 101 RMP", m(5))
    assert statuses()[-1] == "rejected"
    assert Reporter.query.filter_by(phone=A).first() is None  # no penalty


def test_rate_limit_five_per_hour(app):
    for i, stop in enumerate(["KND", "RMP", "SVP", "MDL", "GNP"]):
        engine.handle_sms(A, f"BUS 202 {stop}", m(i))
    assert "Too many" in engine.handle_sms(A, "BUS 101 TWN", m(6))
    assert "Too many" not in engine.handle_sms(A, "BUS 101 TWN", m(61))


def test_missed_call_from_conductor_records_sighting(app):
    engine.missed_call(CONDUCTOR, "+918000000001", T0)
    s = Sighting.query.one()
    assert (s.bus_code, s.stop_code, s.channel, s.status) == ("101", "RMP", "call", "verified")


def test_subscribers_notified_with_eta(app):
    engine.handle_sms(C, "JOIN MDL", T0)
    engine.handle_sms(CONDUCTOR, "BUS 101 RMP", T0)
    msg = Outbox.query.filter_by(phone=C).order_by(Outbox.id.desc()).first().body
    assert "Rampur" in msg and "25 min" in msg


def test_status_eta(app):
    engine.handle_sms(CONDUCTOR, "BUS 101 KND", T0)
    assert "~17 min to Sivapuram" in engine.status_text("SVP", m(10))
