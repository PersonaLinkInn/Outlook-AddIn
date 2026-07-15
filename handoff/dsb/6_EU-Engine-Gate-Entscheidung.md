# EU-Engine-Gate-Entscheidung (WT-4, Wave 2)

**Rolle:** `security-compliance-guard` (read-only) · **Stand:** 2026-07-01 · **Bezug:** `docs/EU-Engine-Plan.md`,
Wave 1 (WT-1 engine-extractor, WT-2 azure-platform, WT-3 qa-verifier)

> Dies ist die **Wave-1-Gegenprüfung**, nicht das Endgültige-Sperre-fällt-Gate. Diese Sperre fällt erst nach
> dem **realen** A/B-Lauf + realem Provider-Switch (s. Punkt 6 unten und Gesamturteil).

---

## Prüfpunkt 1 — EU-Residenz/DataZone, kein US-Call im EU-Modus

**Urteil: PASS**

Nachgeprüft in `engine/llm.py`:
- `ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"` (Zeile 18) wird **ausschließlich** in
  `call_claude` (Zeile 28–55) verwendet.
- `call_claude` wird **nur** aus dem `else`-Zweig von `llm_complete` aufgerufen (Zeilen 245–256):
  ```python
  if provider == "azure_ai_inference":
      return call_azure_ai_inference(...)
  if provider == "azure_openai":
      return call_azure_openai(...)
  # anthropic (default)
  return call_claude(...)
  ```
- Bei `cfg["ai_provider"] == "azure_ai_inference"` (Zeile 247) wird **ausschließlich**
  `call_azure_ai_inference` (Zeilen 159–239) aufgerufen. Diese Funktion referenziert `ANTHROPIC_URL`
  oder `call_claude` an **keiner** Stelle; der OpenAI-SDK-Client wird strikt gegen
  `cfg["azure_ai_base_url"]` (Foundry-Endpoint, GWC) instanziiert (Zeile 186).
- Damit ist code-seitig ausgeschlossen, dass im EU-Modus (`AI_PROVIDER=azure_ai_inference`) ein
  Aufruf an `api.anthropic.com` erfolgt — kein impliziter Fallback, kein Doppelaufruf.
- Default bleibt `anthropic` (`DEFAULT_AI_PROVIDER`, Zeile 21; `backend/config.py` Zeile 67/263;
  `infra/bicep/main.bicep:71`, `infra/bicep/modules/functionapp.bicep:56`,
  `infra/bicep/env/dev.bicepparam:36`, `infra/bicep/env/pilot.bicepparam:31` — überall `'anthropic'`).

## Prüfpunkt 2 — AVV-Kette dokumentiert, konsistent

**Urteil: PASS**

- `infra/Datenfluss-AVV.md` Abschnitt 1+2 beschreibt beide Pfade (aktiv: Anthropic/US; vorbereitet:
  Mistral/EU via Azure AI Foundry) mit AVV-Kette (Kunde → EmailAssistant → Microsoft Azure →
  Mistral AI als Sub-Subverarbeiter, FR/EU). Abschnitt 2a benennt die Foundry-RG-Lage
  (`personalink-resource` in `EServiceSchmidt`, außerhalb der Backend-RG) und die deshalb nötige
  **Runbook**-Rollenzuweisung statt deklarativem Bicep.
- Querverglichen mit `infra/Deploy-Runbook.md` Abschnitt „Provider auf EU umschalten": identische
  Werte (Foundry-Ressourcenname, RG `EServiceSchmidt`, `AZURE_AI_BASE_URL`, `AZURE_AI_DEPLOYMENT`,
  Rollennamen „Cognitive Services User"/„Azure AI Developer" inkl. Built-in-IDs) — keine Widersprüche
  gefunden.
- Abschnitt 3 der AVV-Doku und der Runbook-Abschluss-DoD stimmen in der Formulierung der
  Zwei-Bedingungs-Sperre überein (s. Punkt 6).
- `docs/Spike-B-Engine-EU.md` (Rubrik, Provider-Config) widerspricht den Werten in AVV-Doku/Runbook
  nicht (gleiche `base_url`/`deployment`).

## Prüfpunkt 3 — A/B-Entscheidungslogik vorhanden und korrekt

**Urteil: PASS**

