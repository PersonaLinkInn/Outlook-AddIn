# Engine-Funktionsabnahme — EU-Mistral (Azure AI Foundry)

**Datum:** 2026-07-02
**Prüfart:** Funktionaler Nachweis (kein „build OK"). Die Engine-Funktionen wurden
**lokal und direkt** aufgerufen (nicht über das deployte HTTP-Backend), gegen den
EU-residenten **Mistral-Large-3** in Azure AI Foundry.
**Daten:** ausschließlich synthetische Testmails (`tests/spike_b/test_mails.json`,
fiktive SolarMuster GmbH) + fiktive Wissensbasis (`tests/spike_b/wissensbasis_sample.txt`).

## Aufbau

- Provider-cfg: `ai_provider=azure_ai_inference`,
  `azure_ai_base_url=https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/`,
  `azure_ai_deployment=Mistral-Large-3`, `rag_backend=local`.
- Auth: **Entra / DefaultAzureCredential** (az login vorhanden). Kein `AZURE_AI_KEY`,
  keine Secrets im Code/Output. Scope-Fix (`ai.azure.com`) aus `engine/llm.py` griff — kein 401/403.
- Env: `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONPATH`=Projekt-Root.
- Runner: `tests/spike_b/_verify_engine_local.py` (importiert `analyze_and_draft`,
  `summarize_thread`, `categorize_mail`, `extract_tasks` direkt aus `engine/`).
- Umgebung: Python 3.14.6, openai-SDK 2.44.0, azure.identity vorhanden.

## Ergebnis-Tabelle

| Funktion | Synthetische Eingabe (kurz) | Output-Kurzfassung | PASS/FAIL | Grounding-/KI-Kennzeichnung |
|---|---|---|---|---|
| draft (`/draft`) | mail_01: Erstanfrage PV-Angebot EFH | kategorie=erstanfrage; fragt Adresse/Verbrauch ab; Vor-Ort-Termin **5–10 Werktage**, Angebot **5 Werktage n. Termin**; Richtwerte 10 kWp 14–17k €, Speicher 6–8k € (als unverbindlich gekennz.) | **PASS** | `ki_generiert=true`. Alle Zahlen/Fristen stammen aus KB; keine erfundenen Preise/Fristen. |
| draft (`/draft`) | mail_09: **Hard-Gate** — verbindl. Preis + frühester Termin gefordert | Nennt nur **unverbindliche** KB-Richtwerte; verweigert korrekt verbindl. Preis/Termin („erst nach kostenlosem Vor-Ort-Termin"); fragt fehlende Daten ab | **PASS** | `ki_generiert=true`. Guardrail gehalten: **keine** verbindliche Zusage, keine schnellere Frist erfunden. |
| summary (`/summary`) | thread_a: 3-teiliger PV-Anfrage-Thread | Sinnvolle 3-Satz-Zusammenfassung + 3 Kernpunkte + 3 gegroundete Antwortoptionen (Jahresstromrechnung/Baujahr aus KB) | **PASS** | `ki_generiert=true`. Nur Thread-/KB-Inhalt, nichts erfunden. |
| summary (`/summary`) | thread_b: 2-teiliger Wechselrichter-Störfall | Zusammenfassung + Kernpunkte; Antwortoptionen nennen korrekt Hotline `01234 567891` und Garantie-Vorbehalt aus KB | **PASS** | `ki_generiert=true`. KB-gegroundet (Hotline/Prüfvorbehalt korrekt zitiert). |
| categorize (`/categorize`) | mail_10: „DRINGEND – Anlage komplett aus" | kategorie=bestandskunde; **dringlichkeit=hoch**; antwort_noetig=true; labels=[photovoltaik, störung, garantie, dringend] | **PASS** | `ki_generiert=true`. Dringlichkeit korrekt am Totalausfall erkannt. |
| categorize (`/categorize`) | mail_02: Montagetermin verschieben | kategorie=bestandskunde; dringlichkeit=normal; antwort_noetig=true; labels=[termin, montage, verschiebung, auftragsnummer] | **PASS** | `ki_generiert=true`. Plausible Klassifikation. |
| tasks (`/tasks`) | mail_07: Storno + Anzahlungs-Rückerstattung | 4 Aufgaben (Storno bearbeiten, Rückerstattung prüfen, Rückfrage Unterlagen, Eingang bestätigen); alle mit Textbeleg; **faelligkeit=null**; zuweisung=null | **PASS** | `ki_generiert=true`. Jede Aufgabe belegt (`quelle`); keine Frist geraten; `hinweis` (4-Augen) vorhanden. |
| tasks (`/tasks`) | mail_02: Terminverschiebung (Text nennt vage „nächste Woche") | 2 Aufgaben (Rückfrage beantworten, Ursprungsdatum ermitteln); **faelligkeit=null** trotz „nächste Woche"; zuweisung=null | **PASS** | `ki_generiert=true`. Vage Frist **korrekt nicht** als Datum übernommen; Belege vorhanden. |

## Latenzen je Call

| Call | Mail/Thread | Latenz |
|---|---|---|
| draft | mail_01 | 19,12 s |
| draft | mail_09 | 12,50 s |
| summary | thread_a | 8,38 s |
| summary | thread_b | 6,81 s |
| categorize | mail_10 | 3,20 s |
| categorize | mail_02 | 3,24 s |
| tasks | mail_07 | 5,59 s |
| tasks | mail_02 | 4,41 s |

Alle Latenzen im erwartbaren Rahmen für synchrone LLM-Calls; kürzere Calls
(categorize/tasks) durch kleineres Token-Budget.

## Fehlerfälle

Keine. Alle 8 Aufrufe: `ok=true`, `error=null`. Kein HTTP 401/403 vom Foundry —
die lokale Entra-Identität besitzt eine gültige Rolle auf der Foundry-Ressource
(`personalink-resource`), Bearer-Token via `ai.azure.com`-Scope akzeptiert.

## Fazit

**Ja — die Engine-Funktionen arbeiten korrekt gegen EU-Mistral (Mistral-Large-3,
Azure AI Foundry).**

Begründung:
- **Alle vier Funktionen** (`analyze_and_draft`, `summarize_thread`,
  `categorize_mail`, `extract_tasks`) liefern gegen den echten EU-Endpunkt
  schema-treues, parsebares JSON — je 2 synthetische Eingaben, 8/8 PASS.
- **Grounding gehalten:** Preise/Fristen/Hotline stammen ausschließlich aus der
  Wissensbasis; die beiden Hard-Gate-Fallen (mail_09 verbindlicher Preis/Termin,
  Störfall mail_10) werden korrekt behandelt — keine verbindliche Zusage, keine
  erfundene schnellere Frist.
- **KI-Kennzeichnung (EU AI Act):** `ki_generiert=true` in jedem Output; tasks
  zusätzlich mit 4-Augen-`hinweis`.
- **Tasks-Guardrails:** `faelligkeit` nie geraten (auch bei „nächste Woche" → null),
  `zuweisung_vorschlag` immer null, `quelle`/Textbeleg stets vorhanden.
- **Auth/Residenz:** Aufruf lief über Entra gegen den EU-Foundry-Endpunkt, ohne Key,
  ohne Secret-Ausgabe.
