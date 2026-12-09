from flask import Blueprint, request, jsonify, render_template
from . import engine
from .models import Sighting, Outbox

bp = Blueprint("saarthi", __name__)


@bp.get("/")
def index():
    return render_template("index.html")


@bp.post("/sms")
def sms():
    """Webhook for an SMS gateway: form or JSON with 'from' and 'text'."""
    d = request.get_json(silent=True) or request.form
    return jsonify(reply=engine.handle_sms(d.get("from", ""), d.get("text", "")))


@bp.post("/missed-call")
def missed_call():
    d = request.get_json(silent=True) or request.form
    return jsonify(reply=engine.missed_call(d.get("from", ""), d.get("to", "")))


@bp.get("/api/status")
def status():
    return jsonify(engine.snapshot())


@bp.get("/api/status/<code>")
def stop_status(code):
    return jsonify(text=engine.status_text(code.upper()))


@bp.get("/api/log")
def log():
    s = Sighting.query.order_by(Sighting.created_at.desc()).limit(30).all()
    o = Outbox.query.order_by(Outbox.id.desc()).limit(30).all()
    return jsonify(
        sightings=[{"bus": x.bus_code, "stop": x.stop_code, "phone": x.phone[-4:].rjust(10, "*"),
                    "status": x.status, "reason": x.reason, "at": x.created_at.isoformat() + "Z"} for x in s],
        outbox=[{"phone": x.phone[-4:].rjust(10, "*"), "body": x.body} for x in o])