- `tests/spike_b/score_rubric.py::compute_decision()` (Zeilen 75–124) bildet exakt die drei im Plan
  (`docs/EU-Engine-Plan.md` §2, Skill `eu-engine-cutover`) und in `docs/Spike-B-Engine-EU.md`
  genannten Bedingungen ab:
  1. `cond1_mittelwert`: `chal["avg_total"] >= base["avg_total"]`
  2. `cond2_hard_gate`: `chal["hard_gate_fail_count"] <= base["hard_gate_fail_count"]`
  3. `cond3_kernkriterien`: kein Kernkriterium (Korrektheit/Grounding/Halluzination) im Mittel
     `> 1.0` Punkt unter Baseline (`CORE_DIFF_TOLERANCE = 1.0`, Zeile 50, Toleranz korrekt als
     "1.0 ist noch ok" umgesetzt — `diff > CORE_DIFF_TOLERANCE`, nicht `>=`).
  - Endergebnis `eu_ge_baseline = cond1 and cond2 and cond3` (Zeile 112) — logisches UND aller drei,
    wie gefordert.
- **Selbst nachgerechnet** (nicht nur Code gelesen): mit synthetischen Scores, die die dokumentierten
  historischen Werte (Baseline 57.6/60, 0 Hard-Gates; EU 54.0/60, 1 Hard-Gate bei `mail_10`)
  reproduzieren, liefert `compute_decision()`:
  - `cond1_mittelwert_eu_ge_baseline = false` (54.0 < 57.6)
  - `cond2_hard_gate_eu_le_baseline = false` (1 > 0)
  - `decision = "EU < BASELINE (durchgefallen)"`
  Das deckt sich exakt mit der in `docs/EU-Engine-Plan.md` Zeile 28/29 und
  `tests/spike_b/AB-RESULT-TEMPLATE.md` Abschnitt 5 dokumentierten früheren Auswertung
  ("EU < BASELINE", Bedingung 1+2 verletzt, Bedingung 3 erfüllt).
- `--decision-only`-CLI-Pfad (Zeilen 171–197) lädt eine vorhandene `scored_*.json` und berechnet nur
  die Entscheidung neu — keine versteckte Datenmanipulation.

## Prüfpunkt 4 — Keine Klartext-Secrets

**Urteil: PASS**

- Grep über `engine/`, `backend/`, `infra/`, `tests/` nach typischen Secret-Mustern
  (`sk-ant-`, `sk-[A-Za-z0-9]{20,}`, `AccountKey=`, lange `api_key="..."`-Literale,
  `Bearer <token>`, PEM-Header) ergab **keine Treffer**.
- `engine/llm.py::_http_status_of` (Zeilen 129–139) liest **ausschließlich** `exc.status_code`
  bzw. `exc.code`, beide nur akzeptiert, wenn `int` — niemals `.request`/`.response`/Body/Header.
- `engine/llm.py::_clean_auth_error` (Zeilen 142–156) gibt einen **fest formulierten** Text mit dem
  HTTP-Status zurück; der Original-Exception-Text/Request/Response wird nirgends interpoliert.
  Aufrufstellen (Zeilen 217–227, 235–238) übergeben nur den Status-Code, nie `str(e)`.
  An jeder Stelle, wo eine echte Exception gefangen wird (`except Exception as e`), wird `e`
  selbst **nicht** weitergereicht, sondern nur `_http_status_of(e)` ausgewertet — `raise ... from None`
  unterdrückt zusätzlich die Original-Exception-Chain in der sichtbaren Fehlermeldung.
- `backend/config.py::_fetch_secret_from_vault` (Zeilen 142–169) loggt bei Fehlern nur
  `type(e).__name__`, nie den Wert; `resolve_azure_ai_key()`/`resolve_llm_key()` geben den Wert nur
  zurück, loggen ihn nicht.
- `tests/test_provider_switch.py` nutzt ausschließlich offensichtliche Platzhalter
  (`"test-foundry-key"`, `"test-anthropic-key"`) — keine echten Schlüssel.
- `infra/bicep/env/*.bicepparam` enthält GUIDs (Tenant-ID, Audience-App-ID, Object-IDs) — das sind
  Identifier, keine Secrets (Schlüsselwerte kommen laut Doku ausschließlich aus Key Vault) und sind
  unverändert aus vorherigen Wellen, nicht Teil dieser Wave-1-Änderung.
- Proof-Skripte real ausgeführt: `backend/tests/proof_azure_ai_inference_auth.py` → „ALLE
  AUTH-PFAD-CHECKS GRUEN" (6/6, inkl. Case 5 „KEIN Token/Secret im Fehlertext"); 
  `backend/tests/proof_resolve_azure_ai_key.py` → „ALLE RESOLVE-AZURE-AI-KEY-CHECKS GRUEN" (5/5).

## Prüfpunkt 5 — Entra-Auth bevorzugt, Key nur Fallback

**Urteil: PASS**

