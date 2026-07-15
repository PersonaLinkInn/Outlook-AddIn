"""Unit-Tests: engine/signature.py -- server-seitiger Python-Spiegel der
Signatur-Logik aus addin/src/signature.ts.

Prueft die Paritaet zum TS-Verhalten (normalizeSignature/appendSignature):
Normalisierung (CRLF/Trailing-WS/Trim/Kappung) und verbatim-idempotentes
Anhaengen. Rein, offline, ohne Netz/LLM.
"""
from engine.signature import (MAX_SIGNATURE_CHARS, append_signature,
                              normalize_signature)


# --------------------------------------------------------------------------- #
# normalize_signature (Spiegel von normalizeSignature)
# --------------------------------------------------------------------------- #
def test_normalize_crlf_and_trailing_ws_and_trim():
    raw = "  Max Muster \r\n Solar GmbH \t\n  "
    assert normalize_signature(raw) == "Max Muster\n Solar GmbH"


def test_normalize_none_and_empty():
    assert normalize_signature(None) == ""
    assert normalize_signature("") == ""
    assert normalize_signature("   \n  ") == ""


def test_normalize_caps_length():
    assert len(normalize_signature("x" * (MAX_SIGNATURE_CHARS + 500))) == MAX_SIGNATURE_CHARS


# --------------------------------------------------------------------------- #
# append_signature (Spiegel von appendSignature)
# --------------------------------------------------------------------------- #
SIG = "Mit freundlichen Gruessen\nMax Muster\nSolar GmbH"


def test_append_adds_signature_with_blank_line():
    out = append_signature("Guten Tag,\n\ndanke fuer Ihre Anfrage.", SIG)
    assert out == "Guten Tag,\n\ndanke fuer Ihre Anfrage.\n\n" + SIG
    assert out.endswith(SIG)


def test_append_is_verbatim():
    # Signatur unveraendert (kein Umformulieren) im Ergebnis enthalten.
    assert SIG in append_signature("Text", SIG)


def test_append_idempotent_no_double():
    once = append_signature("Hallo", SIG)
    twice = append_signature(once, SIG)
    assert once == twice                      # kein zweites Anhaengen
    assert twice.count("Solar GmbH") == 1


def test_append_empty_signature_returns_text_unchanged():
    assert append_signature("Nur Text", "") == "Nur Text"
    assert append_signature("Nur Text", None) == "Nur Text"


def test_append_empty_text_returns_only_signature():
    assert append_signature("", SIG) == SIG
    assert append_signature("   \n ", SIG) == SIG
