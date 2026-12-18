# Fraud Guardian ML Model Inspection Report

**Inspection Date:** 2026-12-18  
**Environment Verified:** Python `3.11.9` (64-bit), `scikit-learn==1.6.1`, `joblib==1.6.0`  
**Artefacts Inspected:**
- `ml/fraud_model.pkl` (229,476 bytes)
- `ml/fraud_guardian.py` (1,674 bytes)
- `ml/requirements.txt` (`scikit-learn==1.6.1`, `joblib==1.6.0`)

---

## 1. File Format & Serialisation
- `ml/fraud_model.pkl` is serialised with `joblib` (`joblib==1.6.0`) and contains a `scikit-learn` (`1.6.1`) `Pipeline` object.
- No separate vectorizer, tokenizer, scaler, or label encoder files are required; both vectorisation and classification are bundled inside the single `Pipeline`.
- **Dependency Pinning:** `scikit-learn==1.6.1` and `joblib==1.6.0` from `ml/requirements.txt` install and load cleanly on Python 3.11.9 without unpickling warnings.

## 2. Pipeline Architecture & Parameters
`type(model)` is `sklearn.pipeline.Pipeline` with two steps:
1. **`tfidf` (`TfidfVectorizer`):**
   - `analyzer="word"`, `lowercase=True`, `ngram_range=(1, 2)`, `max_features=5000`, `stop_words="english"`, `token_pattern="(?u)\\b\\w\\w+\\b"`, `norm="l2"`, `use_idf=True`, `smooth_idf=True`, `sublinear_tf=False`
   - Fitted vocabulary size: `5000` features.
2. **`clf` (`LogisticRegression`):**
   - `C=1.0`, `class_weight="balanced"`, `penalty="l2"`, `solver="lbfgs"`, `max_iter=1000`, `fit_intercept=True`

## 3. Input Format & Preprocessing
- **Input type:** 1D iterable of raw text strings (`list[str]`, e.g., `[clean]`).
- **Preprocessing in `fraud_guardian.py`:** `clean = text.lower().strip()` before passing `[clean]` to `model.predict_proba([clean])` (note: `TfidfVectorizer` also performs `lowercase=True` and regex tokenisation internally).
- The adapter (`backend/app/services/fraud_service.py`) strips unsafe ASCII control characters (excluding standard whitespace) during input sanitisation and passes the string directly to `fraud_guardian.check_message()` and `fraud_guardian.model.predict()` without altering tokenisation, feature order, or preprocessing.

## 4. Output Format, Class Labels & Probabilities
- `model.classes_` is `array([0, 1])` (binary integer classes: `0` = non-spam / normal SMS, `1` = spam / suspicious SMS).
- `model.predict([clean])` returns `array([0])` or `array([1])`.
- `model.predict_proba([clean])` IS supported and returns `[[p_class_0, p_class_1]]`.
- Sample inspection outputs:
  - `"win free cash now click http://bit.ly/123"` -> `predict`: `[1]`, `predict_proba`: `[[0.10532124, 0.89467876]]`
  - `"hi mom reaching home by 7pm"` -> `predict`: `[0]`, `predict_proba`: `[[0.88184852, 0.11815148]]`

## 5. `fraud_guardian.py` Exports & Rule-Based Logic
- **Module-level load:** `model = joblib.load("fraud_model.pkl")` (expects `fraud_model.pkl` in the working directory at import time; the backend adapter must handle working-directory resolution safely during lazy load without modifying `fraud_guardian.py`).
- **`RED_FLAGS` dictionary (7 regex rules applied to `clean`):**
  1. `Asks for OTP, PIN or CVV` (`\b(otp|pin|cvv|password)\b`)
  2. `Creates urgency or threatens blocking`
  3. `Mentions KYC or account update`
  4. `UPI collect or small-amount verification trick`
  5. `Promises prizes, cashback or lottery`
  6. `Contains a shortened or suspicious link`
  7. `Asks to install an app or share screen`
- **`check_message(text)` returns:**
  - `fraud_probability`: `round(float(model.predict_proba([clean])[0][1]), 3)`
  - `risk_level`: `"High"` (`score >= 0.7`), `"Medium"` (`score >= 0.4`), `"Low"` (`< 0.4`), where `score = prob + 0.15 * len(flags)`
  - `red_flags`: list of matched rule names from `RED_FLAGS`
  - `advice`: safety recommendations when `risk != "Low"`

## 6. Observed Limitation & Responsible Presentation
- Testing an Indian bank-style alert (`"Your A/c XX1234 is debited by INR 500.00 on 18-Dec-26 at UPI."`) returned `fraud_probability = 0.716` (`risk_level = "High"`, `red_flags = []`).
- Because the classifier was trained on the SMS Spam Collection dataset rather than Indian banking/UPI corpora, legitimate Indian transactional alerts can trigger false alarms and novel Indian scam wording without spam tokens may be missed.
- **UI & API rule:** The backend and frontend must clearly separate **(a) Model Classification (`0`/`1`) & Probability** from **(b) Rule-Based Red Flags**, highlight matched keywords/patterns in the message, and display the limitation disclaimer. No fabricated accuracy/precision/recall metrics are reported.