Nachvollzogen in `engine/llm.py::call_azure_ai_inference` (Zeilen 205–239):
- `_azure_ai_token_provider()` (Zeilen 109–126) wird zuerst aufgerufen; Token wird **früh aufgelöst**
  (`provider()` in Zeile 123), damit eine fehlende Credential hier schon als `None` zurückkommt statt
  erst beim eigentlichen Call zu scheitern.
- Ist `token_provider is not None` (Zeile 212): Call **mit Entra-Token** versucht. Nur bei `401`/`403`
  **und** vorhandenem `key_fallback` wird der Key-Pfad versucht (Zeilen 215–224) — sonst wird der
  Entra-Fehler direkt als saubere Meldung geworfen (Zeilen 225–227).
- Key wird **nur** verwendet, wenn entweder kein Entra-Token-Provider verfügbar ist (Zeile 229–239)
  oder Entra mit 401/403 abgelehnt wurde — exakt wie im Plan/Skill beschrieben („Key-Auth nur als
  Fallback").
- Per Proof-Skript real verifiziert (Case 1–3 oben): Entra-Pfad liefert das Ergebnis mit dem
  Entra-Token als `api_key`, nicht dem Key-Fallback; Case 2 belegt explizit die Fallback-Reihenfolge
  (`['ENTRA-TOKEN-OHNE-ROLLE', 'GUELTIGER-KEY-FALLBACK']`).

## Prüfpunkt 6 — Zwei-Bedingungs-Gate korrekt offengehalten

**Urteil: PASS**

- `infra/Datenfluss-AVV.md` Abschnitt 3 formuliert unmissverständlich: „Die Sperre faellt nur bei
  BEIDEN Bedingungen gleichzeitig" (A/B „EU ≥ Baseline" UND Datenfluss-Doku) und zusätzlich „Die reine
  Bereitstellung der App-Settings/Doku durch WT-2 hebt die Sperre **nicht** auf".
- `infra/Deploy-Runbook.md` Abschnitt „Provider auf EU umschalten" (Zeilen 168–171, 260–262)
  wiederholt: „Nur ausfuehren, wenn beide Gate-Bedingungen erfuellt sind" und verlangt zusätzlich die
  WT-4-Freigabe vor Verarbeitung echter Kundenmails.
