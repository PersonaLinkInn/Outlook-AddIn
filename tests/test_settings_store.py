"""Unit-Tests fuer den Settings-Store (backend/settings_store.py).

Deckt die REINE, offline-testbare In-Memory-Variante ab (Round-Trip, Kappung,
Defaults) und den fehlertoleranten ``build_settings_store`` (RuntimeError, wenn
kein Storage konfigurierbar ist -- kein echtes Azure noetig).
"""
import pytest

from backend.settings_store import (SIGNATUR_MAX_CHARS, STIL_PROFIL_MAX_CHARS,
                                     InMemorySettingsStore, build_settings_store)


# --------------------------------------------------------------------------- #
# InMemorySettingsStore
# --------------------------------------------------------------------------- #
def test_get_unknown_user_returns_empty_defaults():
    store = InMemorySettingsStore()
    assert store.get("nie-gesehen") == {"stil_profil": "", "signatur": ""}


def test_put_then_get_roundtrip():
    store = InMemorySettingsStore()
    store.put("oid-1", "mein Stil", "meine Signatur")
    assert store.get("oid-1") == {"stil_profil": "mein Stil",
                                   "signatur": "meine Signatur"}


def test_users_are_isolated():
    store = InMemorySettingsStore()
    store.put("oid-a", "A", "aSig")
    store.put("oid-b", "B", "bSig")
    assert store.get("oid-a") == {"stil_profil": "A", "signatur": "aSig"}
    assert store.get("oid-b") == {"stil_profil": "B", "signatur": "bSig"}


def test_put_overwrites_previous_value():
    store = InMemorySettingsStore()
    store.put("oid-1", "alt", "altSig")
    store.put("oid-1", "neu", "neuSig")
    assert store.get("oid-1") == {"stil_profil": "neu", "signatur": "neuSig"}


def test_values_are_capped_to_contract_limits():
    store = InMemorySettingsStore()
    store.put("oid-1", "x" * (STIL_PROFIL_MAX_CHARS + 500),
              "y" * (SIGNATUR_MAX_CHARS + 500))
    got = store.get("oid-1")
    assert len(got["stil_profil"]) == STIL_PROFIL_MAX_CHARS
    assert len(got["signatur"]) == SIGNATUR_MAX_CHARS


def test_put_none_values_become_empty_strings():
    store = InMemorySettingsStore()
    store.put("oid-1", None, None)
    assert store.get("oid-1") == {"stil_profil": "", "signatur": ""}


# --------------------------------------------------------------------------- #
# build_settings_store -- fehlertolerant (RuntimeError ohne Storage)
# --------------------------------------------------------------------------- #
def test_build_settings_store_raises_without_storage(monkeypatch):
    """Kein Connection-String und kein MI-Account -> RuntimeError (Aufrufer
    faellt auf In-Memory zurueck). Gilt auch, wenn azure-data-tables lokal
    nicht installiert ist (dann bricht schon der Import mit RuntimeError)."""
    monkeypatch.delenv("AzureWebJobsStorage", raising=False)
    monkeypatch.delenv("AzureWebJobsStorage__accountName", raising=False)
    with pytest.raises(RuntimeError):
        build_settings_store()
