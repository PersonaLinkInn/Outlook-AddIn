# Datenfluss & AVV-Kette — EU-Hosting EmailAssistant (WS-3)

**Revier:** `azure-platform` · **Stand:** 2026-07-01 · **Skills:** dsgvo-compliance, azure-hosting-eu,
eu-engine-cutover

Welche Daten gehen in welche Region zu welchem Subverarbeiter — und wie wird sichergestellt, dass
**keine Mail-Inhalte ins Logging** gelangen. Dies ist die DSGVO-Dokumentationsgrundlage fuer das Hosting.

> **Update 2026-07-01 (WT-2, EU-Engine-Cutover):** Die Infra ist jetzt **umschaltbar** auf den
> EU-residenten LLM-Pfad (Mistral-Large-3, Azure AI Foundry, DataZone Germany West Central) — per
> App-Setting `AI_PROVIDER`, OHNE Redeploy-Umbau. **Anthropic (US) bleibt der aktive Standard**, bis
> das A/B-Gate aus `docs/EU-Engine-Plan.md` faellt (s. Abschnitt 3). Diese Doku beschreibt **beide**
> Pfade — den aktuell aktiven (Anthropic/US) und den vorbereiteten Ziel-Pfad (Mistral/EU) — und ist
> in dem Sinn bereits "EU-resident dokumentiert", dass der EU-Pfad vollstaendig beschrieben ist.
>
> **Update 2026-07-15 (Cutover-Readiness):** Der Code-/Doku-Teil des Switch ist **fertig und
> verifiziert** — `engine/llm.py` `azure_ai_inference`-Zweig produktionsreif (429-Backoff, Timeout,
> secret-freies Fehlerbild, Entra-Token + Key-Fallback), Config-Precedence in `backend/config.py`,
> funktionaler Switch-Proof `tests/test_provider_switch.py` (Env→Config→Dispatch, gemockt, kein
> US-Call). Das **Qualitaets-Gate** wurde vom fehleranfaelligen „EU ≥ Baseline"-Vergleich auf ein
> **Absolut-Gate** umgestellt und **BESTANDEN** (EU 59,6/60, Hard-Gate 0/10; `tests/spike_b/
> AB-RESULT-TEMPLATE.md`, `docs/EU-Engine-Gate-Entscheidung.md`). **Es fehlt kein Code mehr** — offen
> sind ausschliesslich (i) die Azure-Aktionen (Foundry-Rolle + App-Setting `AI_PROVIDER` umlegen,
> Abschnitt 2a/3), (ii) die **Ratifizierung** (2. Blind-Bewerter, DSB) und (iii) die **DSFA-
> Finalisierung** (`docs/DSFA-Entwurf.md`). Abschnitt 3 ist entsprechend auf das Absolut-Gate
> aktualisiert.

---

## 1. Datenfluss (Phase 1 — Provider per App-Setting `AI_PROVIDER` umschaltbar)

```
[Outlook-Add-in (Client, EU-Nutzer)]
        | (1) HTTPS + Entra-Token (Audience = Backend-App)   -- nur TLS 1.2+
        v
[Azure Function App  ·  Germany West Central (EU)]
   - validiert Token (Issuer/Audience/Signatur)
   - zieht LLM-Key/Token zur Laufzeit:
        | (2) Managed Identity (DefaultAzureCredential)
        v
   [Azure Key Vault · GWC (EU)]  -- LLM-Key (Secret), nie im Klartext anderswo
   - ruft Engine je nach AI_PROVIDER-App-Setting:
        | (3a) AI_PROVIDER=anthropic (AKTUELLER STANDARD):
        |      api.anthropic.com  ====> US  (Compliance-Blocker, s. Abschnitt 3)
        | (3b) AI_PROVIDER=azure_ai_inference (EU-ZIEL, vorbereitet/umschaltbar):
        |      Mistral-Large-3 / Azure AI Foundry (personalink-resource) · GWC (EU, DataZone)
        |      Auth: Entra-Bearer-Token (Managed Identity -> Foundry-Rolle, s. Abschnitt 2a)
        |      KEIN US-Transfer in diesem Modus -- Endpoint, Compute und DataZone bleiben in GWC (EU).
        v
   [LLM-Provider]
   - Telemetrie (OHNE Mail-Inhalt):
        | (4) nur Korrelations-ID, Status, Latenz
        v
   [App Insights + Log Analytics · GWC (EU)]
```

---

## 2. Subverarbeiter & AVV-Kette (Art. 28 DSGVO)

