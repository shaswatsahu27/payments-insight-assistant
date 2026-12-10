import re, ast, time
import numpy as np
import pandas as pd
import streamlit as st
from google import genai

MODEL = "gemini-3.5-flash-lite"   # change here if Google retires it
MAX_QUESTIONS = 15                # per visitor session, to protect the free quota

SCHEMA = """DataFrame `df` columns:
- txn_id (text), timestamp (datetime), amount (float, in rupees)
- method (UPI, Card, Netbanking, Wallet), bank (HDFC, SBI, ICICI, Axis, Kotak, PNB)
- status ('success' or 'failed')
- failure_reason (text; '-' when the payment succeeded)"""

SAFE_BUILTINS = {"round": round, "len": len, "sum": sum, "max": max, "min": min,
                 "abs": abs, "sorted": sorted, "str": str, "int": int, "float": float}
ALLOWED_ATTRS = {"to_datetime"}

@st.cache_data
def load_data():
    return pd.read_csv("payments.csv", parse_dates=["timestamp"])

df = load_data()
client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

def call_model(prompt, tries=5):
    for attempt in range(tries):
        try:
            return client.models.generate_content(model=MODEL, contents=prompt).text.strip()
        except Exception as e:
            msg = str(e)
            temporary = any(c in msg for c in ["503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"])
            if temporary and attempt < tries - 1:
                time.sleep(5 * (2 ** attempt))
            else:
                raise

import re, ast
import numpy as np

SCHEMA = """DataFrame `df` columns:
- txn_id (text), timestamp (datetime), amount (float, in rupees)
- method (UPI, Card, Netbanking, Wallet), bank (HDFC, SBI, ICICI, Axis, Kotak, PNB)
- status ('success' or 'failed')
- failure_reason (text; '-' when the payment succeeded)"""

def get_query(question, previous=None, error=None):
    prompt = f"""You write pandas code to answer questions about a DataFrame named df.
{SCHEMA}

Rules:
- Output ONE pandas expression using only df, pd and np. No imports, no print, no explanation, no markdown fences.
- 'Failure rate' means the percentage of rows where status == 'failed', rounded to 1 decimal.
- "Fails the most", "highest failure", "worst" or "most reliable" mean the highest or lowest failure RATE, not the number of failures. Only use counts if the question says "how many", "number of" or "count".
- After .mean(), .sum() or .count() the result is a plain number. Do not chain pandas methods on it.
- Output UNANSWERABLE only if the question needs information that is not in these columns (for example customers, cities, devices or refunds). Any question about bank, method, status, amount, failure reason or time IS answerable.
- "Most failed payments", "number of failures" and "how many failed" mean a COUNT of rows with status == 'failed'.

Examples:
Question: Which payment method has the highest failure rate?
df.groupby('method').agg(failure_rate=('status', lambda s: round((s == 'failed').mean() * 100, 1)), txn_count=('status', 'size')).sort_values('failure_rate', ascending=False).head(5)

Question: How many failed payments were there at HDFC?
len(df[(df['bank'] == 'HDFC') & (df['status'] == 'failed')])

Question: What was the failure rate for Card payments at ICICI?
round((df[(df['method'] == 'Card') & (df['bank'] == 'ICICI')]['status'] == 'failed').mean() * 100, 1)

Question: Which bank has the most failed payments?
df[df['status'] == 'failed']['bank'].value_counts().head(5)

Question: {question}"""
    if previous and error:
        prompt += f"\n\nYour previous expression failed.\nPrevious: {previous}\nError: {error}\nWrite a corrected expression."
    text = call_model(prompt)
    return re.sub(r"^```(?:python)?\s*|\s*```$", "", text).strip()

def is_safe(expr):
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return False
    allowed = {"df", "pd", "np"} | set(SAFE_BUILTINS)
    for node in ast.walk(tree):
        if isinstance(node, ast.Lambda):
            allowed |= {a.arg for a in node.args.args}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in allowed:
            return False
        if isinstance(node, ast.Attribute):
            a = node.attr
            if a.startswith("_") or a in {"eval", "query"}:
                return False
            if a.startswith(("to_", "read_")) and a not in ALLOWED_ATTRS:
                return False
    return True

def run_query(expr):
    return eval(expr, {"__builtins__": SAFE_BUILTINS, "df": df, "pd": pd, "np": np})

def explain(question, result):
    prompt = f"""Question: {question}
Result: {result}

Answer in 1-2 plain sentences using ONLY this result. Do not guess causes.
State clearly whether the figure is a failure rate (%) or a count.
If the result is based on a small number of transactions, say the sample is small."""
    return call_model(prompt)

# ---------- UI ----------
st.title("Payments Insights Assistant")
st.caption("Ask questions about 10,000 synthetic payment transactions (Oct–Nov 2026). "
           "The data is generated for this demo and is not real.")

examples = ["Which payment method has the highest failure rate?",
            "Which bank and method combination fails the most?",
            "What was the UPI failure rate on 2026-11-10?"]
cols = st.columns(len(examples))
for col, ex in zip(cols, examples):
    if col.button(ex):
        st.session_state["q"] = ex

question = st.text_input("Your question", key="q")
st.session_state.setdefault("count", 0)

if st.button("Ask") and question:
    if st.session_state["count"] >= MAX_QUESTIONS:
        st.warning("Question limit reached for this session.")
    else:
        st.session_state["count"] += 1
        try:
            expr = get_query(question)
            if expr == "UNANSWERABLE":
                st.info("I can't answer that from this table. It doesn't contain that information.")
            elif not is_safe(expr):
                st.error("I blocked that query because it wasn't safe to run.")
            else:
                result = run_query(expr)
                with st.expander("Generated query"):
                    st.code(expr, language="python")
                if isinstance(result, pd.Series) and pd.api.types.is_numeric_dtype(result):
                    st.bar_chart(result)
                elif isinstance(result, (pd.DataFrame, pd.Series)):
                    st.dataframe(result)
                st.write(explain(question, result))
        except Exception as e:
            st.error(f"Something went wrong: {str(e)[:150]}")
