# addin/ — Outlook Add-in (Office.js / TypeScript)

**Revier:** `addin-developer` · **lädt Skills:** officejs-addin, session-coordination

Die UI, die *in* Outlook läuft → „voll synchron" + „wie Outlook" geschenkt.

## Spike A — Sideload-Anleitung

### Voraussetzungen
- Node.js >= 18
- Microsoft 365-Konto (Exchange Online)

### 1. Add-in starten

```bash
cd addin
npm install
npm start
```

Der webpack-dev-server startet mit selbst-signiertem HTTPS-Zertifikat auf `https://localhost:3000`.
Beim ersten Start fragt der Browser nach Zertifikatsvertrauen — einmal bestätigen.

### 2. Sideload in Outlook Web

1. Outlook Web (`https://outlook.office.com`) öffnen und eine beliebige Mail aufrufen.
2. Rechts oben auf die drei Punkte (`...`) klicken → **"Get Add-ins"** (oder „Add-ins abrufen").
3. Im Add-ins-Dialog links **"My add-ins"** → **"Add a custom add-in"** → **"Add from file..."** wählen.
4. Die Datei `addin/manifest.json` hochladen und bestätigen.
5. Den Dialog schließen und eine Mail öffnen.

### 3. Add-in verwenden

Im Ribbon der geöffneten Mail erscheint die Gruppe **EmailAssistant** mit dem Button **Graph-Test**.
Klick auf den Button öffnet die Task-Pane. Dort auf **"Graph-Test starten"** klicken.

### Troubleshooting

- **Zertifikatsfehler im Browser:** `https://localhost:3000/taskpane.html` direkt im Browser
  aufrufen und das selbst-signierte Zertifikat einmalig akzeptieren.
- **Ribbon zeigt Add-in nicht:** Manifest-JSON auf valides JSON prüfen (z.B. mit `node -e
  "JSON.parse(require('fs').readFileSync('manifest.json','utf8'))"`).
- **Auth-Fehler:** Azure-App-Registrierung muss `https://localhost:3000/dialog.html` als
  SPA-Redirect-URI eingetragen haben (Pflicht des graph-integrator).

---

## Inhalt (Soll — Phase 2+)
- **Unified-Manifest (JSON, Microsoft 365)** — Task-Pane-Button „KI-Antwort". Classic/Mac via beim Deploy generiertem XML-Fallback.
- Task-Pane: liest Mail via `Office.context.mailbox.item`, ruft `POST /draft`.
- **4-Augen-UI:** Entwurf anzeigen (als KI gekennzeichnet) → Mensch prüft/bearbeitet → erst dann
  `displayReplyForm` / `item.body.setAsync`. Kein Versand ohne Freigabeschritt.
- CRM-Vorschläge aus `POST /tasks` anzeigen, bestätigen, zuweisen (ebenfalls 4-Augen).

## Ziel-Clients & Setup (Details: `docs/Add-in-Kompatibilitaet.md`)
- **Clients:** Outlook Web, New Outlook Win, Classic Outlook Win, Mac. **Mobile vorerst raus.**
- **Manifest:** Unified JSON; **zentrale Bereitstellung** (M365-Admin) ab früh — sonst kein Classic/Mac.
- **Auth:** SSO/NAA + **MSAL-Dialog-Fallback** (Pflicht).
- **Toolchain:** Agents/Teams Toolkit (VS Code), Node/TypeScript. Defensiv gegen Requirement Sets (`isSetSupported`).

## DoD
Im echten Outlook auf **Web + Classic + Mac** (zentral bereitgestellt): Klick → Entwurf erscheint →
Freigabe → eingefügt. Lauffähig auf allen Ziel-Clients. Freigabe durch `security-compliance-guard`.
