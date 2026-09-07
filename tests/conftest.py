"""Gemeinsame pytest-Fixtures fuer die WS-5-Testsuite (Revier: tests/).

Stellt bereit:
  * ``sys.path``-Eintrag auf den Projekt-Root (engine/, backend/ importierbar).
  * Ein EIGENES RSA-Test-Schluesselpaar + Token-Factory (KEINE echten Secrets,
    kein Netz) zum Nachweis der Token-Validierung (graph/Token-Contract.md Sec.2).
  * Einen injizierbaren ``TokenValidator`` (signing_key_resolver -> Test-Public-Key).
  * Fake-``llm_complete``-Bausteine, damit Engine/Backend ohne ANTHROPIC_API_KEY
    und ohne Netzcall real durchlaufen.

Alle Testdaten sind synthetisch/fiktiv (keine echten personenbezogenen Daten).
"""
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
import jwt  # noqa: E402

from backend.config import PILOT_TENANT_ID  # noqa: E402

# --------------------------------------------------------------------------- #
# Konstanten (fiktiv) -- kein echtes Secret, keine reale App-ID.
# --------------------------------------------------------------------------- #
APP_ID = "00000000-aaaa-bbbb-cccc-111122223333"   # FIKTIVE Test-Backend-App-ID
ISSUER = f"https://login.microsoftonline.com/{PILOT_TENANT_ID}/v2.0"

# Test-Schluesselpaare (nur fuer diesen Nachweis erzeugt; session-weit gecacht).
_PRIV = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUB = _PRIV.public_key()
_OTHER_PRIV = rsa.generate_private_key(public_exponent=65537, key_size=2048)


# --------------------------------------------------------------------------- #
# Auth-Helfer
# --------------------------------------------------------------------------- #
def make_token(*, aud=APP_ID, iss=ISSUER, scp="access_as_user", ver="2.0",
               alg="RS256", key=_PRIV, exp_delta=600, nbf_delta=-60,
               kid="test-key-1", oid="test-oid"):
    """Erzeugt ein selbst signiertes Test-JWT (Default: gueltig nach Contract).

    ``oid`` ist der Objekt-ID-Claim (Nutzer-Schluessel der Settings-Ablage);
    Default ``test-oid`` haelt bestehende Tests unveraendert."""
    now = int(time.time())
    claims = {"aud": aud, "iss": iss, "scp": scp, "ver": ver,
              "iat": now, "nbf": now + nbf_delta, "exp": now + exp_delta,
              "oid": oid, "tid": PILOT_TENANT_ID}
    signing = "secret" if alg == "HS256" else key
    return jwt.encode(claims, signing, algorithm=alg, headers={"kid": kid})


@pytest.fixture
def token_factory():
    """Gibt die Token-Factory als Fixture zurueck (bequem in Tests aufrufbar)."""
    return make_token


@pytest.fixture
def other_priv():
    """Fremder Privatschluessel -> erzeugt Tokens mit ungueltiger Signatur."""
    return _OTHER_PRIV


@pytest.fixture
def test_validator():
    """TokenValidator, dessen Signaturpruefung gegen den Test-Public-Key laeuft
    (Resolver injiziert -> kein Netz, kein echter JWKS)."""
    from backend.auth import TokenValidator
    return TokenValidator(
        issuer=ISSUER, audiences=[APP_ID, f"api://{APP_ID}"],
        jwks_url="https://unused.example/keys",
        required_scope="access_as_user", token_version="2.0", leeway=120,
        signing_key_resolver=lambda token: _PUB)


# --------------------------------------------------------------------------- #
# Realdaten (synthetische Testmails) + Wissensbasis-Pfad
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def test_mails():
    return json.loads((ROOT / "tests" / "spike_b" / "test_mails.json")
                      .read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def kb_sample_path():
    return str(ROOT / "tests" / "spike_b" / "wissensbasis_sample.txt")


@pytest.fixture(scope="session")
def kb_sample_text(kb_sample_path):
    return Path(kb_sample_path).read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Fake-LLM-Bausteine (schema-treu, gegroundet) -- patchbar je Engine-Modul.
# --------------------------------------------------------------------------- #
def fake_llm_reply(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
    """Schema-treue reply-Antwort; verifiziert zugleich Grounding + Guardrails."""
    assert "WISSENSBASIS" in system
    assert "VIER VERBINDLICHE REGELN" in system
    return json.dumps({
        "kategorie": "erstanfrage",
        "dringlichkeit": "normal",
        "antwort_noetig": True,
        "zusammenfassung": ["Erstanfrage PV-Angebot", "Satteldach Sued"],
        "varianten": [{
            "betreff": "Ihre Anfrage zur Photovoltaik-Anlage",
            "antwort": "Sehr geehrte Frau Reuter,\n\nvielen Dank fuer Ihr "
                       "Interesse. Mit freundlichen Gruessen\nSolarMuster GmbH"},
        ],
    })


def fake_llm_improve(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
    assert "ERFINDE NICHTS" in system
    return json.dumps({"varianten": [{
        "betreff": "Rueckfrage zur Rechnung",
        "antwort": "Sehr geehrte Damen und Herren, koennten Sie mir die "
                   "Positionen erlaeutern? Mit freundlichen Gruessen"}]})


def fake_llm_summary(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
    return json.dumps({
        "zusammenfassung": "Kunde fragt nach Status; Auftragsnummer fehlt.",
        "kernpunkte": ["Statusanfrage", "Auftragsnummer fehlt"],
        "antwortoptionen": ["Um Auftragsnummer bitten", "Pruefung zusagen"]})


def fake_llm_categorize(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
    return json.dumps({"kategorie": "reklamation", "dringlichkeit": "hoch",
                       "antwort_noetig": True,
                       "labels": ["wechselrichter", "garantie"]})


def fake_llm_tasks(cfg, system, user_msg, max_tokens=700, timeout=90, **kw):
    """Schema-treue tasks-Antwort (Phase 3): genau EINE belegbare Aufgabe,
    keine Faelligkeit (nicht im Text), zuweisung_vorschlag null. Verifiziert
    zugleich, dass der Extraktions-Prompt die Guardrails traegt (Grounding /
    No-Invent / keine Personen-Zuweisung)."""
    assert "ERFINDE NICHTS" in system
    assert "zuweisung_vorschlag" in system
    return json.dumps({"tasks": [{
        "titel": "Unverbindliches Angebot fuer Photovoltaik-Anlage erstellen",
        "faelligkeit": None,
        "zuweisung_vorschlag": None,
        "quelle": "wuerden gern ein unverbindliches Angebot erhalten"}]})


def fake_llm_tasks_empty(cfg, system, user_msg, max_tokens=700, timeout=90, **kw):
    """Mail ohne klare Aufgabe -> LEERE Liste (Guardrail: nichts erfinden)."""
    return json.dumps({"tasks": []})
