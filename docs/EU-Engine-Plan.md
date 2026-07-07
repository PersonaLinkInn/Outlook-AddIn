# 🇪🇺 EU-residente Engine scharf schalten (Mistral-Large-3, Azure DataZone GWC) — Plan

**Rolle:** Project-Coordinator · **Stand:** 2026-07-01 · **Status:** geplant, Dispatch in Wellen
**Gate (DoD):** Das deployte Backend ruft **Mistral (EU DataZone, Germany West Central)** statt
US-Anthropic; Antwortqualität per A/B **„EU ≥ Baseline"** nach Rubrik bestätigt; Datenfluss als
EU-resident dokumentiert; Guard-Freigabe. **Erst dann** fällt die „nur synthetische/anonymisierte
Mails"-Sperre. **Funktionaler Nachweis statt „build OK". Agenten verifizieren selbst** (Shell frei).

> **Warum das der eigentliche Pilot-Blocker ist:** Backend ist EU-gehostet (Functions GWC, Key Vault),
> aber der LLM-Call geht weiter an `api.anthropic.com` (US) → Mail-Inhalte sind NICHT EU-resident →
> bislang nur synthetische Daten erlaubt. Dieser Plan schließt genau diese Lücke.

## 1. Ausgangslage (verifiziert aus Repo + Handoff)
- **Mistral-Large-3 ist bereits deployt** (Azure AI Foundry, DataZone, Germany West Central, Succeeded
  2026-06-25, 20K TPM Quota). OpenAI-SDK-kompatibel.
  - `base_url`: `https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/`
  - `deployment`: `Mistral-Large-3`
  - Auth bevorzugt **Entra** (`DefaultAzureCredential` + `get_bearer_token_provider`, **kein** Long-Lived-Key).
- `engine/llm.py` hat den **`azure_ai_inference`-Zweig** (Phase 1, mit Mock unit-getestet — gegen den
  echten Foundry-Endpoint noch nicht verifiziert).
- **Gehärteter System-Prompt** (`engine/draft.py`, 2026-06-30, drei Regeln: keine erfundenen
  Zeitzusagen; KB-Richtpreise bei Preisfrage; Dringlichkeit hervorheben) — in Baseline bestätigt,
  für EU mangels Auth ungetestet.
