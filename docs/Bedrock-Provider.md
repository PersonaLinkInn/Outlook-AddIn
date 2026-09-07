# Amazon Bedrock als LLM-Provider (AWS, API-Key) — **INAKTIV**

> ⛔ **Nicht aktiv, Stand 2026-09-05.** Produktion läuft auf `azure_ai_inference`
> (Mistral-Large-3, Foundry GWC). Der Bedrock-Pivot wurde gestoppt, weil der Kunde
> kein eigenes AWS-Konto hat (`docs/Bedrock-Pivot-Plan.md`, eingemottet).
> Der Provider **bleibt im Code, funktionsfähig und getestet** — diese Anleitung
> beschreibt, wie er sich reaktivieren ließe. Ein realer Bedrock-Call wurde nie
> ausgeführt; alle Nachweise unten sind Test-/Strukturnachweise.

Ergänzt die bestehende Provider-Abstraktion (`engine/llm.py`,
`backend/config.py`) um **Amazon Bedrock**. Auth erfolgt per **Bedrock-API-Key
(Bearer-Token)** — KEINE AWS-IAM-Credentials/SigV4, kein AWS-SDK/boto3.

> ⚠️ **INTERIM-Auth.** Dieser Key-Pfad ist für Dev/Verifikation. Die **Ziel-
> Architektur** (Projekt-CLAUDE.md, Betriebsmodell A) ist **schlüssellos**: eine
> Lambda im AWS-Konto DES KUNDEN ruft Bedrock über eine **IAM-Rolle** — kein
> ausgelieferter Schlüssel. Ablauf & Umbau: **`docs/Bedrock-Pivot-Plan.md`**.
>
> 🔒 **EU-Modelle — Regel ohne Ausnahme.** Nur `eu.`-Inferenzprofile:
> Antwortentwürfe `eu.anthropic.claude-sonnet-5`, Vorstufen (Triage/Summary/Tasks)
> `eu.anthropic.claude-haiku-4-5-20251001-v1:0`. `global.`/`us.`/`apac.` routen
> weltweit und sind **verboten** — erzwungen durch einen Runtime-Guard in
> `call_bedrock` (fail-closed) **und** den Scan-Test `tests/test_eu_model_prefix.py`.

## Was hinzugefügt wurde
- `engine/llm.py`: `call_bedrock()` — ruft die Bedrock **Converse-REST-API** per
  `urllib` (dependency-light, wie der Anthropic-Pfad). `llm_complete` dispatcht bei
  `ai_provider == "bedrock"` dorthin.
  Endpoint: `POST https://bedrock-runtime.<REGION>.amazonaws.com/model/<MODEL_ID>/converse`
  Header: `Authorization: Bearer <BEDROCK_API_KEY>`.
- `backend/config.py`: Settings `bedrock_region` / `bedrock_model_id` /
  `bedrock_api_key_secret_name`, `resolve_bedrock_key()` (Key Vault vor Env),
  Aufnahme in `engine_cfg()`, sowie ein **EU-Datenresidenz-Guard**.
- Selbstheilende Key-Auflösung pro Request (`app.py`, wie beim Anthropic-Key).
- Beispiel-Configs (`engine/config_example.json`,
  `backend/local.settings.json.example`) und Tests (`tests/test_engine_llm.py`,
  `tests/test_provider_switch.py`).

## Aktivieren — lokal (Dev)
`local.settings.json` bzw. Umgebung setzen:
```
AI_PROVIDER=bedrock
BEDROCK_REGION=eu-central-1
BEDROCK_MODEL_ID=eu.anthropic.claude-sonnet-5   # exakte ID s. u.
AWS_BEARER_TOKEN_BEDROCK=<dein-bedrock-api-key>   # Secret, NICHT einchecken

# Optional (Stand 2026-09-05):
BEDROCK_MODEL_ID_FAST=eu.anthropic.claude-haiku-4-5-20251001-v1:0
BEDROCK_PROMPT_CACHE=false
```

### Zwei-Modell-Split (`BEDROCK_MODEL_ID_FAST`)
Antwortentwürfe laufen auf `BEDROCK_MODEL_ID`, die Vorstufen
(`/categorize`, `/summary`, `/tasks`) auf `BEDROCK_MODEL_ID_FAST`. **Leer =
alles auf dem Hauptmodell** (rückwärtskompatibel). Der `eu.`-Guard prüft das
tatsächlich gewählte Modell — auch ein Nicht-EU-Vorstufenmodell wird
fail-closed abgelehnt. Die Stilanalyse (`/style-profile`) bleibt bewusst auf dem
Hauptmodell.

### Prompt-Caching (`BEDROCK_PROMPT_CACHE`) — **default AUS**
Setzt einen Converse-`cachePoint` hinter den statischen System-Block (Rolle +
Guardrails + Wissensbasis). **Der Mailinhalt steht im User-Turn und wird nie
gecacht** (CLAUDE.md Regel 7/1). Nicht gecacht wird außerdem, wenn RAG die
Wissensbasis mailabhängig gefiltert hat oder der Präfix unter Bedrocks
Cache-Minimum liegt.

