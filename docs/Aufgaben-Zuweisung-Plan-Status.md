# Aufgaben-Zuweisung/Weiterleitung — Plan & Status

Goal: Aus `/tasks` erkannte Aufgaben sollen sich **nach expliziter menschlicher Freigabe**
an **andere Nutzer** zuweisen/weiterleiten lassen — über Microsoft **Planner** (Assignments)
oder niederschwellig per **Mail-Weiterleitung**. Klar getrennt vom persönlichen To-Do-Pfad
(`taskGraph.ts`), Token A via NAA wie bisher.

Invarianten (technisch erzwungen): KI-Kennzeichnung, Vier-Augen, No-Auto-Send/Create und
speziell **No-Auto-Assign** (keine automatische/KI-Personen-Zuweisung).

---

## ⚠️ VORGESCHALTETER COMPLIANCE-GATE (primärer Gate-Punkt — vor Produktiv-Rollout)

Diese Funktion darf **NICHT produktiv scharf geschaltet** werden, bevor die folgenden Punkte
freigegeben und dokumentiert sind. Der Code setzt die technischen Leitplanken um, hebt diesen
Gate aber **nicht** auf (der Code kann keine Betriebsrats-/DSGVO-Freigabe ersetzen).

### 1. BetrVG §87 (Mitbestimmung) — Betriebsrat
- Systematische **Zuweisung von Arbeit an Beschäftigte** durch ein (KI-)System ist nach
  **BetrVG §87 Abs. 1 mitbestimmungspflichtig**. Betriebsrat-Zustimmung bzw. eine
  **Betriebsvereinbarung** ist **erforderlich vor Produktiv-Rollout**.
- Das Projekt hält bewusst „keine Personen-Zuweisung": Die KI schlägt **keinen Empfänger**
  vor (`zuweisung_vorschlag` bleibt hart `null`, `backend/schemas.py`). Zuweisung ist
  **ausschließlich** ein manueller, menschlicher Akt.
- Empfehlung für die Betriebsvereinbarung: Zweck, manuelle Empfängerwahl (keine KI-Vorauswahl),
  Vier-Augen-Freigabe, Protokoll-Umfang (wer/wem/wann, **kein** Mail-Inhalt), Widerspruchsrecht.

### 2. DSGVO — Rechtsgrundlage / AVV / Zweckbindung / Datenminimierung
- Eine Zuweisung verarbeitet **Personendaten** (Empfänger-ID/-Name, Gruppen-Mitgliederlisten).
  Erforderlich: **Rechtsgrundlage** (Art. 6 — i. d. R. berechtigtes Interesse/Arbeitsvertrag
  i. V. m. §26 BDSG), **AVV-Kette** (Microsoft 365/Graph als Auftragsverarbeiter), **Zweckbindung**.
- **Datenminimierung umgesetzt:** Mitglieder-Abruf nutzt `$select=id,displayName,mail,userPrincipalName`
  (`plannerAssign.listGroupMembers`). Das Zuweisungs-Protokoll (`AssignConfirmationGate`) speichert
  **keinen** Mail-/Aufgaben-Klartext — nur Inhalts-**Hash**, Ziel-Plan-ID, Empfänger-ID/-Name,
  Zuweisenden und Zeitstempel.
- 🔒 **Sperre** „nur synthetische/anonymisierte Mails" bis EU-Engine-A/B-Gate bleibt aktiv:
  Abnahme nur mit **synthetischen Testmails/Testnutzern**.

**Ohne diese beiden Freigaben: KEIN Produktiv-Rollout.**

---

## Was gebaut & getestet ist (funktionaler Nachweis, headless)

Neue, vom To-Do-Pfad **disjunkte** Dateien (mein Revier — bestehende Logik unangetastet):

| Datei | Zweck |
|---|---|
| `addin/src/assignConfirm.ts` | Vier-Augen-Gate für die Zuweisung. Erzwingt **manuell gewählten Empfänger + Plan** vor `create()`. Reine Logik (browser-/Office-/Graph-frei). |
| `addin/src/plannerAssign.ts` | Graph-Transport: `listGroupMembers`/`listGroupPlans` (manuelle Auswahl), `createAssignedPlannerTask` (POST `/planner/tasks` mit `assignments`), `buildAssignments`, `buildForwardDescriptor` (Mail-Weiterleitung). Idempotenz/429-Backoff wie `taskGraph.ts`. |
| `addin/src/assignRender.ts` | Empfänger-/Plan-Dropdowns **ohne Vorauswahl** (No-Auto-Assign), Zuweisungs-Protokollzeile (wer/wem/wann), Escaping. |
| `addin/test/proof_assign.cjs` | Headless-Nachweis (in `npm run proof` registriert). |

**Proof-Ergebnis (`node addin/test/proof_assign.cjs`): alle Zuweisungs-Proofs grün.** Abgedeckt:
- **No-Auto-Assign erzwungen:** Gate wirft ohne Bestätigung; `confirm()` wirft **ohne manuell
  gewählten Empfänger** *und* ohne Plan; Empfänger-/Plan-/Titel-Änderung nach Bestätigung
  verwirft die Freigabe; `revoke()`; Protokoll ohne Klartext (nur wer/wem/wann/Hash).
