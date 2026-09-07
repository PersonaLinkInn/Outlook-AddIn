"""Unit-Tests: analyze_style (engine/style.py) -- Schreibstil-Profil aus
gesendeten Mails (T15). LLM via gepatchtem llm_complete.
"""
import json

import pytest

import engine.style as estyle
from engine.style import analyze_style


def recording_fake(payload):
    seen = {}

    def _fake(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        seen["system"] = system
        seen["user"] = user_msg
        seen["max_tokens"] = max_tokens
        return json.dumps(payload) if not isinstance(payload, str) else payload

    return _fake, seen


PROFILE = {"stil_profil": "- Anrede: Hallo [Name]\n- Abschluss: Beste Gruesse"}


def test_analyze_style_basic(monkeypatch):
    fake, seen = recording_fake(PROFILE)
    monkeypatch.setattr(estyle, "llm_complete", fake)
    r = analyze_style({}, ["Hallo, anbei das Angebot. Beste Gruesse"], sprache="de")
    assert r["ki_generiert"] is True
    assert r["analysierte"] == 1
    assert "Beste Gruesse" in r["stil_profil"]
    # Prompt verlangt Anonymitaet + Nur-Formulierung im Output.
    assert "ANONYMITAET" in seen["system"]
    assert "NUR FORMULIERUNG" in seen["system"]


def test_empty_samples_no_llm_call(monkeypatch):
    called = {"n": 0}

    def boom(*a, **k):
        called["n"] += 1
        return "{}"

    monkeypatch.setattr(estyle, "llm_complete", boom)
    r = analyze_style({}, [], sprache="de")
    assert r == {"ki_generiert": True, "stil_profil": "", "analysierte": 0}
    assert called["n"] == 0                        # kein LLM-Call bei leerer Eingabe


def test_whitespace_and_nonstring_samples_filtered(monkeypatch):
    fake, seen = recording_fake(PROFILE)
    monkeypatch.setattr(estyle, "llm_complete", fake)
    r = analyze_style({}, ["  ", None, 123, "echte Mail"], sprache="de")
    assert r["analysierte"] == 1                    # nur die eine echte Probe
    assert "echte Mail" in seen["user"]


def test_samples_are_capped(monkeypatch):
    fake, seen = recording_fake(PROFILE)
    monkeypatch.setattr(estyle, "llm_complete", fake)
    many = [f"Mail {i}" for i in range(estyle.MAX_SAMPLES + 20)]
    r = analyze_style({}, many, sprache="de")
    assert r["analysierte"] == estyle.MAX_SAMPLES   # Menge hart gekappt


def test_long_sample_char_capped(monkeypatch):
    fake, seen = recording_fake(PROFILE)
    monkeypatch.setattr(estyle, "llm_complete", fake)
    huge = "A" * (estyle.MAX_SAMPLE_CHARS + 500)
    analyze_style({}, [huge], sprache="de")
    assert "A" * estyle.MAX_SAMPLE_CHARS in seen["user"]
    assert "A" * (estyle.MAX_SAMPLE_CHARS + 1) not in seen["user"]


def test_profile_output_capped(monkeypatch):
    fake, _ = recording_fake({"stil_profil": "Z" * (estyle.MAX_PROFILE_CHARS + 999)})
    monkeypatch.setattr(estyle, "llm_complete", fake)
    r = analyze_style({}, ["Mail"], sprache="de")
    assert len(r["stil_profil"]) == estyle.MAX_PROFILE_CHARS


def test_sprache_reaches_prompt(monkeypatch):
    fake, seen = recording_fake(PROFILE)
    monkeypatch.setattr(estyle, "llm_complete", fake)
    analyze_style({}, ["Mail"], sprache="en")
    assert "'en'" in seen["system"]
