

import re
import joblib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "fraud_model.pkl"

model = joblib.load(MODEL_PATH)


RED_FLAGS = {
    "Asks for OTP, PIN or CVV": r"\b(otp|pin|cvv|password)\b",
    "Creates urgency or threatens blocking": r"\b(urgent|immediately|last chance|expire[sd]?|blocked|suspended|within \d+ (hours|hrs|minutes))\b",
    "Mentions KYC or account update": r"\b(kyc|update your (account|pan|aadhaar)|verify your account)\b",
    "UPI collect or small-amount verification trick": r"(collect request|approve (the )?request|send (rs\.?|₹)\s?\d+ to (verify|receive))",
    "Promises prizes, cashback or lottery": r"\b(won|winner|lottery|cashback|reward|prize|congratulations)\b",
    "Contains a shortened or suspicious link": r"(bit\.ly|tinyurl|t\.co|goo\.gl|cutt\.ly|https?://\S*\.(xyz|top|click|link)|https?://\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
    "Asks to install an app or share screen": r"\b(anydesk|teamviewer|quicksupport|install (this )?app)\b",
}

def check_message(text):
    clean = text.lower().strip()
    prob = float(model.predict_proba([clean])[0][1])
    flags = [name for name, pattern in RED_FLAGS.items() if re.search(pattern, clean)]
    score = prob + 0.15 * len(flags)
    risk = "High" if score >= 0.7 else "Medium" if score >= 0.4 else "Low"
    advice = []
    if risk != "Low":
        advice.append("Do not click any links or share OTP, PIN or CVV with anyone.")
        advice.append("Verify directly with your bank using its official app or number.")
        advice.append("Report fraud at cybercrime.gov.in or call 1930.")
    return {
        "fraud_probability": round(prob, 3),
        "risk_level": risk,
        "red_flags": flags,
        "advice": advice,
    }