- **Transport (gemockt):** korrekter `assignments`-Block (`@odata.type`
  `#microsoft.graph.plannerAssignment` + `orderHint`), **genau ein** Empfänger,
  Pflichtfelder (planId/title/assigneeId) erzwungen — zusätzlicher Transport-Guard gegen
  Auto-Assign; Idempotenz (Doppelklick = 1 POST, anderer Empfänger = neuer POST);
  Token nie in URL, nur `Authorization: Bearer`.
- **Mitglieder-Pagination** via `@odata.nextLink`; Dropdowns ohne Auto-Auswahl; Escaping.
- **Leichte Variante:** `buildForwardDescriptor` (Mail-Weiterleitung, kein Auto-Send, kein Auto-Pick).
- **Statisch:** `createAssignedPlannerTask` nur in `plannerAssign.ts`/`taskpane.ts`;
  `assignConfirm.ts` browser-frei; `zuweisung_vorschlag` bleibt `None`.

`npm run typecheck` grün. Bestehende Proofs (`proof_crmtasks`, `proof_taskgraph`, `proof_manifest`,
`proof_addin`) bleiben grün.

---

## Technischer Weg (zwei Varianten)

### A) Planner-Variante (systemseitige Zuweisung)
1. Mensch wählt **Gruppe/Team** → `listGroupMembers` / `listGroupPlans` (nur Anzeige, nichts auto-gewählt).
2. Mensch wählt **Ziel-Plan** und **Empfänger** manuell + bestätigt → `AssignConfirmationGate.confirm`.
3. `AssignConfirmationGate.create(...)` ruft `createAssignedPlannerTask` → `POST /planner/tasks`
   mit `assignments: { <userId>: { @odata.type, orderHint } }`.

### B) Leichte Variante (Mail-Weiterleitung, ohne systemseitige Personendaten-Zuweisung)
- `buildForwardDescriptor(toEmail, taskTitle, note)` erzeugt Betreff/Body; die UI reicht das an
  `Office.context.mailbox.item` (neue Nachricht / Reply-Form) — **kein Auto-Send**, der Mensch
  versendet. Der Empfänger legt die Aufgabe selbst an → **keine** systemseitige Zuweisung von
  Personendaten (BetrVG-/DSGVO-schonend). Empfohlen, solange die Betriebsvereinbarung aussteht.

---

## Minimale Graph-Scopes (NUR dokumentiert — Admin-Consent = User/Azure-Aktion)

Aktuell angeforderte Scopes (`addin/src/auth.ts`, `LOGIN_SCOPES`): `User.Read`, `Tasks.ReadWrite`,
`openid`, `profile`, `email`, `offline_access`.

Für die Planner-Variante **zusätzlich nötig** (delegiert, Least-Privilege):

| Scope | Wofür | Admin-Consent |
|---|---|---|
| `Tasks.ReadWrite` | Planner-Task anlegen + `assignments` (bereits vorhanden; deckt Planner mit ab) | vorhanden |
| `GroupMember.Read.All` | Gruppen-/Team-**Mitglieder lesen** für die manuelle Empfängerwahl | **ja** (Admin) |
| `Group.Read.All` | Alternativ/zusätzlich: Gruppen + `/groups/{id}/planner/plans` lesen | **ja** (Admin) |

- **Keine** Änderung an Entra-Apps/preAuth/Redirects durch diese Arbeit. Neue Scopes sind hier nur
  **dokumentiert**; das Anfordern in `auth.ts` + Admin-Consent ist bewusst **Koordinator-/User-/Azure-Aktion**
  (siehe `docs/Entra-App-Setup.md` für den Registrierungs-Prozess).
- Die Mail-Weiterleitungs-Variante braucht **keine** zusätzlichen Graph-Scopes (nutzt Office.js Mailbox).

---

## Offene Punkte → Koordinator-Merge / User- bzw. Azure-Aktion / Compliance-gated

1. **`addin/src/taskpane.ts`-Verdrahtung (Koordinator-Merge, geteilte/Hot-File):** UI-Abschnitt
   „Zuweisen" analog zum CRM-Flow — Empfänger-/Plan-Dropdown (`assignRender`), Bestätigungs-Button,
   Aufruf **ausschließlich** über `assignGate.create(...) → createAssignedPlannerTask`. Der Proof
   (`5c`) erzwingt: *falls* `taskpane.ts` `createAssignedPlannerTask` nutzt, dann nur hinter
   `assignGate.create`. Bewusst **nicht** selbst verdrahtet, um Konflikt mit dem parallelen
   Auto-Kategorisierungs-Agenten in derselben Datei zu vermeiden.
2. **Scope-Erweiterung + Admin-Consent** (`auth.ts` + Entra) — User/Azure-Aktion (s. o.).
3. **Scharfer Live-Lauf** gegen **Test-Tenant / synthetische Testnutzer**: eine reale zugewiesene
   Planner-Task nach manueller Empfängerwahl + Bestätigung. Braucht echtes Graph-Token + neue Scopes
   → **nicht** gemockt/erfunden; als User-Verifikationsschritt dokumentiert. Lokal ist der Anlage-Pfad
   inkl. Gate mit Unit-Proofs nachgewiesen (DoD-Fallback erfüllt).
4. **BetrVG §87-Zustimmung/Betriebsvereinbarung** + **DSGVO-Rechtsgrundlage/AVV** — Voraussetzung
   für Produktiv-Rollout (primärer Gate-Punkt oben).

**Kein Deploy/Upload, keine Entra-Änderung, keine Aufhebung der Synthetik-Sperre durch diese Arbeit.**
