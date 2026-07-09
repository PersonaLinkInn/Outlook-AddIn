---
name: officejs-addin
description: Office.js-Muster für das Outlook-Add-in — manifest, Office.context.mailbox.item lesen, displayReplyForm/setAsync schreiben, SSO, Initialisierung. Laden bei Arbeit am Add-in-Frontend.
---

# Office.js (Outlook Add-in) — Projekt-Referenz

## Initialisierung
```js
Office.onReady((info) => {
  if (info.host === Office.HostType.Outlook) { /* UI verdrahten */ }
});
```

## Aktuelle Mail lesen
```js
const item = Office.context.mailbox.item;          // offene Mail im Lesebereich
const subject = item.subject;
item.body.getAsync(Office.CoercionType.Text, (r) => { const body = r.value; /* -> /draft */ });
// Absender: item.from (Lesemodus) bzw. item.sender
```

## Antwort einfügen (nach 4-Augen-Freigabe!)
```js
// Variante A: Antwortformular vorbefüllen — IMMER als ReplyFormData-OBJEKT!
// Die nackte String-Form liess in New Outlook das Fenster teils LEER (2026-07-09).
// Bevorzugt Async (Mailbox 1.9): Fehler-Callback statt stillem Versagen.
const formData = { htmlBody: freigegebenerEntwurfHtml };
if (Office.context.requirements.isSetSupported('Mailbox', '1.9')) {
  item.displayReplyFormAsync(formData, (r) => { /* r.status pruefen */ });
} else {
  item.displayReplyForm(formData);      // Floor 1.1
}
// Variante B: in bestehende Antwort schreiben (Verfassen-Surface)
item.body.setAsync(text, { coercionType: Office.CoercionType.Html }, cb);
```
**Nie** ohne den menschlichen Freigabeschritt senden (siehe Skill `vier-augen-review`).

## SSO (+ Pflicht-Fallback)
```js
const token = await Office.auth.getAccessToken({ allowSignInPrompt: true });
// an Backend senden; Backend validiert (siehe Skill graph-api-reference)
```
SSO/NAA ist **nicht** auf allen Zielclients verfügbar → **MSAL.js-Dialog-Fallback ist Pflicht**, nicht optional.

## Manifest & Ziel-Clients
- **Unified-Manifest (JSON, Microsoft 365).** Ziel-Clients: Web, New Outlook Win, Classic Outlook Win,
  Mac. **Mobile vorerst aus dem Scope.** Classic/Mac werden über das beim Deploy automatisch
  generierte XML-Fallback erreicht → **zentrale Bereitstellung (M365-Admin) ab früh Pflicht**
  (Sideload nur fürs Dev-Testen auf Web/New Outlook).
- Task-Pane-Button im Lesen-/Verfassen-Surface; Button „KI-Antwort". Berechtigungen minimal halten.
- **Defensiv gegen Requirement Sets:** `Office.context.requirements.isSetSupported('Mailbox','1.x')`
  prüfen; Feature-Untergrenze = schwächster Zielclient (Mac). Toolchain: Agents/Teams Toolkit (VS Code).

## Hinweise
- KI-Entwürfe im UI **als KI gekennzeichnet** anzeigen (EU AI Act).
- Add-in muss nach jeder Scheibe sideload-bar & lauffähig bleiben.
