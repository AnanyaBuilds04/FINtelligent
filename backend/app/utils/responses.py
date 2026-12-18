"""Consistent REST API response envelopes."""

from typing import Any
from flask import jsonify


def ok(data: Any = None, status: int = 200, meta: dict[str, Any] | None = None):
    payload: dict[str, Any] = {
        "success": True,
        "data": data,
        "error": None,
    }
    if meta is not None:
        payload["meta"] = meta
    return jsonify(payload), status


def err(
    code: str,
    message: str,
    status: int = 400,
    fields: dict[str, str] | None = None,
):
    payload = {
        "success": False,
        "data": None,
        "error": {
            "code": code,
            "message": message,
            "fields": fields or {},
        },
    }
    return jsonify(payload), status
