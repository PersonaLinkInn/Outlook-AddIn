# 🧹 Cleanup- & Deploy-Härtungs-Backlog — Kickoff (Goal-Prompt)

**Stand:** 2026-06-30 · Als `/goal` gesetzt. Detailplan: `docs/Cleanup-Backlog-Plan.md`.

> Dieser Prompt startet die Cleanup-Sitzung. Er schließt die Hygiene-Lücken, die beim ersten realen
> EU-Deploy (dev) auftauchten, damit der Pilot-Deploy reibungslos läuft. **Der EU-Residenz-Blocker
> (US-Anthropic) ist bewusst NICHT Teil dieser Sitzung** — das ist der eigentliche Pilot-Blocker und
> gehört in eine eigene Sitzung.

```
Plane und finalisiere den Cleanup- & Deploy-Härtungs-Backlog (nach dem ersten EU-Deploy). Lies ZUERST
den kanonischen Stand: docs/SESSION-HANDOFF.md (Abschnitt „🚀 EU-Deploy (dev) LIVE" + Cleanup-Backlog),
infra/Deploy-Runbook.md, backend/README.md und die Skills azure-hosting-eu + dsgvo-compliance.

Kontext: Der erste reale EU-Deploy (dev) läuft End-to-End (Add-in → Token B → Azure Function GWC →
Key Vault → Engine → /draft). Dabei tauchten Hygiene-Lücken auf, die den PILOT-Deploy sonst holprig
machen. Ziel dieser Sitzung: diese Lücken sauber schließen, mit funktionalem Nachweis, sodass der
nächste (Pilot-)Deploy reibungslos durchläuft. KEIN „build OK" ohne Nachweis.

Umzusetzen (revier-disjunkt an Agents verteilen):
- mojibake-.ps1 fixen (azure-platform): infra/scripts/register-backend-entra-app.ps1,
  infra/scripts/set-keyvault-secret.ps1 und backend/build_deploy.ps1 brechen in Windows PowerShell 5.1,
  weil sie UTF-8-ohne-BOM mit Umlauten/Gedankenstrichen sind (cp1252-Fehlparse). Re-encode (UTF-8-mit-BOM
  ODER ASCII-only), Nachweis = parsefehlerfrei via [System.Management.Automation.Language.Parser]::ParseFile.
- Staging-Build robust (engine-extractor, backend/): backend/build_deploy.ps1 muss local.settings.json
  (FUNCTIONS_WORKER_RUNTIME=python, KEINE Secrets) ins Staging legen, damit `func azure functionapp publish`
  OHNE --python die Sprache erkennt. README/Runbook-Befehlsfolge nachziehen.
- /health-Region-Label (engine-extractor + azure-platform abgestimmt): /health meldet region "local-dev"
  statt der echten Region. Das Region-App-Setting (REGION) im Bicep setzen UND in backend/config.py
  lesen, sodass /health die reale Region (germanywestcentral) zeigt — der Deploy-Smoke-Nachweis.
- Add-in-Config sauber trennen (addin-developer + graph-integrator): addin/src/backendConfig.ts und
  authConfig.ts zeigen aktuell per Hardcode-Default auf das dev-Backend/App-ID (Test-Wiring). Den
  Hardcode-Default entfernen und env/global-getrieben machen (Default zurück auf localhost/Platzhalter),
  ABER einen dokumentierten, einfachen Weg bereitstellen (z. B. Global-Injection in taskpane.html oder
  eine committed dev-Konfig), sodass das LAUFENDE Dev-Add-in weiter auf das deployte Backend zeigt und
  der aktuelle Outlook-Test NICHT bricht. Prod/Pilot-Werte über Build-Env/zentrale Bereitstellung.
- Guard-Review (security-compliance-guard): die Functions-Hülle backend/function_app.py (ANONYMOUS-Auth-
  Level-Begründung, _StripRoutePrefix-Shim, Catch-all-Route) plus die obigen Änderungen gegenprüfen;
  Secrets-Hygiene (keine echten Keys in local.settings/Repo); Gate vor „fertig".

NICHT in dieser Sitzung (sichtbar als Blocker halten, NICHT vortäuschen erledigt): die EU-residente
Engine (LLM-Call geht weiter an US-Anthropic) — das ist der eigentliche Pilot-Blocker und gehört in eine
eigene Sitzung; zentrale M365-Bereitstellung; DSFA/Pen-Test; BetrVG §87.

Erstelle docs/Cleanup-Backlog-Plan.md, suche nach nötigen, noch nicht vorhandenen Skills und lege sie an,
und verteile dann klare, revier-disjunkte Aufgaben an die passenden Agents. Dispatch in Wellen nach
Abhängigkeiten. Funktionaler Nachweis (pytest 134/2 + Proofs bleiben grün; .ps1 parsen fehlerfrei;
/health zeigt echte Region; Add-in-Test bricht nicht). Ziel ist die effektive Finalisierung des Backlogs.
```
