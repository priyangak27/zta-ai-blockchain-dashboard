import os
import json
import requests
from flask import Flask, request, jsonify

LEDGER_URL = os.getenv("LEDGER_URL", "http://localhost:8090")

app = Flask(__name__)

POLICY = {
    "deny_above": 0.85,
    "hold_above": 0.6,
    "stepup_above": 0.3,
    "max_velocity": 5
}

def record_action(txn_id, action, meta):
    payload = {"txn_id": txn_id, "action": action, "meta": meta}
    try:
        requests.post(f"{LEDGER_URL}/append", json=payload, timeout=2)
    except Exception as e:
        print("ledger append failed: - zta_policy_engine.py:22", e)

@app.route("/enforce", methods=["POST"])
def enforce():
    body = request.get_json()
    txn_id = body.get("txn_id","UNKNOWN")
    risk = float(body.get("risk_score",0.0))
    velocity = int(body.get("velocity_24h",0))

    if risk >= POLICY["deny_above"]:
        action = "deny"
    elif risk >= POLICY["hold_above"] or velocity >= POLICY["max_velocity"]:
        action = "hold_for_review"
    elif risk >= POLICY["stepup_above"]:
        action = "stepup_mfa"
    else:
        action = "allow"

    meta = {"risk": risk, "velocity": velocity, "policy": POLICY}
    record_action(txn_id, action, meta)
    return jsonify({"txn_id": txn_id, "action": action, "meta": meta})

@app.route("/health")
def health():
    return jsonify({"status":"ok"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8070)
