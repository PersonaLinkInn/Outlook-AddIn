"""Token-Validierung nach graph/Token-Contract.md Sec.2 (WS-4-Vertrag).

Reine Public-Key-Validierung (kein Graph-Call, kein OBO, kein Backend-Secret).
Pflicht-Pruefungen (Sec.2.1):
  1 Signatur RS256 gegen JWKS-Key (kid-Match); alg:none / non-RS256 hart ablehnen.
  2 Issuer exakt = Pilot-Tenant /v2.0.
  3 Audience = Backend-Client-ID ODER api://<id>.
  4 exp/nbf/iat gueltig (Leeway ~120s).
  5 scp enthaelt access_as_user.
  6 ver == 2.0.

Verhalten: fehlt/ungueltig -> InvalidTokenError (Middleware -> 401);
gueltig aber Scope fehlt -> MissingScopeError (Middleware -> 403).
**Token/Claims werden NIE geloggt** (DSGVO-Datenminimierung).

Der JWKS-Client wird gecacht und ist Key-Rotations-tolerant (bei unbekanntem
kid wird der JWK-Satz einmal neu geladen). Fuer Tests/CI ist ein
``signing_key_resolver`` injizierbar, sodass die Validierungslogik ohne echte
Secrets und ohne Netzwerk gegen einen Test-JWKS nachgewiesen werden kann.
"""
from __future__ import annotations

from typing import Callable, Optional

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError


class AuthError(Exception):
    """Basisklasse fuer Auth-Fehler (nie mit Token-Inhalt befuellen)."""


class InvalidTokenError(AuthError):
    """Fuehrt in der Middleware zu HTTP 401."""


class MissingScopeError(AuthError):
    """Gueltiges Token, aber erforderlicher Scope fehlt -> HTTP 403."""


class TokenValidator:
    """Validiert ein Bearer-Token gemaess Token-Contract Sec.2.

    Parameter:
      issuer, audiences, jwks_url, required_scope, token_version, leeway
      signing_key_resolver: optionaler Callable(token)->key fuer Tests
                            (umgeht den Netz-JWKS; sonst PyJWKClient).
    """

    def __init__(self, issuer: str, audiences: list, jwks_url: str,
                 required_scope: str = "access_as_user",
                 token_version: str = "2.0", leeway: int = 120,
                 signing_key_resolver: Optional[Callable[[str], object]] = None):
        if not audiences:
            raise ValueError("TokenValidator erfordert mindestens eine Audience "
                             "(BACKEND_APP_ID nicht gesetzt).")
        self.issuer = issuer
        self.audiences = list(audiences)
        self.jwks_url = jwks_url
        self.required_scope = required_scope
        self.token_version = token_version
        self.leeway = leeway
        self._resolver = signing_key_resolver
        self._jwk_client: Optional[PyJWKClient] = None

    # -- JWKS / Key-Beschaffung (gecacht, rotations-tolerant) -------------- #
    def _client(self) -> PyJWKClient:
        if self._jwk_client is None:
            self._jwk_client = PyJWKClient(self.jwks_url, cache_keys=True)
        return self._jwk_client

    def _signing_key(self, token: str):
        if self._resolver is not None:
            return self._resolver(token)
        try:
            return self._client().get_signing_key_from_jwt(token).key
        except PyJWKClientError:
            # Key-Rotation: kid unbekannt -> JWK-Satz einmal frisch laden.
            self._jwk_client = PyJWKClient(self.jwks_url, cache_keys=True)
            try:
                return self._client().get_signing_key_from_jwt(token).key
            except PyJWKClientError as e:
                raise InvalidTokenError("signing key not found") from e

    # -- Hauptvalidierung -------------------------------------------------- #
    def validate(self, token: str) -> dict:
        """Gibt bei Erfolg die Claims zurueck; wirft sonst Auth-Fehler.

        Die zurueckgegebenen Claims duerfen NICHT geloggt werden -- nur bei
        Bedarf pseudonyme Felder (oid/tid) fuer Audit verwenden.
        """
        if not token:
            raise InvalidTokenError("missing bearer token")

        # Header vorab pruefen: alg:none und non-RS256 hart ablehnen (Sec.2.1 #1).
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as e:
            raise InvalidTokenError("malformed token header") from e
        if (header.get("alg") or "").upper() != "RS256":
            raise InvalidTokenError("unsupported alg (RS256 required)")

        signing_key = self._signing_key(token)

        try:
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256"],
                audience=self.audiences,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "nbf", "iat", "aud", "iss"]},
            )
        except jwt.PyJWTError as e:
            # Bewusst generische Meldung -> keine Token-Details nach aussen.
            raise InvalidTokenError("token validation failed") from e

        # Version (Sec.2.1 #6)
        if str(claims.get("ver")) != self.token_version:
            raise InvalidTokenError("unexpected token version")

        # Scope (Sec.2.1 #5): scp ist ein space-separierter String.
        scopes = str(claims.get("scp", "")).split()
        if self.required_scope not in scopes:
            raise MissingScopeError(
                f"missing scope {self.required_scope}")

        return claims


def build_validator(settings) -> TokenValidator:
    """Erzeugt den Validator aus den Settings (None, wenn Auth nicht konfiguriert)."""
    if not settings.auth_configured:
        return None
    return TokenValidator(
        issuer=settings.issuer,
        audiences=settings.allowed_audiences,
        jwks_url=settings.jwks_url,
        required_scope=settings.required_scope,
        token_version=settings.token_version,
        leeway=settings.clock_skew,
    )
