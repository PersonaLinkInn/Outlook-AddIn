---
name: eu-engine-cutover
description: EU-residente LLM-Engine scharf schalten — Mistral-Large-3 (Azure AI Foundry DataZone GWC) statt US-Anthropic. Provider-Switch über App-Settings (Anthropic-Fallback erhalten), Entra-Token-Provider + Managed-Identity-Rolle auf der Foundry-Ressource, A/B-Re-Run gegen die Rubrik, EU-Residenz-Doku. Laden bei Engine-EU-Umstellung/Datenresidenz-Arbeit.
---

# EU-Engine-Cutover (Mistral DataZone) — Muster & Stolpersteine

## Warum (Compliance-Kern)
Backend ist EU-gehostet, aber der Default-LLM-Call geht an `api.anthropic.com` (US) → Mail-Inhalte sind
NICHT EU-resident → nur synthetische Daten erlaubt. Cutover schließt die Lücke. **Sperre fällt nur, wenn
ZWEI Bedingungen gleichzeitig erfüllt sind:** A/B bestätigt „EU ≥ Baseline" UND Datenfluss EU-resident dokumentiert.

## Deployt & maßgeblich (nicht neu erfinden)
- Mistral-Large-3, Azure AI Foundry, **DataZone, Germany West Central** (Succeeded 2026-06-25, 20K TPM).
- `base_url`: `https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/`
- `deployment` / Model-Param: `Mistral-Large-3`
- **OpenAI-SDK-kompatibel:** `OpenAI(base_url=…, api_key=<bearer-token-provider>)` →
  `chat.completions.create(model="Mistral-Large-3", …)`. Foundry-Snippet ist die Referenz.

## Provider-Switch — über App-Settings, NIE hardcoden
- `AI_PROVIDER ∈ {anthropic, azure_ai_inference}`; `AZURE_AI_BASE_URL`, `AZURE_AI_DEPLOYMENT`.
- `engine/llm.py` hat den `azure_ai_inference`-Zweig bereits (Phase 1, gemockt). Produktionsreif machen:
  429-Backoff, Timeout, sauberes Fehlerbild, Token/Secret **nie loggen**.
- **Anthropic-Fallback erhalten** — Re-Switch ohne Code-Änderung (auch der EU<Baseline-Fallback braucht das).
- `backend/config.py` liest die Provider-Wahl aus Env/App-Settings (Precedence wie `resolve_llm_key()`).

## Auth — Entra bevorzugt, KEIN Long-Lived-Key
- `DefaultAzureCredential` + `get_bearer_token_provider(cred, "https://cognitiveservices.azure.com/.default")`
  → als `api_key`-Callable an den OpenAI-Client. Key-Auth (`AZURE_AI_KEY` aus Key Vault) nur als Fallback.
- **STOLPERSTEIN #1 (wahrscheinlichster Fehler, analog `BACKEND_APP_ID` damals):** Die **Managed Identity
  der Function App braucht eine Rolle auf der Foundry-Ressource** (`Azure AI Developer` bzw.
  `Cognitive Services User`), sonst kein Token → 401/403 vom Foundry-Endpoint. Die Foundry-Ressource liegt
  evtl. **außerhalb der Backend-RG** → Rollenzuweisung als Runbook-`az role assignment create`-Schritt, nicht
  rein deklarativ annehmen.
- Lokaler A/B-Lauf nutzt `az login` (dieselbe Entra-Identität) ODER `AZURE_AI_KEY`.

## A/B-Re-Run & Gate (Rubrik = docs/Spike-B-Engine-EU.md)
- Harness `tests/spike_b/run_ab.py` → `score_rubric.py`. Gegen den **gehärteten Prompt** (`engine/draft.py`).
- **„EU ≥ Baseline" = alle drei:** Mittelwert(EU) ≥ Mittelwert(Baseline) UND Hard-Gate(EU) ≤ Baseline UND
  kein Kernkriterium (Korrektheit/Grounding/Halluzination) im Mittel > 1 Pkt darunter.
- **Realer Lauf braucht beide Seiten:** `ANTHROPIC_API_KEY` (Baseline) + Azure-Auth für Mistral → reine
  User-/Azure-Aktion; Agenten bereiten Harness + Scoring + Entscheidungs-Template vor.
- Früherer Lauf (vor Härtung): EU 54.0 vs. 57.6, 1 Hard-Gate → knapp durch. Re-Run aussichtsreich, Ergebnis offen.
- **Fallback bei EU < Baseline:** Anthropic-EU / AWS Bedrock (EU-Region) als separater Pfad — der
  App-Settings-Switch hält das offen.

## EU-Residenz-Doku
- `infra/Datenfluss-AVV.md` auf EU-resident aktualisieren: LLM-Subverarbeiter = Mistral via Azure Foundry
  DataZone GWC, **kein US-Transfer** im EU-Modus; AVV-Kette benennen (Azure + Mistral).

## Revier & „fertig"
- `engine/`+`backend/` = engine-extractor; `infra/`+Doku = azure-platform; `tests/` = qa-verifier; Gate = guard (read-only).
- „fertig" = funktionaler Nachweis: A/B-Scores dokumentiert (EU ≥ Baseline) UND `/draft` liefert
  Mistral-Entwurf EU-resident (kein US-Call). NICHT „build OK".
