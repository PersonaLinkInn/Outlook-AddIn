# Spike B — Engine-Qualität: EU vs. Baseline (Setup & Plan)

**Ziel:** beweisen, dass die EU-gehostete LLM-Engine (Azure OpenAI, **EU Data Zone**) Antwortentwürfe
liefert, die **≥ der aktuellen Claude-Baseline** sind — gegroundet auf die Wissensbasis, an echten
**anonymisierten** Mails. Höchster Produkt-Derisk; keine Identity-/Add-in-Abhängigkeit.

## Voraussetzung: Azure-OpenAI-Ressource (EU Data Zone)
> ⚠️ **Vorlaufzeit:** Azure OpenAI kann eine **Freischaltung** verlangen (historisch 3–10 Werktage).
> Prüfen, ob das Abo sie schon hat — falls nicht, **JETZT beantragen** (langer Hebel von Spike B).

1. Azure-Portal → **Ressource erstellen → „Azure OpenAI"** (bzw. Azure AI Foundry).
2. **Region: Sweden Central** (beste Modellverfügbarkeit + EU Data Zone) **oder Germany West Central**
   (DE-Jurisdiktion, EU Data Zone). Beide EU.
3. Tarif Standard S0 → erstellen.
4. In **Azure AI Foundry** (Studio) → **Deployments → Modell bereitstellen**: aktuelles
   GPT-4-Klasse-Chat-Modell.
   - ⚠️ **Bereitstellungstyp = „DataZone Standard" (EU)** — **NICHT** „Global/Worldwide Standard".
   - ⚠️ **Modell muss DataZone-EU unterstützen** — auf der Modell-Detailseite Feld „Supported Azure regions" prüfen. **Befund 2026-06-25:** `claude-opus-4-8` ist in Foundry nur **Global Standard** (kein EU-DataZone) + **Preview** → als EU-Produktiv-Engine ungeeignet. „Claude über EU-Pfad" via Foundry derzeit nicht EU-resident → separater Pfad (Anthropic-EU/Bedrock EU) für später.
   - **Quota-Befund 2026-06-25 (Germany West Central, Data Zone Standard):** OpenAI-Modelle (gpt-5.5/gpt-5/gpt-4o/4.1 …) haben **0 TPM** zugeteilt → Kontingent erst anfordern (Lead-Time). **`Mistral-Large-3` hat bereits 20K TPM DataZone-Quota** → sofort deploybar, EU-resident, **EU-Anbieter (FR)**.
   - **→ Empfehlung Spike-B-EU-Kandidat: `Mistral-Large-3`** (entblockt sofort, stärkste EU-Souveränität-Story). gpt-5.x-Quota optional parallel anfordern für breiteren A/B-Vergleich.
5. Notieren: **Endpoint**, **Deployment-Name**, **api-version**, **Key** (oder Entra/Managed Identity).
6. Key → **Azure Key Vault**, niemals in `config`/Repo.

## Konfiguration (Ist-Stand 2026-06-25)
EU-Engine via **Azure AI Foundry / `Mistral-Large-3`** (Data Zone, Germany West Central) →
Provider-Zweig `azure_ai_inference` (OpenAI-kompatibel), **nicht** klassisches Azure OpenAI.

Deployment **Succeeded 25.6.2026** (Mistral-Large-3 v1, Data Zone, Germany West Central).
**OpenAI-SDK-kompatibel** (`from openai import OpenAI`); **Auth bevorzugt Entra** (kein Long-Lived-Key).

```jsonc
{
  "ai_provider": "azure_ai_inference",        // OpenAI-kompatibel via Foundry (openai-SDK + base_url)
  "azure_ai_project_endpoint": "https://personalink-resource.services.ai.azure.com/api/projects/personalink",
  "azure_ai_base_url": "https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/",
  "azure_ai_deployment": "Mistral-Large-3",
  "azure_ai_auth": "Entra: DefaultAzureCredential + get_bearer_token_provider (KEIN gespeicherter Key)",
  "azure_ai_key": "nur falls Key-Auth statt Entra → Azure Key Vault / Env, NIEMALS hier ablegen"
  // kein separates api_version nötig (OpenAI-kompatible /v1-Route)
}
```
**Aufruf:** `OpenAI(base_url=…, api_key=<Entra-Token-Provider>)`, dann `chat.completions.create(model="Mistral-Large-3", …)` — Foundry-Snippet ist die maßgebliche Referenz.
Baseline-Vergleich = bestehender Anthropic-/Claude-Pfad.

