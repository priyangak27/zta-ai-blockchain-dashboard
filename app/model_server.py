import os
import json
import pickle
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
import shap

MODEL_PATH = os.getenv("MODEL_PATH", "model.pkl")
DATA_PATH = os.getenv("DATA_PATH", "app/transactions_demo.csv")

app = Flask(__name__)

def train_baseline_if_needed():
    if os.path.exists(MODEL_PATH):
        with open(MODEL_PATH, 'rb') as f:
            model, feature_names = pickle.load(f)
        return model, feature_names

    df = pd.read_csv(DATA_PATH, parse_dates=['timestamp'])
    if 'is_fraud' not in df.columns:
        df['is_fraud'] = 0

    # Feature engineering
    df['hour'] = df['timestamp'].dt.hour
    df['dayofweek'] = df['timestamp'].dt.dayofweek
    df['log_amount'] = np.log1p(df['amount'])
    df['is_cross_border'] = (df['sender_country'] != df['receiver_country']).astype(int)

    # Example: simple velocity features
    df['velocity_7d'] = df.groupby('sender_country')['amount'].transform(lambda x: x.rolling(7, min_periods=1).count())
    df['avg_tx_amount_30d'] = df.groupby('sender_country')['amount'].transform(lambda x: x.rolling(30, min_periods=1).mean())
    
    for c in ['sender_country', 'receiver_country', 'payment_method']:
        df[c + '_le'] = LabelEncoder().fit_transform(df[c].astype(str))

    features = [
        'log_amount', 'is_international', 'sender_age', 'account_age_days',
        'device_trust_score', 'velocity_24h', 'hour', 'dayofweek',
        'sender_country_le', 'receiver_country_le', 'payment_method_le',
        'is_cross_border', 'velocity_7d', 'avg_tx_amount_30d'
    ]

    X = df[features].fillna(0)
    y = df['is_fraud'].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, stratify=y, test_size=0.25, random_state=42
    )

    model = RandomForestClassifier(n_estimators=200, max_depth=12, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)

    with open(MODEL_PATH, 'wb') as f:
        pickle.dump((model, features), f)

    return model, features

model, FEATURE_NAMES = train_baseline_if_needed()
explainer = shap.TreeExplainer(model)

@app.route("/health")
def health():
    return jsonify({"status": "ok"})

@app.route("/score", methods=['POST'])
def score():
    body = request.get_json(force=True)
    X = []
    for f in FEATURE_NAMES:
        try:
            if f in body:
                X.append(float(body[f]))
            else:
                # Derived features
                if f == 'log_amount':
                    X.append(np.log1p(float(body.get('amount', 0))))
                elif f == 'hour':
                    ts = pd.to_datetime(body.get('timestamp', None), errors='coerce')
                    X.append(int(ts.hour) if ts is not pd.NaT else 0)
                elif f == 'dayofweek':
                    ts = pd.to_datetime(body.get('timestamp', None), errors='coerce')
                    X.append(int(ts.dayofweek) if ts is not pd.NaT else 0)
                elif f == 'is_cross_border':
                    X.append(int(body.get('sender_country', '') != body.get('receiver_country', '')))
                else:
                    X.append(float(body.get(f, 0)))
        except Exception:
            X.append(0.0)

    X = np.array(X, dtype=float).reshape(1, -1)
    proba = float(model.predict_proba(X)[0, 1])
    pred = int(model.predict(X)[0])
    shap_vals = explainer.shap_values(X)
    contribs = shap_vals[1].flatten().tolist() if isinstance(shap_vals, list) else shap_vals.flatten().tolist()

    shap_out = [{"feature": FEATURE_NAMES[i], "value": float(X[0, i]), "impact": float(contribs[i])} for i in range(len(FEATURE_NAMES))]
    top_shap = sorted(shap_out, key=lambda x: abs(x["impact"]), reverse=True)[:3]

    if proba < 0.3: risk_label = "Low"
    elif proba < 0.6: risk_label = "Medium"
    else: risk_label = "High"

    return jsonify({
        "risk_score": proba,
        "risk_label": risk_label,
        "pred_label": pred,
        "shap": shap_out,
        "shap_top": top_shap,
        "meta": {"model": "rf_baseline"}
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)
