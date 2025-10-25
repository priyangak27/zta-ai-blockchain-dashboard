import os
import json
import time
import hashlib
import requests
from flask import Flask, request, jsonify

# ------------------------------
# Configs
# ------------------------------
CHAIN_FILE = os.getenv("CHAIN_FILE", "ledger_chain.jsonl")
MODEL_SERVER_URL = os.getenv("MODEL_SERVER_URL", "http://localhost:8080/score")

# Dynamic Risk Policy
POLICY = {
    "deny_above": 0.85,
    "hold_above": 0.6,
    "stepup_above": 0.3,
    "max_velocity": 5
}

# FX rates (example)
FX_RATES = {
    ("USD", "INR"): 83.5,
    ("INR", "USD"): 1/83.5,
    ("USD", "EUR"): 0.95,
    ("EUR", "USD"): 1/0.95
}

app = Flask(__name__)

# ------------------------------
# Blockchain Ledger Functions
# ------------------------------
def append_entry(entry):
    prev_hash = None
    block_id = 0
    try:
        with open(CHAIN_FILE, "rb") as f:
            lines = f.readlines()
            if lines:
                last = json.loads(lines[-1].decode())
                prev_hash = last.get("hash")
                block_id = last.get("block_id", 0) + 1
    except Exception:
        prev_hash = None
        block_id = 0

    block = {
        "block_id": block_id,
        "timestamp": time.time(),
        "data": entry,
        "prev_hash": prev_hash
    }
    block_serial = json.dumps(block, sort_keys=True).encode()
    block_hash = hashlib.sha256(block_serial).hexdigest()
    block["hash"] = block_hash

    with open(CHAIN_FILE, "ab") as f:
        f.write((json.dumps(block) + "\n").encode())
    return block

def convert_currency(amount, from_currency, to_currency):
    if from_currency == to_currency:
        return amount
    rate = FX_RATES.get((from_currency, to_currency), 1)
    return amount * rate

# ------------------------------
# Routes
# ------------------------------
@app.route("/chain", methods=["GET"])
def chain():
    blocks = []
    try:
        with open(CHAIN_FILE, "rb") as f:
            for line in f:
                blocks.append(json.loads(line.decode()))
    except Exception:
        pass
    return jsonify({"chain": blocks})

@app.route("/health")
def health():
    return jsonify({"status": "ok"})

@app.route("/process_txn", methods=["POST"])
def process_txn():
    tx = request.get_json(force=True)

    # ------------------------------
    # FX Conversion
    # ------------------------------
    sender_currency = tx.get("sender_currency", "USD")
    receiver_currency = tx.get("receiver_currency", "USD")
    tx["converted_amount"] = convert_currency(tx["amount"], sender_currency, receiver_currency)

    # ------------------------------
    # AI Risk Scoring
    # ------------------------------
    try:
        resp = requests.post(MODEL_SERVER_URL, json=tx)
        if resp.status_code == 200:
            score_result = resp.json()
            tx["risk_score"] = score_result.get("risk_score", 0)
            tx["risk_label"] = score_result.get("risk_label", "Unknown")
            tx["pred_label"] = score_result.get("pred_label", 0)
            tx["shap"] = score_result.get("shap", [])
            tx["shap_top"] = score_result.get("shap_top", [])
        else:
            tx["risk_score"] = 0
            tx["risk_label"] = "Unknown"
    except Exception:
        tx["risk_score"] = 0
        tx["risk_label"] = "Error"

    # ------------------------------
    # Determine Action Based on Policy
    # ------------------------------
    action = "allow"
    score = tx["risk_score"]
    velocity = tx.get("velocity_24h", 0)

    if score >= POLICY["deny_above"] or velocity > POLICY["max_velocity"]:
        action = "deny"
    elif score >= POLICY["hold_above"]:
        action = "hold"
    elif score >= POLICY["stepup_above"]:
        action = "stepup"

    tx["action"] = action

    # ------------------------------
    # Append to Ledger
    # ------------------------------
    block = append_entry(tx)

    return jsonify({
        "status": "processed",
        "block": block,
        "risk": {"score": tx["risk_score"], "label": tx["risk_label"]},
        "action": action,
        "converted_amount": tx["converted_amount"]
    })

# ------------------------------
# Run Server
# ------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8090, debug=False)
