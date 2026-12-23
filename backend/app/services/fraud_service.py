"""Thin adapter over the user's supplied ML fraud model (ml/fraud_guardian.py + ml/fraud_model.pkl).

Preserves the exact preprocessing, model inference, and rule-based red flags without
modifying or retraining the original artefacts.
"""

import importlib.util
import os
import re
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class FraudModelUnavailableError(RuntimeError):
    """Raised when the trained model or helper module cannot be loaded."""


_lock = threading.Lock()
_cached_module: Any = None
_cached_key: tuple[str, str] | None = None
_cached_error: str | None = None

PROJECT_ROOT = Path(__file__).resolve().parents[3]

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

LIMITATION_NOTE = (
    "Model limitation: This classifier was trained on the SMS Spam Collection dataset, "
    "which may not reflect all Indian financial fraud patterns (such as UPI collect scams "
    "or KYC threats). Legitimate bank alerts may trigger false alarms and novel scams may be missed. "
    "Use this result as decision support only, never as a definitive verdict."
)

GENERAL_SAFETY_TIPS = [
    "Never share OTP, UPI PIN, ATM PIN, CVV, or banking passwords with anyone.",
    "Do not click shortened or unfamiliar links in SMS/WhatsApp messages.",
    "Verify alerts directly through your bank's official mobile app or verified customer care number.",
    "Report suspected cyber fraud immediately at cybercrime.gov.in or call the national helpline 1930.",
]


@contextmanager
def _pushd(directory: Path):
    prev = Path.cwd()
    os.chdir(directory)
    try:
        yield
    finally:
        os.chdir(prev)


def _resolve_artefact_path(path_str: str) -> Path:
    p = Path(path_str)
    if p.is_absolute() or p.is_file():
        return p
    candidate = PROJECT_ROOT / p
    return candidate if candidate.is_file() else p


def _load_guardian_module(model_path: str, module_path: str):
    global _cached_module, _cached_key, _cached_error
    m_path = _resolve_artefact_path(model_path)
    g_path = _resolve_artefact_path(module_path)
    key = (str(m_path.resolve()), str(g_path.resolve()))
    with _lock:
        if _cached_module is not None and _cached_key == key:
            return _cached_module

        if not m_path.is_file() or not g_path.is_file():
            _cached_error = "Trained fraud model artefacts were not found at the configured path."
            raise FraudModelUnavailableError(_cached_error)

        try:
            spec = importlib.util.spec_from_file_location("fintelligent_supplied_fraud_guardian", str(g_path))
            if spec is None or spec.loader is None:
                raise FraudModelUnavailableError("Unable to create module spec for fraud_guardian.py.")
            mod = importlib.util.module_from_spec(spec)
            # fraud_guardian.py runs joblib.load("fraud_model.pkl") relative to CWD at import time
            with _pushd(m_path.parent):
                spec.loader.exec_module(mod)
            if not hasattr(mod, "model") or not hasattr(mod, "check_message"):
                raise FraudModelUnavailableError("Supplied fraud_guardian.py is missing expected symbols.")
            _cached_module = mod
            _cached_key = key
            _cached_error = None
            return mod
        except FraudModelUnavailableError:
            raise
        except Exception as exc:
            _cached_error = f"Failed to load trained fraud model: {type(exc).__name__}"
            raise FraudModelUnavailableError(_cached_error) from exc


def get_model_info(model_path: str, module_path: str, model_version: str) -> dict[str, Any]:
    try:
        mod = _load_guardian_module(model_path, module_path)
        model = mod.model
        classes = [int(c) if isinstance(c, (int,)) or hasattr(c, "item") else str(c) for c in getattr(model, "classes_", [])]
        steps = [name for name, _ in getattr(model, "steps", [])]
        return {
            "available": True,
            "model_version": model_version,
            "pipeline_steps": steps,
            "classes": classes,
            "class_meaning": {
                "0": "Normal / Non-spam SMS class (model raw label 0)",
                "1": "Spam / Suspicious SMS class (model raw label 1)",
            },
            "supports_predict_proba": hasattr(model, "predict_proba"),
            "red_flag_rules": list(getattr(mod, "RED_FLAGS", {}).keys()),
            "limitation_note": LIMITATION_NOTE,
        }
    except FraudModelUnavailableError as exc:
        return {
            "available": False,
            "model_version": model_version,
            "error": str(exc),
            "limitation_note": LIMITATION_NOTE,
        }


def sanitize_message_for_model(text: str) -> str:
    return _CONTROL_CHARS_RE.sub("", text).strip()


def _extract_matched_terms(clean_text: str, red_flags_dict: dict[str, str]) -> list[dict[str, str]]:
    matches: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for rule_name, pattern in red_flags_dict.items():
        for m in re.finditer(pattern, clean_text):
            term = m.group(0)
            key = (rule_name, term)
            if key not in seen:
                seen.add(key)
                matches.append({"rule": rule_name, "term": term})
    return matches


def analyze_message(
    raw_text: str,
    model_path: str,
    module_path: str,
    model_version: str,
) -> dict[str, Any]:
    mod = _load_guardian_module(model_path, module_path)
    cleaned = sanitize_message_for_model(raw_text)

    # Call the exact supplied function check_message()
    guardian_result = mod.check_message(cleaned)

    # Obtain exact class label from model.predict() on the same normalized string
    model_input = cleaned.lower().strip()
    raw_pred = mod.model.predict([model_input])[0]
    raw_label = int(raw_pred) if hasattr(raw_pred, "item") else raw_pred
    label_display = (
        "Spam / Suspicious (Model Label: 1)"
        if raw_label == 1
        else "Non-Spam / Normal SMS (Model Label: 0)"
    )

    supports_proba = hasattr(mod.model, "predict_proba")
    probability = guardian_result.get("fraud_probability") if supports_proba else None

    red_flags_dict = getattr(mod, "RED_FLAGS", {})
    matched_terms = _extract_matched_terms(model_input, red_flags_dict)

    advice = list(guardian_result.get("advice") or [])
    if not advice:
        advice = [GENERAL_SAFETY_TIPS[0], GENERAL_SAFETY_TIPS[2], GENERAL_SAFETY_TIPS[3]]

    return {
        "model_result": {
            "raw_label": raw_label,
            "label": label_display,
            "fraud_probability": probability,
            "supports_probability": supports_proba,
            "model_version": model_version,
            "responsible_summary": (
                f"The model classified this message as '{label_display}'. "
                "Treat unexpected requests for money or credentials with caution."
            ),
        },
        "rule_based_analysis": {
            "risk_level": guardian_result.get("risk_level"),
            "red_flags": guardian_result.get("red_flags", []),
            "matched_terms": matched_terms,
        },
        "safety_recommendations": advice,
        "limitation_note": LIMITATION_NOTE,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