⚠️ **Erst nach einem erfolgreichen echten Bedrock-Call einschalten.** Der
cachePoint ist bisher nur gegen gemockten Transport geprüft; lehnt ein Modell den
Block ab, bräche sonst jeder Entwurf. Zum Nachmessen der Wirkung loggt
`call_bedrock` bei aktivem Cache `cacheReadInputTokens`/`cacheWriteInputTokens`
(reine Metadaten). Die erwartete Ersparnis (~2,8 → 0,85 ct/Mail) ist **nicht
gemessen** — bei der kleinen Live-Wissensbasis liegt der Präfix nur knapp über
dem Cache-Minimum.
`AWS_BEARER_TOKEN_BEDROCK` ist der von AWS erwartete Standard-Env-Name für den
Bedrock-API-Key.

## Aktivieren — Azure (Deploy)
Provider-Umschaltung braucht **kein** Redeploy — es sind App-Settings
(`backend/config.py` liest alles aus der Umgebung):
```
az functionapp config appsettings set -g <rg> -n <func-app> --settings ^
  AI_PROVIDER=bedrock ^
  BEDROCK_REGION=eu-central-1 ^
  BEDROCK_MODEL_ID=eu.anthropic.claude-sonnet-5 ^
  BEDROCK_API_KEY_SECRET_NAME=<key-vault-secret-name>
```
Den Bedrock-API-Key **in den Key Vault** legen (Secret-Name =
`BEDROCK_API_KEY_SECRET_NAME`); die Managed Identity liest ihn zur Laufzeit
(`resolve_bedrock_key`, Key Vault VOR Env). So liegt der Schlüssel nie im Klartext
in den App-Settings (DSGVO/TOMs). Alternativ (Dev/Interim) `AWS_BEARER_TOKEN_BEDROCK`
direkt als App-Setting.

### IaC (Bicep) — jetzt verdrahtet
`bedrock` ist im IaC vorbereitet (Stand 2026-08-28):
- `main.bicep` + `modules/functionapp.bicep`: neue Parameter `bedrockRegion`,
  `bedrockModelId`, `bedrockApiKeySecretName`; `bedrock` ist in der
  `@allowed`-Liste von `aiProvider`; die App-Settings `BEDROCK_REGION`,
  `BEDROCK_MODEL_ID`, `BEDROCK_API_KEY_SECRET_NAME` werden gesetzt.
- `env/dev.bicepparam` + `env/pilot.bicepparam`: die Parameter sind eingetragen
  (vorbereitet, `aiProvider` bleibt vorerst `azure_ai_inference`). Zum Aktivieren
  dort `aiProvider = 'bedrock'` setzen und `bedrockModelId` füllen.
- Die Managed Identity liest den Bedrock-Key über denselben Key-Vault-Lesepfad
  (Vault-scoped „Secrets User") wie den LLM-Key — keine neue Rollenzuweisung nötig.

> ⚠️ **`main.json` regenerieren:** Das kompilierte ARM-Template `main.json` wurde
> hier mangels `az`/`bicep` NICHT neu erzeugt. Der Deploy nutzt `main.bicep`
> direkt (`--template-file main.bicep`); Runbook-Schritt 1
> (`az bicep build --file main.bicep`) erzeugt `main.json` aus der aktualisierten
> Quelle neu. Vor einem Deploy einmal ausführen.

## EU-Datenresidenz (verbindlich)
Bedrock ist nur EU-resident, wenn die **Runtime-Region eine EU-Region** ist
(`eu-*`, z. B. `eu-central-1` Frankfurt, `eu-west-1` Irland) UND ein
**EU-Inferenzprofil** (`eu.anthropic.*`) genutzt wird.

`backend/config.py` erzwingt das fail-closed: Läuft der Service in der Cloud
(`in_cloud_runtime()`) mit `AI_PROVIDER=bedrock` und **Nicht-EU-Region**, wirft
`load_settings()` einen `RuntimeError` — Mail-Inhalte Dritter dürfen die EU nicht
verlassen. Bewusster Ausnahmefall (nur Nicht-PII/Dev): `ALLOW_NON_EU_LLM=1`.

## Exakte Modell-/Inferenzprofil-ID ermitteln
Die verfügbaren EU-Inferenzprofile hängen vom AWS-Konto/Region ab. Ermitteln mit:
```
aws bedrock list-inference-profiles --region eu-central-1
```
Die passende `inferenceProfileId` (Präfix `eu.`) als `BEDROCK_MODEL_ID` setzen.
Das Modell muss im Konto freigeschaltet sein (Bedrock → Model access).

## AVV-Hinweis (Art. 28 DSGVO)
Für Amazon Bedrock als Auftragsverarbeiter gehört ein **AVV mit AWS** in die
AVV-Kette (EU-Region wählen); im DSFA/`docs/Datenfluss-AVV.md` dokumentieren.

## Verifikation
- `python -m pytest tests/` → **267 passed, 2 skipped** (Stand 2026-09-05; darin
  10 neue Tests für Zwei-Modell-Split und Prompt-Caching, u. a. der Nachweis, dass
  der Mailinhalt in KEINEM `system`-Block landet).
- Funktionaler Nachweis: `AI_PROVIDER=bedrock` → `engine_cfg()` → `llm_complete`
  erzeugt einen Converse-POST an
  `https://bedrock-runtime.eu-central-1.amazonaws.com/model/<id>/converse` mit
  `Authorization: Bearer …`; 401/403 liefert eine saubere Fehlermeldung ohne
  Token-Leak; der Dispatch-Log trägt nur `provider=bedrock`.