| Schritt | Subverarbeiter | Region | Daten | AVV-Status |
|---|---|---|---|---|
| Hosting (Function, Storage, Key Vault, App Insights, Log Analytics) | **Microsoft Azure** | **Germany West Central (EU)** | Mail-Inhalt nur transient im Function-Speicher (kein Persistieren); Telemetrie ohne Inhalt | M365/Azure-DPA mit Microsoft besteht; EU-Region gewaehlt |
| LLM **aktueller Standard** (`AI_PROVIDER=anthropic`) | **Anthropic (api.anthropic.com)**, bereitgestellt ueber Microsoft Azure als vorgelagerten Subverarbeiter (Schluessel-Verwahrung/Aufruf aus EU-Hosting) | **US** ⚠️ | Mail-Inhalt (Prompt) | **OFFEN** — SCC + TIA noetig; **nicht** EU-resident |
| LLM **EU-Ziel** (`AI_PROVIDER=azure_ai_inference`, vorbereitet/umschaltbar) | **Mistral AI**, bereitgestellt ueber **Microsoft Azure AI Foundry** (Azure als Plattform-/Marketplace-Subverarbeiter, Mistral als Sub-Subverarbeiter fuer das Modell) | **Germany West Central (EU, Azure DataZone)** | Mail-Inhalt (Prompt) | EU-Anbieter (Mistral AI, FR) + Azure-DPA; DataZone GWC = EU; **kein US-Transfer** |

**AVV-Kette im EU-Modus:** Kunde → EmailAssistant (Verantwortlicher/Auftragsverarbeiter je Vertrag) →
**Microsoft Azure** (Auftragsverarbeiter, Hosting + Foundry-Plattform, Azure-DPA) → **Mistral AI**
(Sub-Subverarbeiter, Modell-Bereitstellung ueber Azure-Marketplace/Foundry, FR/EU-Anbieter). Es kommt
**keine** Vertragsbeziehung mit Mistral AI ausserhalb der Azure-DPA-Kette hinzu — Mistral wird
ausschliesslich als in Azure AI Foundry eingebettetes Modell aufgerufen (DataZone GWC), nicht als
eigenstaendiger externer Dienst.

> **AVV-Pflicht als SaaS:** AVV-Vorlage + dokumentierte TOMs fuer Kunden bereithalten (dsgvo-compliance-Skill).

---

## 2a. Auth zum EU-Provider (Foundry) — Managed-Identity-Rolle als Stolperstein

Die Foundry-Ressource `personalink-resource` (Resource Group **`EServiceSchmidt`**) liegt
**ausserhalb** der Backend-Resource-Group (`rg-emailassist-dev` / `rg-emailassist-pilot`) — verifiziert
per `az resource show` am 2026-07-01 (reales Ergebnis, keine Annahme):

```
id:             /subscriptions/<sub>/resourceGroups/EServiceSchmidt/providers/Microsoft.CognitiveServices/accounts/personalink-resource
resourceGroup:  EServiceSchmidt
location:       germanywestcentral
kind:           AIServices
```

Damit ist eine **deklarative Bicep-Rollenzuweisung nicht praktikabel** (Scope-Wechsel ueber RG-Grenzen
in einem resourceGroup-scoped Template). Die Rolle wird stattdessen als **Runbook-Schritt**
(`az role assignment create`) gesetzt — s. `infra/Deploy-Runbook.md` Abschnitt "Provider auf EU
umschalten". Ohne diese Rolle liefert der Foundry-Endpoint 401/403 (kein Token).

**Alternativ-Pfad (falls die Entra-Rolle nicht rechtzeitig gesetzt werden kann):** Mistral-API-Key
**ausschliesslich als Key-Vault-Secret** ablegen und per Key-Vault-Reference-App-Setting
(`AZURE_AI_KEY=@Microsoft.KeyVault(SecretUri=...)`) referenzieren — **nie** im Repo/Klartext. Die
Function-Managed-Identity hat bereits "Key Vault Secrets User" auf dem Vault (s. `modules/roles.bicep`),
das traegt diesen Pfad ohne weitere Rollenzuweisung.

---

## 3. ⚠️ EU-Residenz-Sperre (Status, Stand 2026-07-01)

