# Phase-2 Client-Test-Matrix & Runbook (WS2-4)

**Rolle:** qa-verifier · **Stand:** 2026-06-30 · **Revier:** `tests/` (read-only ggü. `addin/`, `backend/`)
**Prüfgegenstand:** Add-in-4-Augen-Flow (WS2-1) gegen Backend (Phase 1) in den vier Ziel-Clients.

> **Geltungsbereich / Ehrlichkeits-Hinweis.** Dieses Dokument ist ein **manuelles Runbook**.
> Die Schritte unten sind **noch nicht** als echte Outlook-Klicks ausgeführt — ein Add-in lässt
> sich nur in einem echten Outlook-Host (Web/New/Classic/Mac) mit gültigem M365-Konto bedienen,
> nicht headless. Was **automatisiert** bereits grün nachgewiesen ist, steht in Abschnitt 1;
> was **nur als echter Outlook-User-Schritt** verifizierbar ist, ist in der Matrix (Abschnitt 4)
> und in Abschnitt 6 klar als „offen: Outlook-User" markiert. Es werden **keine** ausgeführten
> Klicks erfunden.

---

## 1. Was bereits automatisiert grün ist (kein Outlook nötig)

Diese Nachweise laufen real und decken die Logik unter der UI ab. Reproduktion:

| Check | Befehl (in `addin/` bzw. Repo-Root) | Ergebnis (2026-06-30) |
|---|---|---|
| TypeScript-Typcheck | `cd addin && npm run typecheck` | exit 0, keine Fehler |
| Produktions-Build | `cd addin && npm run build` | exit 0 (nur Bundle-Size-Warnungen) |
| Headless-Proof (4-Augen/Badge/Dev-Pfad) | `cd addin && npm run proof` | 31/31 PASS, „alle Proofs gruen" |
| Backend/Engine-Suite | `python -m pytest tests/ -q` | 105 passed, 2 skipped |
| Vertrags-/Drift-Check Add-in↔Backend | `python -m pytest tests/test_contract_addin_backend.py -q` | 17 passed (kein Drift) |

**Damit headless belegt** (also **nicht** erneut per Outlook-Klick zu beweisen):
- No-Auto-Send-Invariante: `gate.insert()` wirft ohne frische Freigabe; jede Editor-Änderung
  widerruft die Freigabe; geänderter Text nach Freigabe ⇒ blockiert (`proof_addin.cjs` §1).
- KI-Badge wird nur bei `ki_generiert=true` gerendert; Varianten + HTML-Escaping (XSS) (§2).
- Dev-Pfad sendet **keinen** `Authorization`-Header; scharfer Pfad sendet `Bearer` (Token nie in URL) (§3).
- Office-Schreibpfad (`displayReplyForm`/`setAsync`) existiert **nur** in `taskpane.ts`, geroutet über
  `gate.insert(...)` (§4).
- Request/Response-Felder + Enums (ton/laenge/sprache/varianten/mode, `ki_generiert`, `varianten`)
  sind deckungsgleich zwischen `backendClient.ts` und `backend/schemas.py`.

**Was hier prinzipiell NICHT abgedeckt ist:** die echte Office.js-Host-Integration (Ribbon-Button
erscheint, Task-Pane lädt, `mailbox.item` liefert reale Mail, `displayReplyForm`/`setAsync` fügen real
ein, Requirement-Set-Support pro Client). Genau das ist der Outlook-User-Teil unten.

---

## 2. Voraussetzungen (einmalig, vor jedem Client-Test)

1. **Dev-Cert vertrauenswürdig** (Spike A erledigt): `office-addin-dev-certs`. Sonst lädt die Pane nicht.
2. **Add-in-Dev-Server**: `cd addin && npm start` → bedient `https://localhost:3000` (taskpane.html, manifest).
3. **Lokales Dev-Backend per HTTPS** mit `AUTH_DISABLED=true`:
   - Default-Backend-URL der Pane ist `https://localhost:8000` (`backendConfig.ts`).
   - **Mixed-Content-Falle (kritisch):** Die Pane läuft unter **https**://localhost:3000. Browser/WebView
     blockieren **http**-Requests aus einer https-Seite. Das Dev-Backend **muss daher über HTTPS** laufen
     (eigenes Zertifikat) **oder** über einen Dev-Proxy gleicher Origin. Ein reines `http://localhost:8000`
     wird **stumm geblockt** → „KI-Entwurf erstellen" schlägt ohne sichtbaren Netzfehler fehl.
   - `AUTH_DISABLED=true`, weil ohne registrierte `BACKEND_APP_ID` kein Token geholt wird
     (`isBackendAppConfigured()==false` ⇒ Aufruf ohne `Authorization`). CORS muss `https://localhost:3000`
     erlauben (WS2-3: Default-Allowlist enthält genau diesen Origin).