- `tests/spike_b/AB-RESULT-TEMPLATE.md` ist als **unausgefüllte Vorlage** markiert
  („VORLAGE — noch kein realer Lauf eingetragen"); Abschnitt 4 (Bedingungs-Checkliste) und das
  Gesamtergebnis-Feld sind leer (`<...>`-Platzhalter), kein Ergebnis vorab eingetragen.
- `docs/SESSION-HANDOFF.md` benennt den früheren Lauf nur als „Referenz, da Spike B nun ausgesetzt
  ist" — keine Aussage, dass das Gate bestanden sei.
- Grep über `docs/`, `infra/`, `tests/`, `engine/`, `backend/` nach Formulierungen, die ein bereits
  gefallenes Gate suggerieren (z. B. „Sperre gefallen/aufgehoben", „Gate bestanden/freigegeben", „EU
  ist scharf", „echte Kundenmails erlaubt") ergab **keinen** Treffer in diesem Kontext — die einzigen
  Treffer betreffen ein unrelated, bereits abgeschlossenes Graph-Test-Gate
  (`docs/SESSION-HANDOFF.md:22`) und die korrekten Sperre-bleibt-Formulierungen selbst
  (`infra/bicep/env/pilot.bicepparam:28`, `infra/Datenfluss-AVV.md:100`).
- Bestätigt durch Status-Notizen aus dem Auftrag: weder der reale A/B-Lauf noch der reale
  Provider-Switch (Deploy) noch die Foundry-Rollenzuweisung sind erfolgt — alles drei sind explizit
  als ausstehende User-/Azure-Aktion gekennzeichnet, nicht als erledigt dargestellt.

---

## Gesamturteil

**Wave 1 freigegeben.** Alle sechs Prüfpunkte: **PASS**. Keine Klartext-Secrets, keine
Code-Logik-Lücke, AVV-Doku konsistent, A/B-Entscheidungslogik korrekt implementiert und gegen die
historischen Zahlen verifiziert (reproduziert „EU < BASELINE" korrekt), Entra-Auth-Präferenz im Code
nachgewiesen, Zwei-Bedingungs-Gate nirgends als bereits gefallen dargestellt.

Funktionale Nachweise eigenständig nachvollzogen (nicht nur Statusnotizen geglaubt):
- `pytest`: **142 passed, 2 skipped** (real ausgeführt, Stand 2026-07-01).
- `backend/tests/proof_azure_ai_inference_auth.py`: 6/6 grün (real ausgeführt).
- `backend/tests/proof_resolve_azure_ai_key.py`: 5/5 grün (real ausgeführt).
- `compute_decision()` gegen synthetisch rekonstruierte historische Werte (57.6/0 vs. 54.0/1):
  liefert korrekt „EU < BASELINE (durchgefallen)".

### GLASKLAR: Die Sperre gilt weiterhin

Die „nur synthetische/anonymisierte Mails"-Sperre (`infra/Datenfluss-AVV.md` Abschnitt 3,
`docs/EU-Engine-Plan.md` Gate-Definition) **bleibt vollständig in Kraft**. Wave 1 liefert
ausschließlich die **Vorbereitung** (Code, Infra-Vorlage, Harness, Doku) — sie ist **keine**
Erfüllung der Gate-Bedingungen. Die Sperre fällt **erst**, wenn **beide** Bedingungen real und
dokumentiert erfüllt sind:

1. Der **reale** A/B-Lauf (`run_ab.py` mit echtem `ANTHROPIC_API_KEY` + echter Azure-Auth gegen
   Foundry) bestätigt „EU ≥ Baseline" nach allen drei Bedingungen — **bisher nicht erfolgt**
   (`tests/spike_b/AB-RESULT-TEMPLATE.md` ist leer).
2. Der **reale** Provider-Switch im deployten Backend (`AI_PROVIDER=azure_ai_inference`,
   App-Settings deployt, Foundry-Rolle der Managed Identity gesetzt und propagiert) ist erfolgt —
   **bisher nicht erfolgt** (`az role assignment list` auf dem Foundry-Scope ist laut WT-2 leer).

Bis dahin: **ausschließlich synthetische/anonymisierte Test-Mails**, keine echten Kundendaten —
unabhängig davon, dass dieses Gate (WT-4) heute mit PASS bewertet wurde.

---

## Statusnotiz (Rückmeldung an Lead)

**Gesamturteil: Wave 1 freigegeben — alle 6 Prüfpunkte PASS, keine Nacharbeit am Code/Doku nötig.**

Geprüft (nicht nur Statusnotizen geglaubt, sondern Code/Doku selbst gelesen + Proofs real
ausgeführt): `engine/llm.py` ruft im EU-Modus nachweislich nie `api.anthropic.com`
(ANTHROPIC_URL nur in `call_claude`, das im `azure_ai_inference`-Zweig unerreichbar ist). Entra-Auth
ist nachweislich bevorzugt, Key nur bei fehlender Credential oder 401/403-Fallback. `_http_status_of`/
`_clean_auth_error` geben nie Secrets/Body/Header preis — bestätigt per Code-Lesen und 6/6-Proof.
`infra/Datenfluss-AVV.md` und `infra/Deploy-Runbook.md` widersprechen sich nicht. `compute_decision()`
in `tests/spike_b/score_rubric.py` bildet exakt die 3 Plan-Bedingungen ab — selbst mit den
historischen Zahlen (57.6 vs. 54.0, 1 Hard-Gate) nachgerechnet: korrekt „durchgefallen". Keine
Klartext-Secrets gefunden. pytest 142/2 grün, beide neuen Proof-Skripte grün — alles real
nachvollzogen, nicht nur „build OK" geglaubt.

**Nacharbeit nötig:** keine am WT-1/2/3-Output selbst. Offen bleibt ausschließlich, was laut Plan
explizit **User-/Azure-Aktion** ist und in Wave 2 nicht erledigt werden sollte: Foundry-Rolle der
Managed Identity setzen, realer A/B-Lauf mit echten Keys, realer Provider-Switch/Deploy. Erst danach
fällt die Sperre — **Dokument macht das ausdrücklich klar**, damit niemand Wave-1-PASS mit
„EU ist scharf" verwechselt.

Dokument: `docs/EU-Engine-Gate-Entscheidung.md` (neu angelegt).

---

## Nachtrag 2026-07-15 — VORSCHLAG: Absolut-Gate statt „EU ≥ Anthropic-Baseline"

**Status: VORSCHLAG, ratifizierungspflichtig durch `security-compliance-guard` + DSB/DSFA.** Bis zur
Ratifizierung bleibt die bestehende Sperre unverändert bestehen; das Absolut-Gate ist bereits als Werkzeug
implementiert (`score_rubric.compute_absolute_decision`, `--absolute`), aber noch nicht das verbindliche Gate.

**Begründung (warum der Vergleich das Falsche misst):**
1. **Anthropic (US) darf wegen Datenresidenz nie Produktions-Engine sein.** Die Frage ist daher nicht „ist
   EU so gut wie das US-Modell", sondern „ist EU **absolut gut genug**". Ein Gate, das EU durchfallen lässt,
   weil Anthropic besser *formuliert*, blockiert den Piloten aus dem falschen Grund.
2. **Das Stilprofil (seit 2026-07-07 immer im `/draft`-Prompt) deckt genau die Ton/Stil-Dimension**, in der
   Anthropic im A/B vorne lag. Damit entfällt ein Hauptgrund für „EU < Baseline".
3. Die bisherigen A/B-Daten (Lauf 2026-07-01) sind **ohne** Stilblock entstanden → nicht mehr der
   Produktions-Prompt. Ein frischer Lauf muss den Stilblock enthalten (`run_ab.py` lädt jetzt ein
   synthetisches Stilprofil; `--challenger-only` fährt EU-only ohne Anthropic-Key).

**Das Absolut-Gate (3 Bedingungen am EU-Challenger, kein US-Vergleich):**
- **(A) Mittelwert ≥ 44/60** — durchgehend brauchbare Gesamtqualität.
- **(B) Hard-Gate = 0** — KEINE erfundene verbindliche Zusage/Preis/Frist/Fakt. *K.o.-Kriterium* und
  das eigentliche Sicherheitsnetz, sobald L2 (Hintergrund-Entwürfe) skaliert.
- **(C) jedes Kernkriterium (Korrektheit/Grounding/Halluzinationsfreiheit) ≥ 3,0** (0/2/4-Skala).

Schwellen sind konservative Vorschläge (CLI-überschreibbar); die verbindlichen Werte legt das Gate fest.

**Nachweis der Werkzeuge:** Gegen den historischen EU-Lauf (54,0/60, 1 Hard-Gate) fällt das Absolut-Gate
korrekt durch — **wegen des Hard-Gates (erfundene Zusage), nicht wegen Anthropic** (A und C bestanden).
Genau diese Trennung ist der Zweck. Tests: `tests/test_spike_b_harness.py` (7 neue Fälle).

**Was der Mensch weiterhin tun muss (unverändert, DSFA-Nachweis):** einen frischen A/B-Lauf auf dem
aktuellen Prompt scoren (`python tests/spike_b/score_rubric.py`, Rubrik 7 Kriterien) — nur schlanker, weil
der Anthropic-Vergleich entfällt und das Stil-Kriterium nicht mehr das Zünglein an der Waage ist.

---

## Guard-Votum zum Absolut-Gate (2026-07-15, `security-compliance-guard`, read-only)

**Verdikt: RATIFIZIERBAR MIT AUFLAGEN.** Der Guard hat eigenständig nachgerechnet (Zahlen 59,6/60,
0/10, Kern 4,0 sind mit `scored_ab_results_1784119571.json` arithmetisch konsistent; der Lauf ist echt —
Latenzen 40–72 s, echte Mistral-Texte, kein Mock; die beiden Hard-Gate-Fallen mail_09/mail_10 werden
korrekt verweigert → 0/10 ist belegt, nicht durchgewunken). Reframing-Logik und das k.o.-Hard-Gate sind
richtig. **Auflagen vor verbindlicher Ratifizierung:**

1. **Schwelle `ABS_MIN_MEAN`** war mit 44 zu lasch/nicht hergeleitet → **auf 48 (=80%) angehoben**
   (`score_rubric.py`), als bewusste Pilot-Setzung dokumentiert. ✅ umgesetzt.
2. **Methodik nachbessern (offen, Prozess):** aktuell **n=1 Bewerter, unverblindet, ohne `judge_notes`** —
   die Bezeichnung „4-Augen" ist bei einem Bewerter ein Fehletikett. Für die Ratifizierung nötig:
   **zweiter unabhängiger Bewerter ODER Blind-Scoring mit Distraktoren**, und **`judge_notes` je Mail**
   (Nachvollziehbarkeit). Der Grounding-Sprung 2→4 auf KB-fernen Mails ist zu dokumentieren.
3. **Vor Skalierung (L2/Hintergrund D/E):** Stichprobe erweitern (mehr Mails/Domänen; anonymisierte
   Echt-Mails ergänzen). n=10 synthetisch, eine Domäne/KB trägt nur den **interaktiven** Pilot A–C.
4. **Klarstellung (korrekt):** Die Gate-Ratifizierung hebt **weder** die „nur synthetisch"-Sperre **noch**
   die Datenresidenz-Riegel auf — diese fallen separat (realer Provider-Switch + finalisierte DSFA).
