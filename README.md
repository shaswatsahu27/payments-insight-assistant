# Payments Insights Assistant

Ask questions about payment transactions in plain English. The assistant turns each question into a pandas query, checks that the query is safe, runs it, and explains the result.

**Live demo:** https://payments-insight-assistant-4z9rlszq9dncuenolaexkh.streamlit.app/

> The data is **synthetic**. I generated it for this project, so it contains no real customer or Razorpay data.

## Why I built it

Payments teams constantly ask questions like "which bank-and-method combination fails the most?" or "what happened to UPI on a particular day?". I wanted to see how far a small language model can go in answering those questions reliably, and, more importantly, how to measure whether it is right. A chatbot that sounds confident but gives wrong numbers is worse than no chatbot, so most of this project is about testing.

## How it works

1. **Question in.** The user types a question in the Streamlit app.
2. **Question to query.** Gemini (free tier) receives the table's column names, a set of rules and a few worked examples, and writes a single pandas expression.
3. **Safety check.** The expression is parsed and checked against an allowlist before it runs. Unknown names, private attributes and file-reading or file-writing methods are blocked.
4. **Run.** The query runs on the DataFrame. If it fails, the error message is sent back to the model once for a corrected query.
5. **Answer.** The result is shown (table or chart), and the model explains it in one or two plain sentences using only that result. The generated query is visible in the app so the user can check how the answer was produced.
6. **Refusal.** If the question needs information the table doesn't have (customers, cities, refunds), the assistant says so instead of guessing.

## The data

10,000 synthetic transactions (1 Oct to 29 Nov 2026) with transaction ID, timestamp, amount, payment method (UPI, Card, Netbanking, Wallet), bank, status and failure reason.

I planted two patterns on purpose so there is something real to find:
- SBI Netbanking has a much higher failure rate than every other bank and method combination (21.6%).
- UPI failures spike on 10 November (12.8% against a UPI baseline of about 4%).

Because I planted these patterns myself, the project tests the assistant. It does not discover anything about real payments. Failure reasons are assigned at random, so no reason-based conclusions should be drawn from them.

## Testing

I wrote an answer key by calculating each correct answer directly in pandas, then scored the assistant against it.

| Test | Questions | Correct | Notes |
|---|---|---|---|
| First run | 6 | 5 (83%) | One answer was wrongly blocked by my own safety filter |
| Main test set | 25 | 25 (100%) | Covers counts, rates, rankings, date filters, unanswerable questions and unsafe prompts. I tuned the prompt while looking at these questions. |
| Fresh test set | 13 | 13 (100%) | Written after tuning, run once, no changes made afterwards |

Files: `test_results.csv` and `test_results_fresh.csv` (every question, expected answer, the assistant's answer and the generated query).

I report the fresh set separately because the main set overstates performance: parts of the prompt were tuned on it. Even so, 38 questions is a small sample, and all of them are fairly simple single-table questions. A perfect score here does not mean the assistant is reliable on harder or messier questions.

## Problems I found and how I fixed them

| Problem | How I found it | Fix |
|---|---|---|
| The safety filter blocked `pd.to_datetime`, a harmless function, because it blocked every method starting with `to_` | First test run | Allowlisted that one function, kept the rest blocked |
| "Fails the most" was answered with a **count** of failures instead of a failure **rate**, giving a misleading answer (Axis/UPI instead of SBI/Netbanking) | Live testing in the app | Defined the terms in the prompt and added worked examples |
| After that fix, "most failed payments" was answered with a rate when it should be a count | Re-testing | Added a rule and an example for counts |
| The model refused some answerable questions | Live testing | Tightened the refusal rule: refuse only when the needed column doesn't exist |
| `.mul()` called on a plain number crashed a query | Live testing | Added a prompt rule and one automatic retry that sends the error back to the model |
| Server-busy errors (503) from the free API | Test runs | Retry with increasing wait times, and temperature set to 0 for more consistent output |
| My first scoring check was too lenient (it accepted a table that merely contained the right words) | Reviewing the 100% result | Check only the top row of table results |

## Limitations

- Synthetic, single-table data. Real payment data is larger, messier and spread over many tables.
- Small test set (38 questions), written by me, with expected answers calculated by me.
- The safety check is a basic allowlist, not a sandbox. It is fine for a demo on synthetic data but is not enough for production, where queries should run in an isolated environment with read-only access.
- Ambiguous questions can still be interpreted in more than one way. The app shows the generated query so users can spot this.
- Outputs from a small free-tier model can vary, and Google may retire the model name (it is a single constant at the top of `app.py`).
- The live demo limits questions per session to protect the free API quota.

## Run it yourself

```bash
pip install -r requirements.txt
streamlit run app.py
```

Add your own Gemini API key as a Streamlit secret named `GEMINI_API_KEY` (never commit a key to the repository).

## Files

- `app.py`: the Streamlit app
- `payments.csv`: the synthetic dataset
- `requirements.txt`: dependencies
- `test_results.csv`, `test_results_fresh.csv`: scored test questions
- the notebook: data generation, development and testing

## Tools

Python, pandas, NumPy, Google Gemini API (`google-genai`), Streamlit. I used an AI assistant (Claude) as a guide while learning and debugging, and I ran, tested and fixed each step myself.