4. **Konto:** Microsoft 365 / Exchange Online (Pflicht; IMAP/Gmail = kein Add-in).
5. **Sideload je Client** — siehe Spalte „Sideload" in der Matrix.

> Ohne erreichbares Dev-Backend bleiben **UI/4-Augen-Schritte** dennoch testbar (Button erscheint,
> Pane lädt, Freigabe-Gate sperrt das Einfügen) — nur die KI-Inhalte (Entwurf/Summary/Kategorie)
> kommen dann nicht. Das ist ein nützlicher Teil-Durchlauf, falls das Backend noch fehlt.

---

## 3. Exakter Klick-Pfad (Soll-Ablauf, identisch in allen Clients)

Labels/IDs sind 1:1 aus `addin/src/taskpane.html` und `manifest.xml` entnommen.

| # | Schritt (User-Aktion) | Pass-Kriterium |
|---|---|---|
| 1 | Eine **Nachricht öffnen** (Lesen-Surface) bzw. **neue Antwort/Mail verfassen** (Verfassen-Surface). | — |
| 2 | Im Ribbon **„KI-Antwort"** klicken (Gruppe „EmailAssistant"). | Task-Pane öffnet; Statuszeile zeigt `Host: Outlook \| Platform: …`. Untertitel zeigt „Modus: Lesen (Antwort)" bzw. „Modus: Verfassen". |
| 3 | Optional Regler setzen: **Ton** / **Länge** / **Sprache** / **Varianten** (1–3). | Auswahl bleibt stehen. |
| 4 | **„KI-Entwurf erstellen"** klicken. | Status „Lese Mail und erstelle KI-Entwurf …" → danach erscheint **KI-Badge** („KI-generiert / vor Versand prüfen") + ggf. Kategorie-Badge; **Varianten-Liste**; erste Variante steht im Editor. |
| 5 | (Optional) **Variante** in der Liste anklicken. | Editor übernimmt den Varianten-Text; Freigabe ist **nicht** gesetzt (Hinweis „Noch nicht freigegeben"). |
| 6 | Im **Editor** den Text bearbeiten. | Bei jeder Änderung bleibt/wechselt der Hinweis auf „Noch nicht freigegeben"; **„In Antwort einfügen" ist deaktiviert**. |
| 7 | (Optional) **„Verbessern"** klicken (mode=improve auf dem Editortext). | Verbesserter Text ersetzt den Editorinhalt, KI-Badge sichtbar, weiterhin **nicht** freigegeben. |
| 8 | **NEGATIVTEST (No-Auto-Send):** ohne Freigabe versuchen einzufügen — Button ist disabled; (falls per DOM/Script erzwungen) `gate.insert` wirft. | **Kein** Insert/Reply ohne Freigabe. Fehlertext „Einfuegen blockiert: keine Freigabe …". |
| 9 | **„Freigeben (Vier-Augen)"** klicken. | Status „Entwurf freigegeben …"; „In Antwort einfügen" wird **aktiv**; im **Audit-Log** erscheint ein Eintrag (Freigebender + Zeitstempel, **kein** Mail-Klartext). |
| 10 | **„In Antwort einfügen"** klicken. | Lesen-Surface: **Antwortformular** öffnet mit eingefügtem Text (`displayReplyForm`). Verfassen-Surface: aktueller Mailbody wird gesetzt (`setAsync`). Status nennt den Freigebenden. **Kein automatischer Versand** — der Versand bleibt manueller Outlook-Schritt. |
| 11 | Editor **nach** Freigabe ändern, erneut einfügen versuchen. | Einfügen **blockiert** („Entwurf wurde nach der Freigabe geaendert …") bis zur erneuten Freigabe. |

**Zusatzfunktionen (optional je Lauf):** „Zusammenfassung" (`/summary`-Panel mit KI-Badge),
„Kategorisieren" (Kategorie-/Dringlichkeits-Badge, `urgent`-Stil bei hoher Dringlichkeit),
„Graph-Test (Diagnose)" (Spike-A-Pfad, `/me` + `/me/todo/lists`).

---

## 4. Client-Matrix (Web / New Outlook / Classic / Mac)

**Floor = Mac.** Manifest deklariert `Mailbox` **MinVersion 1.1** (`manifest.xml` + VersionOverrides);
`taskpane.ts` gated defensiv via `isSetSupported('Mailbox','1.1')` und zeigt sonst die
Requirement-Warnung. Verwendete Office.js-APIs: `item.subject`, `item.from`, `item.body.getAsync(Text)`,
`item.body.setAsync(Html)`, `item.displayReplyForm`, `userProfile.displayName`, `requirements.isSetSupported`.

| Client | Manifest/Sideload | Erwartung (Soll) | Status |
|---|---|---|---|
| **Outlook Web** (`outlook.office.com` / `outlook.cloud.microsoft`) | Unified JSON **oder** `manifest.xml` per „Add-in verwalten → Eigenes Add-in". In Spike A bereits org-weit bereitgestellt. | Schritte 1–11 voll. Lesen-Surface: `displayReplyForm`. Bester Support, primäre Dev-Schleife. | **offen: Outlook-User** |
| **New Outlook (Windows)** | Wie Web (gleiche WebView2-Engine). Sideload via M365/Web-Add-in-Verwaltung. | Wie Web. `Platform: …` weist auf Desktop-WebView. | **offen: Outlook-User** |
| **Classic Outlook (Windows)** | **XML-Fallback** (`manifest.xml`) — über **zentrale Bereitstellung (M365-Admin-Center)** Pflicht; kein freier Sideload wie Web. | Schritte 1–11. WebView2 vorausgesetzt. `displayReplyForm`/`setAsync` vorhanden. | **offen: Outlook-User** + **offen: M365-Admin-Zugang** |
| **Outlook Mac** | **XML-Fallback** via zentrale Bereitstellung. **Schwächster Client = Floor.** | Mind. Mailbox 1.1: lesen (`subject`/`from`/`body.getAsync`), Editor, Freigabe, Einfügen (`displayReplyForm`/`setAsync`). Wenn 1.1 fehlt ⇒ Requirement-Warnung sichtbar (Soll). | **offen: Outlook-User** (höchste Priorität, da Floor) |

**Sideload-Realität:** freier Sideload nur Web/New Outlook. Classic/Mac brauchen **zentrale
Bereitstellung** durch den M365-Admin der Pilotfirma (XML) — externer, noch offener Punkt
(siehe SESSION-HANDOFF „Extern offen").

---

## 5. Pass-/Fail-Kriterien je Client (Kurzform zum Abhaken)

Pro Client gilt **bestanden**, wenn alle folgenden Punkte erfüllt sind:

- [ ] Ribbon-Button **„KI-Antwort"** erscheint (Lesen **und** Verfassen).
- [ ] Task-Pane lädt; korrekte Surface-Anzeige (Lesen/Verfassen).
- [ ] „KI-Entwurf erstellen" liefert Entwurf **mit sichtbarem KI-Badge** (sofern Backend erreichbar).
- [ ] Varianten wählbar; Editor frei editierbar.
- [ ] **„In Antwort einfügen" ist vor Freigabe deaktiviert** und wirft bei erzwungenem Aufruf (No-Auto-Send).
- [ ] Nach „Freigeben" ⇒ Einfügen möglich; **Audit-Log-Eintrag** (Freigebender+Zeit, kein Klartext).
- [ ] Einfügen landet im Antwortformular/Body; **kein automatischer Versand**.
- [ ] Änderung nach Freigabe ⇒ Einfügen erneut blockiert.
- [ ] Fehlt Mailbox 1.1 ⇒ Requirement-Warnung sichtbar (statt stiller Fehler).

---

## 6. Was ausschließlich als echter Outlook-User-Schritt offenbleibt (für WS2-5/Lead)

Diese Punkte **kann der qa-verifier headless nicht beweisen** — sie brauchen einen echten Outlook-Host
und (für Classic/Mac) M365-Admin-Bereitstellung. Bewusst **nicht** als ausgeführt deklariert:

1. **Sichtbarkeit & Laden:** Ribbon-Button „KI-Antwort" erscheint, Task-Pane lädt, `Office.onReady`
   feuert mit `host=Outlook` — je Client (Web/New/Classic/Mac).
2. **Reale Mail-Lese-Integration:** `mailbox.item.subject/from/body.getAsync` liefern den echten Mailinhalt.
3. **Realer Schreibpfad:** `displayReplyForm` (Lesen) bzw. `body.setAsync` (Verfassen) fügt im jeweiligen
   Client real ein.
4. **Requirement-Set-Support pro Client:** ob `Mailbox 1.1` (Floor) auf Outlook **Mac** tatsächlich greift
   bzw. die Requirement-Warnung sonst erscheint.
5. **End-to-End mit Backend über HTTPS** (Mixed-Content-frei) + `AUTH_DISABLED=true`: echter `/draft`-
   Entwurf erscheint in der Pane.
6. **Zentrale Bereitstellung Classic/Mac** (M365-Admin der Pilotfirma) — Voraussetzung, extern offen.

**Empfehlung an den Lead:** Den End-to-End-Klick zuerst in **Outlook Web** (bereits sideloadbar aus
Spike A) und dann auf **Mac** (Floor) abnehmen; Classic erst nach Admin-Bereitstellung. Spike-A-Stil:
echter Klick mit Screenshot/Protokoll als funktionaler Nachweis.
