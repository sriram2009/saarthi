from .models import db, Stop, Bus, Reporter

STOPS = [
    ("KND", "Kondapur", 0, 17.4600, 78.3500),
    ("RMP", "Rampur", 12, 17.4750, 78.3800),
    ("SVP", "Sivapuram", 15, 17.4900, 78.4150),
    ("MDL", "Madhavaram", 10, 17.5000, 78.4400),
    ("GNP", "Ganeshpur", 18, 17.5200, 78.4750),
    ("TWN", "Town Bus Stand", 20, 17.5400, 78.5150),
]


def seed_if_empty():
    if Stop.query.first():
        return
    for i, (code, name, mins, lat, lng) in enumerate(STOPS):
        db.session.add(Stop(code=code, name=name, seq=i, mins_from_prev=mins,
                            lat=lat, lng=lng, call_number=f"+9180000000{i:02d}"))
    db.session.add(Bus(code="101", name="Kondapur - Town"))
    db.session.add(Bus(code="202", name="Kondapur - Town (evening)"))
    db.session.add(Reporter(phone="+919000000001", role="conductor", bus_code="101"))
    db.session.add(Reporter(phone="+919000000002", role="volunteer"))
    db.session.commit()
