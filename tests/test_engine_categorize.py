"""Unit-Tests: categorize_mail (engine/categorize.py). LLM gepatcht.

Schwerpunkt: Enum-Whitelist (Kategorie/Dringlichkeit) und Label-Normalisierung.
"""
import json

import pytest

import engine.categorize as ecat
from engine.categorize import DRINGLICHKEITEN, KATEGORIEN, categorize_mail


def _patch(monkeypatch, payload):
    monkeypatch.setattr(ecat, "llm_complete",
                        lambda *a, **k: json.dumps(payload))


def test_categorize_contract(monkeypatch):
    _patch(monkeypatch, {"kategorie": "reklamation", "dringlichkeit": "hoch",
                         "antwort_noetig": True,
                         "labels": ["Wechselrichter", "GARANTIE", "garantie"]})
    r = categorize_mail({}, "k@x.de", "Fehler", "Wechselrichter defekt")
    assert r["ki_generiert"] is True
    assert r["kategorie"] == "reklamation"
    assert r["dringlichkeit"] == "hoch"
    assert r["antwort_noetig"] is True
    # Labels kleingeschrieben, getrimmt, max. 4.
    assert all(l == l.lower() for l in r["labels"])
    assert r["labels"][0] == "wechselrichter"


@pytest.mark.parametrize("bad_kat", ["unsinn", "", "ERSTANFRAGE!!", "phishing"])
def test_invalid_category_falls_back_to_sonstiges(monkeypatch, bad_kat):
    _patch(monkeypatch, {"kategorie": bad_kat, "dringlichkeit": "normal",
                         "labels": []})
    r = categorize_mail({}, "k@x.de", "s", "b")
    assert r["kategorie"] == "sonstiges"
    assert r["kategorie"] in KATEGORIEN


@pytest.mark.parametrize("bad_dring", ["panik", "URGENT", "", "mittel"])
def test_invalid_urgency_falls_back_to_normal(monkeypatch, bad_dring):
    _patch(monkeypatch, {"kategorie": "spam", "dringlichkeit": bad_dring,
                         "labels": []})
    r = categorize_mail({}, "k@x.de", "s", "b")
    assert r["dringlichkeit"] == "normal"
    assert r["dringlichkeit"] in DRINGLICHKEITEN


def test_valid_enums_pass_through(monkeypatch):
    for kat in KATEGORIEN:
        for dring in DRINGLICHKEITEN:
            _patch(monkeypatch, {"kategorie": kat, "dringlichkeit": dring,
                                 "labels": []})
            r = categorize_mail({}, "k@x.de", "s", "b")
            assert r["kategorie"] == kat
            assert r["dringlichkeit"] == dring


def test_labels_capped_at_four(monkeypatch):
    _patch(monkeypatch, {"kategorie": "lieferant", "dringlichkeit": "niedrig",
                         "labels": ["a", "b", "c", "d", "e", "f"]})
    r = categorize_mail({}, "k@x.de", "s", "b")
    assert len(r["labels"]) == 4


def test_antwort_noetig_defaults_true(monkeypatch):
    _patch(monkeypatch, {"kategorie": "sonstiges", "dringlichkeit": "normal"})
    r = categorize_mail({}, "k@x.de", "s", "b")
    assert r["antwort_noetig"] is True
