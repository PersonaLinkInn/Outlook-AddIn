"""Erzwingt die EU-Datenresidenz-Regel fuer Bedrock-Modell-IDs (CLAUDE.md):

    "Regel ohne Ausnahme: nur Profile mit `eu.`-Praefix. Die `global.`-Varianten
     derselben Modelle routen weltweit und brechen die EU-Zusage, ohne einen
     Fehler zu werfen. Ein Test muss sicherstellen, dass keine Modell-ID ohne
     `eu.`-Praefix in den Code gelangt."

Der Test scannt Code + Konfiguration (Python/JSON/Bicep/*.example) nach Bedrock-
Anthropic-Inferenzprofilen der Form ``<region>.anthropic.claude...`` bzw. der
region-losen ``anthropic.claude...`` und verlangt bei JEDEM Fund den
``eu.``-Praefix. Bewusst NICHT gescannt: ``tests/`` (enthaelt zum Pruefen der
Ablehnung absichtlich ``global.``/``us.``-IDs) und ``docs/`` (Prosa/Warnungen).
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

SCAN_EXTS = {".py", ".json", ".bicep", ".bicepparam"}
SKIP_DIRS = {"tests", "docs", "node_modules", ".git", "dist", "dist-test",
             "__pycache__", ".deploy", ".python_packages", ".pytest_cache",
             ".claude", ".vscode"}

# Bedrock-Claude-Modell-/Inferenzprofil-ID: optionaler Region-Praefix +
# "anthropic.claude" + Rest. Trifft "eu./us./global./apac.anthropic.claude..."
# UND das region-lose "anthropic.claude..."; NICHT "api.anthropic.com" oder den
# Anthropic-nativen Namen "claude-sonnet-5" (ohne "anthropic.").
MODEL_RE = re.compile(r"(?:[A-Za-z0-9]+\.)?anthropic\.claude[\w.:-]*")


def _scan_files():
    for p in REPO.rglob("*"):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(REPO).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if p.suffix not in SCAN_EXTS and not p.name.endswith(".example"):
            continue
        yield p


def test_no_non_eu_bedrock_model_id_in_code_or_config():
    offenders = []
    for p in _scan_files():
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in MODEL_RE.finditer(text):
            hit = m.group(0)
            if not hit.startswith("eu.anthropic.claude"):
                line = text.count("\n", 0, m.start()) + 1
                offenders.append(f"{p.relative_to(REPO)}:{line}: {hit}")
    assert not offenders, (
        "Bedrock-Modell-ID(s) OHNE 'eu.'-Praefix in Code/Konfiguration gefunden "
        "(EU-Datenresidenz, Regel ohne Ausnahme) -- 'global.'/'us.'/'apac.'/"
        "region-los sind verboten:\n  " + "\n  ".join(offenders))
