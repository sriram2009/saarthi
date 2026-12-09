from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Stop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    seq = db.Column(db.Integer, nullable=False)          # order along the route
    mins_from_prev = db.Column(db.Integer, default=0)    # usual travel time from previous stop
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    call_number = db.Column(db.String(20), unique=True)  # missed-call number for this stop


class Bus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(80))


class Reporter(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(20), unique=True, nullable=False)
    role = db.Column(db.String(20), default="public")    # conductor | volunteer | public
    score = db.Column(db.Integer, default=100)
    bus_code = db.Column(db.String(10))                  # conductor's bus (for missed calls)


class Subscriber(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(20), unique=True, nullable=False)
    stop_code = db.Column(db.String(10), nullable=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)


class Sighting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bus_code = db.Column(db.String(10), nullable=False)
    stop_code = db.Column(db.String(10), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    channel = db.Column(db.String(10), default="sms")    # sms | call | web
    status = db.Column(db.String(10), default="pending")  # pending | verified | rejected
    reason = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, nullable=False)


class Outbox(db.Model):
    """Every outgoing SMS / call-back. Plug a real SMS gateway into notify.py."""
    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(20), nullable=False)
    body = db.Column(db.String(320), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
