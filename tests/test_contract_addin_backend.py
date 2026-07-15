"""WS2-4 Vertrags-/Drift-Check: addin/src/backendClient.ts  <->  backend/schemas.py

Stellt die Request-/Response-Vertraege beider Seiten automatisiert gegenueber.
Die pydantic-Modelle in ``backend/schemas.py`` sind die *Source of Truth* (sie
spiegeln die WS-1-Engine). Der TypeScript-Client ``backendClient.ts`` muss
exakt dieselben Feldnamen und Enum-Werte fuehren, sonst:

  * Request-Drift -> Backend-Modelle haben ``extra="forbid"``; ein zusaetzliches
    oder fehlendes Feld im TS-Request loest hart ``422 invalid_request`` aus.
  * Response-Drift -> der Client liest ``undefined`` fuer ein Feld, das das
    Backend (anders benannt) liefert -> stiller Funktionsausfall.

Dieser Test parst ``backendClient.ts`` als Text (kein Node/tsc noetig) und
vergleicht Feldmengen + Enum-Wertmengen mengengleich. Jede Abweichung = Drift
und wird mit klarer Richtung gemeldet (Bug an den Lead).

Revier: tests/ -- liest beide Seiten nur, aendert nichts.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TS_CLIENT = ROOT / "addin" / "src" / "backendClient.ts"
BACKEND_APP = ROOT / "backend" / "app.py"

# --------------------------------------------------------------------------- #
# TypeScript-Parsing (regex-basiert, ohne tsc)
# --------------------------------------------------------------------------- #
_IFACE_RE = re.compile(
    r"export\s+interface\s+(?P<name>\w+)\s*\{(?P<body>.*?)\}", re.DOTALL)
_FIELD_RE = re.compile(r"^\s*(?P<field>\w+)\??\s*:", re.MULTILINE)
_UNION_RE = re.compile(
    r"export\s+type\s+(?P<name>\w+)\s*=\s*(?P<rhs>[^;]+);", re.DOTALL)
_QUOTED_RE = re.compile(r"'([^']*)'")


def _strip_comments(src: str) -> str:
    """Entfernt /* */ und // Kommentare, damit Doku-Erwaehnungen nicht als
    Felder/Enum-Werte fehlinterpretiert werden."""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.DOTALL)
    src = re.sub(r"//[^\n]*", "", src)
    return src


def parse_ts_interfaces(src: str) -> dict[str, set[str]]:
    src = _strip_comments(src)
    out: dict[str, set[str]] = {}
    for m in _IFACE_RE.finditer(src):
        fields = set(_FIELD_RE.findall(m.group("body")))
        out[m.group("name")] = fields
    return out


def parse_ts_unions(src: str) -> dict[str, set[str]]:
    src = _strip_comments(src)
    out: dict[str, set[str]] = {}
    for m in _UNION_RE.finditer(src):
        vals = set(_QUOTED_RE.findall(m.group("rhs")))
        if vals:  # nur String-Literal-Unions (Ton/Laenge/Mode)
            out[m.group("name")] = vals
    return out


# --------------------------------------------------------------------------- #
# Source of Truth: pydantic-Modelle / Enums
# --------------------------------------------------------------------------- #
def _model_fields(model) -> set[str]:
    return set(model.model_fields.keys())


def _enum_values(enum_cls) -> set[str]:
    return {e.value for e in enum_cls}


# Modell (Backend)  ->  Interface-Name (TS-Client). Beide Seiten muessen
# dieselben Feldnamen fuehren (mengengleich).
def _model_pairs():
    from backend import schemas as s
    return [
        ("MailIn", s.MailIn, "MailIn"),
        ("DraftOptions", s.DraftOptions, "DraftOptions"),
        ("DraftRequest", s.DraftRequest, "DraftRequest"),
        ("DraftVariant", s.DraftVariant, "DraftVariant"),
        ("DraftResponse", s.DraftResponse, "DraftResponse"),
        ("CategorizeRequest", s.CategorizeRequest, "CategorizeRequest"),
        ("CategorizeResponse", s.CategorizeResponse, "CategorizeResponse"),
        ("ThreadMessage", s.ThreadMessage, "ThreadMessage"),
        ("SummaryRequest", s.SummaryRequest, "SummaryRequest"),
        ("SummaryResponse", s.SummaryResponse, "SummaryResponse"),
        # Phase 3 (WS3-4): CRM-Task-Vertrag muss ebenfalls driftfrei sein.
        ("TaskItem", s.TaskItem, "TaskItem"),
        ("TasksRequest", s.TasksRequest, "TasksRequest"),
        ("TasksResponse", s.TasksResponse, "TasksResponse"),
        # T15: Schreibstil-Analyse-Vertrag (samples optional sprache).
        ("StyleProfileRequest", s.StyleProfileRequest, "StyleProfileRequest"),
        ("StyleProfileResponse", s.StyleProfileResponse, "StyleProfileResponse"),
        # L2: server-seitige Schreibstil-Einstellungen (Settings-Sync).
        ("StyleSettingsRequest", s.StyleSettingsRequest, "StyleSettingsRequest"),
        ("StyleSettingsResponse", s.StyleSettingsResponse, "StyleSettingsResponse"),
    ]


def _enum_pairs():
    from backend import schemas as s
    return [
        ("Ton", s.Ton, "Ton"),
        ("Laenge", s.Laenge, "Laenge"),
        ("Mode", s.Mode, "Mode"),
    ]


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def ts_src() -> str:
    assert TS_CLIENT.exists(), f"backendClient.ts nicht gefunden: {TS_CLIENT}"
    return TS_CLIENT.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def ts_interfaces(ts_src) -> dict[str, set[str]]:
    return parse_ts_interfaces(ts_src)


@pytest.fixture(scope="module")
def ts_unions(ts_src) -> dict[str, set[str]]:
    return parse_ts_unions(ts_src)


# --------------------------------------------------------------------------- #
# Tests: Feld-Drift pro Modell
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("model_name,model,iface_name", _model_pairs(),
                         ids=[p[0] for p in _model_pairs()])
def test_model_fields_match_ts_interface(model_name, model, iface_name,
                                         ts_interfaces):
    assert iface_name in ts_interfaces, (
        f"TS-Interface '{iface_name}' fehlt in backendClient.ts "
        f"(Backend-Modell '{model_name}' hat kein Pendant). DRIFT.")
    backend_fields = _model_fields(model)
    ts_fields = ts_interfaces[iface_name]

    only_backend = backend_fields - ts_fields
    only_ts = ts_fields - backend_fields
    assert not only_backend and not only_ts, (
        f"FELD-DRIFT {model_name} <-> {iface_name}:\n"
        f"  nur im Backend (TS liest sie NICHT): {sorted(only_backend)}\n"
        f"  nur im TS-Client (Backend kennt sie NICHT -> extra=forbid 422): "
        f"{sorted(only_ts)}")


# --------------------------------------------------------------------------- #
# Tests: Enum-/Options-Wert-Drift (ton/laenge/mode)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("enum_name,enum_cls,union_name", _enum_pairs(),
                         ids=[p[0] for p in _enum_pairs()])
def test_enum_values_match_ts_union(enum_name, enum_cls, union_name, ts_unions):
    assert union_name in ts_unions, (
        f"TS-Union '{union_name}' fehlt in backendClient.ts. DRIFT.")
    backend_vals = _enum_values(enum_cls)
    ts_vals = ts_unions[union_name]
    assert backend_vals == ts_vals, (
        f"ENUM-DRIFT {enum_name} <-> {union_name}:\n"
        f"  nur im Backend: {sorted(backend_vals - ts_vals)}\n"
        f"  nur im TS-Client: {sorted(ts_vals - backend_vals)}")


# --------------------------------------------------------------------------- #
# Tests: Options-Felder (ton/laenge/sprache/varianten/mode) vollstaendig
# --------------------------------------------------------------------------- #
def test_draft_options_has_all_five_controls(ts_interfaces):
    """Die 4-Augen-UI bietet Regler Ton/Laenge/Sprache/Varianten + mode.
    Beide Seiten muessen genau diese fuenf Optionsfelder fuehren."""
    expected = {"ton", "laenge", "sprache", "varianten", "mode"}
    from backend import schemas as s
    assert _model_fields(s.DraftOptions) == expected, (
        "Backend DraftOptions weicht von erwartetem Optionssatz ab.")
    assert ts_interfaces.get("DraftOptions") == expected, (
        "TS DraftOptions weicht von erwartetem Optionssatz ab.")


def test_varianten_bounds_match():
    """varianten ist vertraglich 1..3 (Backend Field ge=1,le=3; TS-Kommentar 1..3)."""
    from backend import schemas as s
    f = s.DraftOptions.model_fields["varianten"]
    metadata = getattr(f, "metadata", [])
    ge = next((getattr(m, "ge", None) for m in metadata
               if getattr(m, "ge", None) is not None), None)
    le = next((getattr(m, "le", None) for m in metadata
               if getattr(m, "le", None) is not None), None)
    assert ge == 1 and le == 3, (
        f"varianten-Grenzen im Backend unerwartet: ge={ge}, le={le} (erwartet 1..3)")


def test_ki_generiert_present_in_all_responses(ts_interfaces):
    """KI-Kennzeichnung (EU AI Act): jede Response-Form fuehrt ki_generiert,
    sowohl Backend als auch TS-Client (Badge spiegelt es)."""
    from backend import schemas as s
    for model, iface in [(s.DraftResponse, "DraftResponse"),
                         (s.CategorizeResponse, "CategorizeResponse"),
                         (s.SummaryResponse, "SummaryResponse")]:
        assert "ki_generiert" in _model_fields(model), (
            f"Backend {model.__name__} ohne ki_generiert")
        assert "ki_generiert" in ts_interfaces.get(iface, set()), (
            f"TS {iface} ohne ki_generiert -> KI-Badge kaeme nie")


# --------------------------------------------------------------------------- #
# Test: Endpunkte, die der Client ruft, existieren im Backend
# --------------------------------------------------------------------------- #
def test_client_endpoints_exist_in_backend():
    """callDraft/callCategorize/callSummary rufen /draft /categorize /summary --
    diese Pfade muessen im Backend (app.py) als POST registriert sein."""
    ts = _strip_comments(TS_CLIENT.read_text(encoding="utf-8"))
    called = set(re.findall(r"postJson<[^>]*>\(\s*'([^']+)'", ts))
    # Fallback: direkte String-Literale der Pfade
    called |= set(re.findall(r"'(/(?:draft|categorize|summary))'", ts))
    assert {"/draft", "/categorize", "/summary"} <= called, (
        f"Client ruft nicht alle erwarteten Pfade: gefunden {sorted(called)}")

    app_src = BACKEND_APP.read_text(encoding="utf-8")
    registered = set(re.findall(r'@app\.post\(\s*"([^"]+)"', app_src))
    missing = called - registered
    assert not missing, (
        f"Client ruft Pfade, die das Backend NICHT als POST fuehrt: "
        f"{sorted(missing)} (registriert: {sorted(registered)}). DRIFT.")


# --------------------------------------------------------------------------- #
# Phase 3 (WS3-4): TaskItem-Vertrag drei-seitig deckungsgleich
#   engine.tasks  <->  backend/schemas.py  <->  addin/backendClient.ts
# --------------------------------------------------------------------------- #
TASK_ITEM_FIELDS = {"titel", "faelligkeit", "zuweisung_vorschlag", "quelle"}


def test_taskitem_fields_engine_backend_addin_align(ts_interfaces):
    """Die vier TaskItem-Felder muessen auf ALLEN drei Seiten identisch sein:
    Engine (TASK_SCHEMA_BEISPIEL + tatsaechliche extract_tasks-Ausgabe),
    Backend (schemas.TaskItem) und Add-in (TS-Interface TaskItem)."""
    from backend import schemas as s
    from engine.tasks import TASK_SCHEMA_BEISPIEL

    backend_fields = _model_fields(s.TaskItem)
    engine_fields = set(TASK_SCHEMA_BEISPIEL)
    ts_fields = ts_interfaces.get("TaskItem")

    assert ts_fields is not None, "TS-Interface 'TaskItem' fehlt in backendClient.ts. DRIFT."
    assert engine_fields == TASK_ITEM_FIELDS, (
        f"Engine TASK_SCHEMA_BEISPIEL weicht ab: {sorted(engine_fields)}")
    assert backend_fields == TASK_ITEM_FIELDS, (
        f"Backend TaskItem weicht ab: {sorted(backend_fields)}")
    assert ts_fields == TASK_ITEM_FIELDS, (
        f"TS TaskItem weicht ab: {sorted(ts_fields)}")


def test_extract_tasks_emits_exact_task_fields(monkeypatch):
    """Die LIVE-Ausgabe von extract_tasks (gemockt) fuehrt genau die TaskItem-
    Felder -- sonst liest das Add-in undefined / das Backend-Modell verwirft."""
    import json as _json

    import engine.tasks as etasks
    from engine.tasks import extract_tasks

    monkeypatch.setattr(etasks, "llm_complete",
                        lambda *a, **k: _json.dumps({"tasks": [{
                            "titel": "T", "faelligkeit": "2026-06-30",
                            "zuweisung_vorschlag": "ignoriert", "quelle": "q"}]}))
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert set(r) == {"ki_generiert", "tasks", "status", "hinweis"}
    assert set(r["tasks"][0]) == TASK_ITEM_FIELDS
    assert r["tasks"][0]["zuweisung_vorschlag"] is None   # hart null (MVP)


def test_tasks_response_shape_matches_addin(ts_interfaces):
    """TasksResponse-Felder (ki_generiert/tasks/status/hinweis) deckungsgleich."""
    from backend import schemas as s
    expected = {"ki_generiert", "tasks", "status", "hinweis"}
    assert _model_fields(s.TasksResponse) == expected
    assert ts_interfaces.get("TasksResponse") == expected