- A/B-Harness lauffähig: `tests/spike_b/run_ab.py` + `score_rubric.py`; Rubrik in diesem Ordner
  (`docs/Spike-B-Engine-EU.md`, max 60 Pkt, Hard-Gate, „EU ≥ Baseline"-Definition).
- Backend-Config-Auflösung (`backend/config.py`): `resolve_llm_key()` Precedence Key Vault → Env;
  Provider-Wahl über Config. Function App `emailassist-dev-func-etadaf`, Key Vault `emailassistdevkvetadafrr`.
- **Früherer A/B-Lauf (vor Härtung):** EU 54.0 vs. Baseline 57.6, 1 EU-Hard-Gate (mail_10) → knapp
  durchgefallen. Re-Run **mit gehärtetem Prompt** ist aussichtsreich, aber Ergebnis offen.

## 2. Ziel & Verträge
- **Provider umschaltbar über App-Settings, KEIN Hardcode:** `AI_PROVIDER=azure_ai_inference`,
  `AZURE_AI_BASE_URL`, `AZURE_AI_DEPLOYMENT=Mistral-Large-3`. Anthropic-Fallback bleibt erhalten
  (Re-Switch ohne Code-Änderung).
- **Auth bevorzugt Entra:** `DefaultAzureCredential` + `get_bearer_token_provider` → Bearer-Token statt
  Key. Die **Managed Identity der Function App braucht eine Rolle auf der Foundry-Ressource**
  (Azure AI Developer / Cognitive Services User) — **wahrscheinlichster Stolperstein** (analog
  `BACKEND_APP_ID` damals). Alternativ Mistral-Key NUR im Key Vault (nie im Repo).
- **Gate fällt nur bei ZWEI Bedingungen gleichzeitig:** A/B bestätigt EU ≥ Baseline **UND** Datenfluss
  EU-resident dokumentiert. Erst dann echte Kundenmails zulässig.

## 3. Skill-Gap
Vorhanden: `azure-hosting-eu`, `backend-api-design`, `dsgvo-compliance`, `session-coordination`.
**Neu (2026-07-01):** `eu-engine-cutover` — Mistral-DataZone-Wiring (base_url/deployment), Entra-Token-
Provider gegen Foundry + Managed-Identity-Rolle, provider-switch-über-App-Settings (Anthropic-Fallback
erhalten), A/B-Re-Run gegen die Rubrik, EU-Residenz-Doku. Wird vor Wave 1 angelegt.

## 4. Workstreams (revier-disjunkt)
### WT-1 · Engine + Backend-Provider — **engine-extractor** (`engine/` + `backend/`)
- `engine/llm.py` `azure_ai_inference`-Zweig **produktionsreif** gegen den echten Foundry-Endpoint:
  Entra-Token-Provider (`get_bearer_token_provider`) + Key-Fallback, 429-Backoff, Timeout, Fehlerbild
  sauber. OpenAI-SDK-Aufruf `OpenAI(base_url=…, api_key=<token-provider>)` → `chat.completions.create(model="Mistral-Large-3", …)`.
- Provider-Umschaltung über `backend/config.py` aus App-Settings (`AI_PROVIDER`/`AZURE_AI_*`); **Anthropic-
  Fallback erhalten**; Secret/Token nie loggen.
- **DoD (selbst verifiziert):** Provider-Branch-Pfad ohne Key importierbar/gemockt grün; pytest grün;
  ein realer Foundry-Call belegt (oder klar als User-Auth-abhängig markiert, falls `az login`/Rolle fehlt).

### WT-2 · Infra + EU-Residenz-Doku — **azure-platform** (`infra/`)
- App-Settings für den EU-Provider (`AI_PROVIDER`, `AZURE_AI_BASE_URL`, `AZURE_AI_DEPLOYMENT`) in
  `functionapp.bicep` + Runbook-Schritt „Provider umschalten".
- **Managed-Identity-Rolle auf der Foundry-Ressource** (Azure AI Developer / Cognitive Services User) —
  Bicep-Rollenzuweisung ODER Runbook-`az role assignment create` (Foundry-Ressource liegt evtl. außerhalb
  der RG → Runbook-Schritt). Alternativ Key-Vault-Secret-Pfad dokumentieren.
- `infra/Datenfluss-AVV.md` auf **EU-resident** aktualisieren (LLM-Subverarbeiter = Mistral via Azure
  Foundry DataZone GWC, kein US-Transfer); AVV-Kette benennen.
- **DoD:** `bicep build` exit 0; Runbook-Schritt vollständig + reproduzierbar; Doku konsistent.

### WT-3 · A/B-Re-Run + Entscheidung — **qa-verifier** (`tests/`)
- A/B-Harness gegen den **gehärteten Prompt** fahrbereit machen/erweitern; Rubrik-Scoring; die
  **EU ≥ Baseline-Entscheidung dokumentieren** (Mittelwert ≥ UND Hard-Gate ≤ UND Kernkriterien nicht
  > 1 Pkt darunter). Provider-Branch-Tests (gemockt) für den Switch.
- **Henne-Ei:** der reale A/B-Lauf braucht Keys/Auth (s. §5) → Harness + Scoring + Doku-Template
  vorbereiten; realen Lauf der User fahren, Ergebnis hier eintragen.
- **DoD:** Harness läuft headless gegen Mock; Scoring-Skript + Entscheidungs-Template bereit; Branch-Tests grün.

### WT-4 · Compliance-Gate — **security-compliance-guard** (read-only)
- EU-Residenz/DataZone bestätigt (kein US-Call im EU-Modus), AVV-Kette dokumentiert, A/B-Entscheidung
  vorhanden, keine Klartext-Secrets, Entra-Auth bevorzugt. **Gate vor „EU scharf".**

## 5. Reihenfolge & User-/Azure-Aktionen
1. **Skill `eu-engine-cutover` anlegen** (Lead).
2. **Wave 1 (parallel):** WT-1 (engine/backend) + WT-2 (infra/doku) + WT-3 (A/B-Harness/Scoring) — bauen
   gegen Mock/Platzhalter.
3. **User-/Azure-Aktion (Agenten bereiten vor, fahren NICHT selbst):**
   - Foundry-Rolle der Function-App-MI setzen (oder Mistral-Key in Key Vault).
   - **Realer A/B-Lauf:** braucht `ANTHROPIC_API_KEY` (Baseline) UND Azure-Auth für Mistral
     (`az login` + Foundry-Rolle bzw. `AZURE_AI_KEY`). `run_ab.py` → `score_rubric.py`.
   - **Realer Provider-Switch im Backend:** App-Settings setzen (`AI_PROVIDER=azure_ai_inference` …) = Deploy.
4. **Wave 2:** WT-4 Gate → bei „EU ≥ Baseline" + EU-resident dokumentiert: **Sperre fällt**.

## 6. Funktionaler Nachweis (End-to-End)
- A/B-Scores dokumentiert mit **EU ≥ Baseline** (alle drei Bedingungen erfüllt).
- `/draft` gegen das deployte Backend liefert einen gegroundeten **Mistral**-Entwurf, **EU-resident, kein US-Call**.
- Provider im EU-Modus belegbar (z. B. Diagnose/Log ohne Secret); Anthropic-Fallback weiter umschaltbar.

## 7. Fallback, falls EU < Baseline
Mistral nicht ≥ Baseline trotz Härtung → separater Pfad **Anthropic-EU / AWS Bedrock (EU-Region)**
(eigener Workstream). Der provider-switch-über-App-Settings-Vertrag hält das offen.

## 8. Stehende Blocker außerhalb dieses Plans (sichtbar halten)
Zentrale M365-Bereitstellung (M365-Admin); BetrVG §87 vor KI-Personen-Zuweisung; DSFA/Pen-Test/AVV-Stellen;
Audit-Log-Persistenz (hash-only); reale Outlook-Abnahme der UI/Theme. Unberührt von diesem Plan.
