import streamlit as st
import pandas as pd
import json
import plotly.express as px
import os

CHAIN_FILE = "ledger_chain.jsonl"

st.set_page_config(page_title="ZTA+AI+Blockchain Dashboard", layout="wide")
st.title("Cross-Border Payment Monitoring Dashboard")

# ------------------------------
# Load Ledger Data
# ------------------------------
blocks = []
if os.path.exists(CHAIN_FILE):
    with open(CHAIN_FILE, "r") as f:
        for line in f:
            try:
                blocks.append(json.loads(line.strip()))
            except:
                pass

if not blocks:
    st.warning("No transactions in ledger yet!")
    st.stop()

# Convert ledger to DataFrame
df = pd.json_normalize([b["data"] for b in blocks])
df["timestamp"] = pd.to_datetime(df["timestamp"], errors='coerce')
df["risk_score"] = df["risk_score"].astype(float)
df["converted_amount"] = df.get("converted_amount", df["amount"])

# ------------------------------
# Metrics
# ------------------------------
st.subheader("Key Metrics")
col1, col2, col3 = st.columns(3)
col1.metric("Total Transactions", len(df))
col2.metric("High Risk Transactions", len(df[df["risk_score"] > 0.6]))
col3.metric("Average Risk Score", round(df["risk_score"].mean(), 4))

# ------------------------------
# Risk Distribution
# ------------------------------
st.subheader("Risk Score Distribution")
fig1 = px.histogram(df, x="risk_score", nbins=20, title="Risk Score Distribution")
st.plotly_chart(fig1, use_container_width=True)

# ------------------------------
# Transactions by Action
# ------------------------------
st.subheader("Transactions by Action")
action_counts = df["action"].value_counts().reset_index()
action_counts.columns = ["action", "count"]
fig2 = px.pie(action_counts, names="action", values="count", title="Transaction Actions")
st.plotly_chart(fig2, use_container_width=True)

# ------------------------------
# Cross-Border Flow
# ------------------------------
if "sender_country" in df.columns and "receiver_country" in df.columns:
    st.subheader("Cross-Border Transaction Flow")
    fig3 = px.sunburst(df, path=["sender_country", "receiver_country"], values="converted_amount",
                       title="Transaction Flow Amount by Country")
    st.plotly_chart(fig3, use_container_width=True)

# ------------------------------
# Transaction Table
# ------------------------------
st.subheader("Recent Transactions")
st.dataframe(df.sort_values("timestamp", ascending=False))