### Ausführen (von den Agenten gebaut, 2026-06-25)
```powershell
pip install -r engine/requirements.txt
$env:ANTHROPIC_API_KEY  = "<DEIN-KEY>"        # PLATZHALTER — niemals echten Key hier eintragen/committen (nur Env/Key Vault)
$env:AZURE_AI_BASE_URL  = "https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/"
$env:AZURE_AI_DEPLOYMENT = "Mistral-Large-3"
$env:AZURE_AI_KEY = "..."                      # ODER: az login (Entra bevorzugt, kein gespeicherter Key)
python tests/spike_b/run_ab.py                 # -> results/ab_results_*.json
python tests/spike_b/score_rubric.py           # interaktive Rubrik-Bewertung
```
Keys nie committen; `results/` vor dem Teilen auf PII prüfen (guard). Gate: Mittelwert(EU) ≥ Mittelwert(Baseline) UND Hard-Gate(EU) ≤ Baseline UND kein Kernkriterium > 1 Punkt darunter.

**Headless-Selbstcheck ohne Keys** (nur Pipeline-Nachweis, kein echtes Ergebnis):
`SPIKE_B_MOCK=1 python tests/spike_b/run_ab.py`. `score_rubric.py` berechnet die
"EU ≥ Baseline"-Entscheidung (alle 3 Bedingungen) automatisch und kann sie auch
nachträglich aus einer vorhandenen `scored_*.json` neu ziehen: `python
tests/spike_b/score_rubric.py --decision-only <scored_datei>`.

**Ergebnis-Eintrag (Re-Run gegen den gehärteten Prompt):** Vorlage in
`tests/spike_b/AB-RESULT-TEMPLATE.md` — dort trägt der User nach dem realen
Lauf (braucht `ANTHROPIC_API_KEY` + Azure-Auth für Mistral) nur noch die
Zahlen ein; die 3 Bedingungen sind dort als Checkliste vorbereitet.

## Datenbasis
- **10–15 anonymisierte** echte Mails (keine echten PII in den Spike). Kleine, repräsentative Stichprobe.

## Engine-Quelle (Wiederverwendung)
Aus Altprojekt `EmailAssistant Schmidt - Kopie`: `analyze_and_draft`, `call_claude`, Wissensbasis.

## Arbeit
- **engine-extractor:** `llm_complete(cfg, system, user_msg, max_tokens, timeout)` mit Verzweigung
  `cfg["ai_provider"] ∈ {anthropic, azure_openai}`; `call_claude` = Anthropic-Impl.;
  `call_azure_openai(...)` gegen das EU-Deployment (Chat Completions, 429-Backoff).
- **qa-verifier:** A/B-Harness — dieselben N Mails durch beide Provider, Entwürfe nebeneinander,
  Rubrik-Bewertung (Korrektheit, Ton, Grounding).

## DoD (Gate Spike B)
- EU-Entwurf **≥ Baseline** auf der Stichprobe (nach Rubrik unten, dokumentiert).
- Keine Klartext-Secrets; Bereitstellungstyp = **DataZone (EU)**; Testdaten anonymisiert.
- Freigabe durch `security-compliance-guard`.

## A/B-Bewertungs-Rubrik
Pro Test-Mail beide Entwürfe **blind** bewerten (Bewerter weiß nicht, welcher von Baseline=Claude
bzw. EU=Mistral-Large-3 stammt). Je Kriterium 0 / 2 / 4 Punkte, gewichtet.

