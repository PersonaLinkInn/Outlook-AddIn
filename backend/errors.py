"""Strukturierte Fehlerantworten ``{error:{code,message}}``.

Niemals Stacktraces, Token oder Mail-Inhalte in die Antwort schreiben
(DSGVO/Datenminimierung, backend-api-design Sec.Querschnitt).
"""
from __future__ import annotations

from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Vom Service kontrolliert ausgeloeste Fehler mit HTTP-Status + Code."""

    def __init__(self, status_code: int, code: str, message: str,
                 headers: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers or {}


def error_response(status_code: int, code: str, message: str,
                   correlation_id: str | None = None,
                   headers: dict | None = None) -> JSONResponse:
    """Baut die einheitliche Fehlernutzlast."""
    body = {"error": {"code": code, "message": message}}
    if correlation_id:
        body["error"]["correlation_id"] = correlation_id
    return JSONResponse(status_code=status_code, content=body,
                        headers=headers or {})
