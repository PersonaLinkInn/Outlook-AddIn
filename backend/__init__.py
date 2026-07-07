"""backend/ -- EU-HTTP-Service (WS-2), exponiert den engine/-Kern.

Die ASGI-App liegt in ``backend.app:app`` (FastAPI). WS-3 (azure-platform)
hostet sie wahlweise via uvicorn ODER als Azure Function/Container -- der
Hosting-Wrapper ist NICHT Teil dieses Reviers.

Oeffentliche Bausteine:
  app             -- die fertige ASGI-App (``from backend import app``)
  create_app      -- App-Factory (erlaubt Injektion fuer Tests)
  Settings        -- aus Env geladene Konfiguration
  TokenValidator  -- JWT-Validierung nach graph/Token-Contract.md Sec.2
"""
from .app import app, create_app
from .config import Settings, load_settings
from .auth import TokenValidator

__all__ = ["app", "create_app", "Settings", "load_settings", "TokenValidator"]
