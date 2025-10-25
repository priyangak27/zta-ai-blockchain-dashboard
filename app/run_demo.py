"""
Demo flow orchestrator with retries and robust error handling:
1) Reads a sample transaction from CSV
2) Calls model_server /score to get risk + SHAP
3) Calls zta_policy_engine /enforce to get enforcement decision
4) Prints outcome and shows ledger chain tail
"""

import requests, json, time, random, os
import pandas as pd

MODEL_URL = "http://localhost:8080/score"
ZTA_URL = "http://localhost:8070/enforce"
LEDGER_CHAIN_URL = "http://localhost:8090/chain"

MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds


def safe_post(url, payload, max_retries=MAX_RETRIES, delay=RETRY_DELAY):
    for attempt in range(1, max_retries + 1):
        try:
            r = requests.post(url, json=payload, timeout=5)
            r.raise_for_status()
            if r.text.strip():
                return r.json()
            else:
                print(f"[WARN] Empty response from {url}")
                return None
        except requests.exceptions.RequestException as e:
            print(f"[ERROR] Attempt {attempt} failed for {url}: {e}")
            if attempt < max_retries:
                print(f"Retrying in {delay} seconds...")
                time.sleep(delay)
            else:
                print(f"[ERROR] All retries failed for {url}")
                return None
        except json.JSONDecodeError as e:
            print(f"[ERROR] JSON decode error from {url}: {e}, response text: {r.text}")
            return None


def safe_get(url, max_retries=MAX_RETRIES, delay=RETRY_DELAY):
    for attempt in range(1, max_retries + 1):
        try:
            r = requests.get(url, timeout=5)
            r.raise_for_status()
            if r.text.strip():
                return r.json()
            else:
                print(f"[WARN] Empty response from {url}")
                return None
        except requests.exceptions.RequestException as e:
            print(f"[ERROR] GET attempt {attempt} failed for {url}: {e}")
            if attempt < max_retries:
                print(f"Retrying in {delay} seconds...")
                time.sleep(delay)
            else:
                print(f"[ERROR] All GET retries failed for {url}")
                return None
        except json.JSONDecodeError as e:
            print(f"[ERROR] JSON decode error from {url}: {e}, response text: {r.text}")
            return None


# --- Main demo flow ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
csv_path = os.path.join(BASE_DIR, "transactions_demo.csv")
df = pd.read_csv(csv_path)

# Pick a random transaction
row = df.sample(1).iloc[0].to_dict()
txn_id = row.get('txn_id', f"TXN-{int(time.time())}")

payload = {
    "txn_id": txn_id,
    "timestamp": str(row['timestamp']),
    "amount": float(row['amount']),
    "sender_country": row['sender_country'],
    "receiver_country": row['receiver_country'],
    "payment_method": row['payment_method'],
    "is_international": int(row['is_international']),
    "sender_age": int(row['sender_age']),
    "account_age_days": int(row['account_age_days']),
    "device_trust_score": float(row['device_trust_score']),
    "velocity_24h": int(row['velocity_24h'])
}

print("Transaction:", txn_id, payload['amount'], payload['sender_country'], "->", payload['receiver_country'])

# Call model server with retries
rj = safe_post(MODEL_URL, payload)
if rj is None:
    print("[ERROR] Skipping ZTA enforcement due to model error")
else:
    risk_score = rj.get('risk_score', None)
    print("Model returned risk_score=", risk_score)

    # Call ZTA engine with retries
    payload2 = {"txn_id": txn_id, "risk_score": risk_score, "velocity_24h": payload['velocity_24h']}
    r2_json = safe_post(ZTA_URL, payload2)
    print("ZTA action:", r2_json)

# Show latest ledger tail
chain_resp = safe_get(LEDGER_CHAIN_URL)
if chain_resp and 'chain' in chain_resp:
    chain = chain_resp['chain']
    print("Ledger last 3 entries:")
    for b in chain[-3:]:
        print(b)
else:
    print("[WARN] Could not retrieve ledger chain")