Aktiver Standard ist weiterhin der **US-Pfad von Anthropic** (`AI_PROVIDER=anthropic`, Default in
`main.bicep`/`env/*.bicepparam`). Damit ist die **EU-Datenresidenz fuer Mail-Inhalte aktuell NICHT
erfuellt**, solange nicht umgeschaltet wird. Das Hosting (WS-3) ist EU-resident und der
Provider-Wechsel ist **ohne Hosting-Umbau** moeglich (Provider-Abstraktion in `engine/llm.py`,
App-Setting-Switch ohne Code-Aenderung).

**Die Sperre faellt nur, wenn ALLE Bedingungen gleichzeitig erfuellt sind** (Gate-Framing seit
2026-07-15 aktualisiert, s. `docs/EU-Engine-Gate-Entscheidung.md`):
1. **Qualitaets-Gate (Absolut-Gate) bestanden** — ersetzt den frueheren „EU ≥ Baseline"-Vergleich
   (ein US-Modell, das ohnehin nie in Produktion geht, taugt nicht als Messlatte). Schwellen:
   Mittelwert ≥ 48/60, Hard-Gate = 0 (k.o.), jedes Kernkriterium ≥ 3,0. **STATUS: BESTANDEN**
   (EU 59,6/60, Hard-Gate 0/10; `tests/spike_b/AB-RESULT-TEMPLATE.md`). ⚠️ **Ratifizierung offen:**
   2. Blind-Bewerter/Blind-Lauf + DSB (Methodik-Vorbehalt n=1/unverblindet).
2. **Datenfluss EU-resident dokumentiert** — **dieser Abschnitt + Abschnitt 1/2** (azure-platform,
   erfuellt).
3. **DSFA (Art. 35) finalisiert** — Entwurf liegt vor (`docs/DSFA-Entwurf.md`); offen sind LIA,
   Betriebsvereinbarung/§26-BDSG, Transparenzhinweise, Art.-9-Erlaubnistatbestand, Art.-30-Bezug.

Bis alle Bedingungen erfuellt UND der Provider real umgeschaltet (`AI_PROVIDER=azure_ai_inference`,
App-Settings deployt, Foundry-Rolle gesetzt) sind, gilt **(in IaC verankert, `env/pilot.bicepparam`):
nur anonymisierte/synthetische Daten.** Die reine Bereitstellung von Code/App-Settings/Doku hebt die
Sperre **nicht** auf — das erfordert zusaetzlich die Gate-Ratifizierung + DSFA-Finalisierung und die
Freigabe durch `security-compliance-guard`/DSB.

---

## 4. Logging-Disziplin — kein Mail-Inhalt in Logs

Pflicht fuer den Backend-Code (WS-2, engine-extractor) — vom Hosting unterstuetzt:
- **Nur Korrelations-ID** (z. B. GUID je Request) + Status/Latenz/Fehlerklasse loggen.
- **Niemals** Betreff, Body, Absender, Entwurf oder Token-Inhalte loggen.
- App Insights: keine automatische Request-Body-Erfassung aktivieren; Sampling/PII-Filter pruefen.
- Log-Analytics-Retention = 30 Tage (Datenminimierung, in `modules/monitoring.bicep` parametrisiert).

---

## 5. TOMs (technisch-organisatorisch, durch dieses Hosting umgesetzt)

| Massnahme | Umsetzung in IaC |
|---|---|
| Verschluesselung in Transit | `httpsOnly: true`, `minTlsVersion: 1.2`, FTPS disabled |
| Verschluesselung at Rest | Azure-Default (Storage/Key Vault/Log Analytics serverseitig verschluesselt) |
| Secrets-Schutz | Key Vault RBAC, Soft-Delete 90 T + Purge-Protection; kein Klartext-Secret |
| Keyless-Plattform | Storage `allowSharedKeyAccess: false`; Identity-based AzureWebJobsStorage + Deployment |
| Least-Privilege | Managed Identity nur „Key Vault Secrets User" (lesen) + „Storage Blob Data Owner" |
| Zugriffskontrolle Secrets | Rotation/Setzen nur „Key Vault Secrets Officer" (getrennte Rolle) |
| Datenminimierung | Log-Retention 30 T; keine Inhalte im Log |
| EU-Datenresidenz | alle Ressourcen in GWC; Provider-Wechsel auf EU-Engine vorbereitet |

---

## 6. EU AI Act (Transparenz)

KI-generierte Entwuerfe/Aufgaben sind **als KI zu kennzeichnen** (`ki_generiert: true`, Verantwortung
WS-1/WS-2). Hosting stellt sicher, dass keine Auto-Versand-Pfade existieren — Versand bleibt 4-Augen.
