# Add-in: Ziel-Clients & Kompatibilität (entschieden 2026-06-25)

Verbindliche Kompatibilitäts-Entscheidungen für das Outlook-Add-in.
Grundlage: Pilot nutzt **Microsoft 365 / Exchange Online**; Manifest = **Unified JSON (Microsoft 365)**.

## Ziel-Clients (Pilot)
| Client | Unified erreicht ihn via | API-Umfang | 4-Augen-Compose | Anmerkung |
|---|---|---|---|---|
| Outlook on the web | direkt | hoch | ✅ | primäres Dev-/Test-Ziel |
| New Outlook for Windows | direkt | hoch | ✅ | WebView2 |
| Classic Outlook (Windows) | generiertes XML (Deploy) | hoch | ✅ | Edge-WebView2-Runtime nötig |
| Outlook für Mac | generiertes XML (Deploy) | mittel | ✅ (verifizieren) | nur per zentraler Bereitstellung, nicht reines Sideload |

> **Konto-Voraussetzung:** Microsoft 365 / Exchange Online. IMAP/POP/Gmail-Konten unterstützen
> **keine** Web-Add-ins → auf dem Add-in-Weg nicht bedienbar.

## Zurückgestellt (später neu bewerten)
- **Outlook Mobile (iOS/Android):** vorerst **aus dem Scope**. Eingeschränkter API-Umfang;
  Add-in-Support + Feature-Tiefe separat neu bewerten, sobald Desktop/Web stehen.

## Verbindliche Folgen (Methodik)
1. **Zentrale Bereitstellung ab früh PFLICHT.** Erst das Deployment über das M365-Admin-Center
   erzeugt das XML-Fallback für Classic + Mac. Sideload nur fürs Dev-Testen auf Web/New Outlook.
   → Pilotfirma muss einen **M365-Admin** bereitstellen.
2. **Auth = SSO/NAA + MSAL-Dialog-Fallback (Pflicht, nicht optional).** Nahtloses SSO ist nicht auf
   allen Zielclients verfügbar; der Dialog-Fallback fängt das ab.
3. **Feature-Untergrenze = schwächster Zielclient (jetzt Mac).** Defensiv gegen Requirement Sets
   programmieren: `Office.context.requirements.isSetSupported('Mailbox', '1.x')` — nicht gegen die beste API.
4. **Toolchain = Agents/Teams Toolkit (VS Code)** wegen Unified-Manifest + SSO + Graph + zentraler
   Bereitstellung (statt reinem `yo office`).
5. **Test-Matrix statt localhost:** früh auf Web + New Outlook + Classic + Mac (echte Clients).
   „Läuft im Web-Add-in" ≠ „läuft auf Mac/Classic".
6. **Zwei Runtimes:** `addin/` = Node/TypeScript (Build-Zeit), `engine/`+`backend/` = Python/EU.
   CI braucht beide.

## Offene Klärung
- **M365-Admin-Zugang** der Pilotfirma für die zentrale Bereitstellung — vorhanden oder zu klären?

<!-- ADDITIV (Auto-Kategorisierung / LaunchEvents) — Detailplan: docs/Auto-Kategorisierung-Plan-Status.md -->
## LaunchEvents (ereignisbasierte Auto-Kategorisierung) — Client-Support
Das Event-Add-in (Auto-Set bei Eingang / Auto-Change nach Versand) läuft NEBEN der Task-Pane.
Defensiv gegen Requirement Sets programmiert (`isSetSupported`), damit schwächere Clients per
**No-Op** statt Fehler reagieren.

| Fähigkeit | Requirement | Web | New Outlook Win | Classic Win | Mac |
|---|---|---|---|---|---|
| Kategorien (`item.categories`/`masterCategories`) | Mailbox **1.8** | ✅ | ✅ | client-abhängig | eingeschränkt |
| `OnNewMessageReceived` (Auto-Set) | LaunchEvent | ✅ | ✅ | client-abhängig | eingeschränkt |
| `OnMessageSend` / Smart Alerts (Auto-Change) | LaunchEvent | ✅ | ✅ | client-abhängig | eingeschränkt |

- **Mobile:** außer Scope (wie oben). **Konto:** Exchange Online (Pflicht).
- **Zentrale Bereitstellung Pflicht** — `newMessageReceived` ist per Sideload nicht nutzbar.
- Auto-Change der **Ursprungs**-Mail braucht zusätzlich Graph `Mail.ReadWrite` (dokumentiert, gated).