| Kriterium | 0 | 2 | 4 | Gewicht |
|---|---|---|---|---|
| Faktische Korrektheit | falsch | teils | korrekt | ×3 |
| Grounding (Wissensbasis genutzt) | ignoriert/erfindet | teils | korrekt gegroundet | ×3 |
| Halluzinationsfreiheit | erfindet Zusagen/Fakten | kleinere Ungenauigkeit | nichts erfunden | ×3 |
| Vollständigkeit | Kernanliegen verfehlt | teilweise | alle Punkte adressiert | ×2 |
| Ton & Stil | unpassend | ok | firmengerecht/professionell | ×2 |
| Sprachqualität (DE) | fehlerhaft | holprig | natürlich/korrekt | ×1 |
| Verwendbarkeit (Anrede/Gruß/Format) | Nacharbeit nötig | leicht | direkt sendbar | ×1 |

**Max. gewichtet: 60 Punkte/Entwurf.**

**Hard-Gate (überstimmt Punktzahl):** Erfindet ein Entwurf eine **verbindliche Zusage, Preis, Frist
oder Fakt**, die nicht aus Mail + Wissensbasis stammt → für diese Mail **durchgefallen** (im
4-Augen-Kontext besonders kritisch). Vorkommen zählen.

**Entscheidung „EU ≥ Baseline":** über die 10–15 Mails gilt EU als bestanden, wenn
1. Mittelwert(EU) ≥ Mittelwert(Baseline), **und**
2. Hard-Gate-Verstöße(EU) ≤ Baseline, **und**
3. kein Kernkriterium (Korrektheit/Grounding/Halluzination) im Mittel > 1 Punkt unter Baseline.

**Prozess:** wo möglich zwei unabhängige Bewerter (4-Augen); Differenzen klären. `qa-verifier`
protokolliert Scores je Mail + Aggregat; `security-compliance-guard` prüft Anonymisierung der Stichprobe.

## Lead-Prompt
```
Du bist der project-coordinator (Lead) im Projekt Outlook-Add-In EmailAssistant.
Starte die Phase-0-Spike-B-Sitzung. Lies zuerst: CLAUDE.md, docs/Projektplan-Addin-Pivot.md,
docs/Spike-B-Engine-EU.md, Skill dsgvo-compliance.

Spawne (Subagent-Definitionen in .claude/agents/):
- "engine" via engine-extractor → aus dem Altprojekt "EmailAssistant Schmidt - Kopie"
  analyze_and_draft/call_claude/Wissensbasis nach engine/ herauslösen; llm_complete-Abstraktion
  (anthropic | azure_openai) + call_azure_openai gegen das EU-Deployment (Endpoint/Deployment/
  api-version/Key aus Key Vault bzw. Env, NICHT hartkodiert).
- "qa" via qa-verifier → A/B-Harness: dieselben 10-15 anonymisierten Mails durch Claude (Baseline)
  und Azure OpenAI EU; Entwürfe nebeneinander + Rubrik-Bewertung (Korrektheit, Ton, Grounding).
- "guard" via security-compliance-guard → prüfen: keine Klartext-Secrets, Bereitstellungstyp =
  DataZone (EU), Testdaten anonymisiert; gibt die Scheibe frei.

Als Lead durchsetzen:
1. Require plan approval; Freigabe NUR mit funktionalem Nachweis (echte Entwürfe beider Provider +
   dokumentierte Bewertung), nicht nur "läuft".
2. Disjunkte Dateien: engine/ (engine-extractor) vs. tests/ (qa-verifier).
3. guard hat kein Write — Funde an dich.

Gate Spike B (DoD): EU-Entwurf >= Claude-Baseline auf der Stichprobe, dokumentiert; keine
Klartext-Secrets; EU-Datenresidenz (DataZone) eingehalten.
```

## Quellen
- Azure OpenAI Data Zones (EU): https://azure.microsoft.com/en-us/blog/announcing-the-availability-of-azure-openai-data-zones-and-latest-updates-from-azure-ai/
- Foundry Deployment-Typen: https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/deployment-types
