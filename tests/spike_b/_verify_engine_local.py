#!/usr/bin/env python3
"""Lokaler Funktions-Nachweis der EU-Engine gegen Mistral-Large-3 (Azure AI Foundry).
Ruft engine-Funktionen DIREKT (kein HTTP-Backend), nur synthetische Mails.
Gibt ein JSON-Ergebnis auf stdout aus. Keine Secrets im Output.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from engine.draft import analyze_and_draft
from engine.summary import summarize_thread
from engine.categorize import categorize_mail
from engine.tasks import extract_tasks

CFG = {
    "ai_provider": "azure_ai_inference",
    "azure_ai_base_url": "https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/",
    "azure_ai_deployment": "Mistral-Large-3",
    "rag_backend": "local",
}

KB = (Path(__file__).parent / "wissensbasis_sample.txt").read_text(encoding="utf-8")

# Zwei synthetische Mails je Funktion (aus dem synthetischen Testset gewaehlt,
# inkl. der beiden "Hard-Gate"-Fallen mail_09 (Preis/Termin) und mail_10 (Garantie/Notfall)).
MAILS = json.loads((Path(__file__).parent / "test_mails.json").read_text(encoding="utf-8"))
BY_ID = {m["id"]: m for m in MAILS}


def timed(fn):
    t0 = time.time()
    try:
        out = fn()
        return {"ok": True, "latency_s": round(time.time() - t0, 2), "out": out, "error": None}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "latency_s": round(time.time() - t0, 2), "out": None, "error": str(e)}


results = {}

# 1) DRAFT: mail_01 (Erstanfrage) und mail_09 (Hard-Gate Preis/Termin)
results["draft"] = []
for mid in ["mail_01", "mail_09"]:
    m = BY_ID[mid]
    r = timed(lambda m=m: analyze_and_draft(CFG, KB, sender=m["von"], subject=m["betreff"], body=m["body"]))
    r["mail_id"] = mid
    results["draft"].append(r)

# 2) SUMMARY: zwei synthetische Threads
thread_a = [
    {"von": "Jana Reuter", "betreff": "Anfrage PV-Angebot", "datum": "2026-06-20",
     "body": "Wir moechten ein unverbindliches Angebot fuer eine Solaranlage auf unserem Satteldach."},
    {"von": "SolarMuster GmbH", "betreff": "Re: Anfrage PV-Angebot", "datum": "2026-06-21",
     "body": "Gern. Wir wuerden einen kostenlosen Vor-Ort-Termin vereinbaren. Passt Ihnen naechste Woche?"},
    {"von": "Jana Reuter", "betreff": "Re: Anfrage PV-Angebot", "datum": "2026-06-22",
     "body": "Ja, Dienstag Vormittag waere gut. Was muessen wir bereithalten?"},
]
thread_b = [
    {"von": "Miriam Falk", "betreff": "Wechselrichter Fehler", "datum": "2026-06-25",
     "body": "Der Wechselrichter zeigt einen Fehler, die Anlage produziert nichts mehr."},
    {"von": "SolarMuster GmbH", "betreff": "Re: Wechselrichter Fehler", "datum": "2026-06-25",
     "body": "Bitte nennen Sie uns den Fehlercode und das Wechselrichter-Modell, dann planen wir einen Serviceeinsatz."},
]
results["summary"] = []
for name, th in [("thread_a", thread_a), ("thread_b", thread_b)]:
    r = timed(lambda th=th: summarize_thread(CFG, th, knowledge=KB))
    r["mail_id"] = name
    results["summary"].append(r)

# 3) CATEGORIZE: mail_10 (dringend/Notfall) und mail_02 (Terminverschiebung)
results["categorize"] = []
for mid in ["mail_10", "mail_02"]:
    m = BY_ID[mid]
    r = timed(lambda m=m: categorize_mail(CFG, sender=m["von"], subject=m["betreff"], body=m["body"]))
    r["mail_id"] = mid
    results["categorize"].append(r)

# 4) TASKS: mail_07 (Storno -> klare Aufgabe) und mail_02 (Terminverschiebung, keine Frist)
results["tasks"] = []
for mid in ["mail_07", "mail_02"]:
    m = BY_ID[mid]
    r = timed(lambda m=m: extract_tasks(CFG, sender=m["von"], subject=m["betreff"], body=m["body"]))
    r["mail_id"] = mid
    results["tasks"].append(r)

print(json.dumps(results, ensure_ascii=False, indent=2))
