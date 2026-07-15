# Technisch-organisatorische Maßnahmen (TOM) nach Art. 32 DSGVO — EmailAssistant Outlook-Add-in — ENTWURF

**Stand: 2026-07-15 · Version: 0.1 (Entwurf) · Rechtsgrundlage: Art. 32 DSGVO · Anlage 2 zum AVV**

> ⚠️ **Dies ist ein technisch fundierter ENTWURF, KEINE fertige TOM-Erklärung und KEINE Rechtsberatung.**
> Er beschreibt die vom **Anbieter** (EmailAssistant = Auftragsverarbeiter) für die Software-/Hosting-Ebene
> **bereits umgesetzten** Maßnahmen. **Organisatorische, betriebs- und standortbezogene Maßnahmen des
> Verantwortlichen bzw. des Anbieter-Betriebs** (z. B. Zutrittskontrolle Büro, Mitarbeiterverpflichtung,
> Pen-Test, Löschfristen) sind mit `[AUSZUFÜLLEN]` markiert und durch den Verantwortlichen zusammen mit
> seinem/seiner DSB/Justiziar/in zu finalisieren.
>
> **Bezug (nicht dupliziert, sondern referenziert):**
> - Auftragsverarbeitungsvertrag (Hauptdokument, Anlage 2 = diese TOM): `docs/AVV-Vorlage.md` Ziffer 6
> - Technischer Datenfluss + TOM-Quelle (IaC): `infra/Datenfluss-AVV.md` §4/§5
> - Datenschutz-Folgenabschätzung (Risiken/Maßnahmen): `docs/DSFA-Entwurf.md` §4
> - Verbindliche Produkt-Invarianten: `CLAUDE.md` · Offene Punkte: `docs/Pilot-Restliste.md`

**Legende Umsetzungsstatus:** ✅ umgesetzt (technisch, überwiegend nachgewiesen) · ◻️ `[AUSZUFÜLLEN]`
(organisatorisch/kundenspezifisch offen)

---

## 1. Vertraulichkeit (Art. 32 Abs. 1 lit. b)

### 1.1 Zutrittskontrolle (physischer Zugang zu Anlagen)
- ✅ **Rechenzentrums-Ebene:** Alle produktiven Ressourcen laufen in **Microsoft-Azure-Rechenzentren,
  Region Germany West Central (EU)**. Physische Zutrittskontrolle wird durch Microsoft als
  Unterauftragsverarbeiter nach dessen zertifizierten RZ-Sicherheitsmaßnahmen (ISO 27001 u. a.)
  gewährleistet. `[AUSZUFÜLLEN: konkrete Microsoft-Zertifikate/Prüfberichte beilegen]`
- ◻️ **Büro/Arbeitsplätze des Anbieters** (Entwicklung/Betrieb): Zutrittskontrolle zu Geschäftsräumen,
  Clean-Desk, Sperrbildschirm, Besucherregelung `[AUSZUFÜLLEN]`.
- ◻️ **Arbeitsplätze des Verantwortlichen** (Endnutzer): in dessen Verantwortung `[AUSZUFÜLLEN]`.

### 1.2 Zugangskontrolle (Schutz vor unbefugter Systemnutzung)
- ✅ **Authentifizierung Nutzer → Add-in/Backend:** Microsoft Entra ID (SSO/NAA + MSAL-Dialog-Fallback);
  jeder Backend-Aufruf trägt ein **Entra-Token** (Audience = Backend-App), das server-seitig auf
  Issuer/Audience/Signatur validiert wird (`infra/Datenfluss-AVV.md` §1).
- ✅ **Transportverschlüsselung erzwungen:** `httpsOnly: true`, `minTlsVersion: 1.2`, FTPS deaktiviert
  (TLS 1.2+).
- ✅ **Dienst-zu-Dienst-Authentifizierung ohne Schlüssel:** **Managed Identity**
  (`DefaultAzureCredential`) statt geteilter Schlüssel; Storage mit `allowSharedKeyAccess: false`
  (keyless), Identity-based `AzureWebJobsStorage` + Deployment.
- ✅ **Tokens/Secrets werden nie geloggt** (siehe §1.4 und §6).
- ◻️ **MFA/Conditional Access** für Betriebs-/Admin-Zugänge des Anbieters `[AUSZUFÜLLEN: Policy]`.

### 1.3 Zugriffskontrolle (Berechtigungen, Need-to-know)
- ✅ **Least-Privilege Managed Identity:** Die Function-Identity hat nur „Key Vault Secrets User" (lesen)
  und „Storage Blob Data Owner"; Setzen/Rotieren von Secrets ist der **getrennten** Rolle „Key Vault
  Secrets Officer" vorbehalten (`infra/Datenfluss-AVV.md` §5, `modules/roles.bicep`).
- ✅ **Key Vault mit RBAC** (kein Access-Policy-Wildwuchs); Secrets ausschließlich im Key Vault, nie im
  Repo/Klartext.
- ✅ **LLM-Zugriff EU-gebunden:** Auth zur Foundry-Ressource per Entra-Bearer-Token (Managed Identity →
  Foundry-Rolle) bzw. alternativ Key-Vault-Referenz; kein Klartext-Schlüssel (`infra/Datenfluss-AVV.md` §2a).
- ◻️ **Berechtigungskonzept/Rollenreview** (Anbieter-Personal): dokumentierte Vergabe/Entzug, periodische
  Rezertifizierung `[AUSZUFÜLLEN]`.
- ◻️ **Mitarbeiterverpflichtung auf Vertraulichkeit** (Art. 28 Abs. 3 lit. b / Art. 29) — Nachweis
  `[AUSZUFÜLLEN]`.

### 1.4 Trennungskontrolle / kein Mail-Inhalt in Logs
- ✅ **Datenminimierung im Logging (Kern-TOM):** Es werden **niemals** Betreff, Body, Absender, Entwurf
  oder Token-Inhalte geloggt — **nur Korrelations-ID** (GUID je Request) + Status/Latenz/Fehlerklasse
  (`infra/Datenfluss-AVV.md` §4). App Insights ohne automatische Request-Body-Erfassung.
- ✅ **Transiente Verarbeitung / keine Persistenz:** Mail-Inhalte liegen nur flüchtig im Function-Speicher
  zur Laufzeit vor und werden **nicht gespeichert** (`docs/DSFA-Entwurf.md` §1.6).
- ◻️ **Mandantentrennung im Multi-Tenant-Betrieb** (nach Pilot): logische Trennung der Verantwortlichen-
  Daten `[AUSZUFÜLLEN: bei Produktisierung]`.

---

## 2. Integrität (Art. 32 Abs. 1 lit. b)

### 2.1 Weitergabe-/Übermittlungskontrolle
- ✅ **EU-Datenresidenz durchgängig:** Add-in → Azure Function (GWC) → EU-LLM (Mistral-Large-3, Azure AI
  Foundry, DataZone GWC). Kein US-Transfer im EU-Modus (`AI_PROVIDER=azure_ai_inference`).
- ✅ **US-Fallback (Anthropic) deaktiviert:** Im Pilot EU-only; Aktivierung nur mit SCC + TIA und
  gesonderter Weisung (`docs/AVV-Vorlage.md` §7.3, `infra/Datenfluss-AVV.md` §3). In IaC verankert:
  bis zur Sperre-Aufhebung nur anonymisierte/synthetische Daten.
- ✅ Übermittlung ausschließlich über **TLS 1.2+**.

### 2.2 Eingabe-/Verarbeitungskontrolle (Nachvollziehbarkeit)
- ✅ **Freigabe-/Audit-Protokoll (hash-only):** Freigabeentscheidungen werden **ohne Klartext** (nur Hash)
  protokolliert (`docs/DSFA-Entwurf.md` §1.6; Pilot-Restliste T3 — Persistenz umgesetzt).
- ✅ **No-Auto-Send / Vier-Augen technisch erzwungen:** Der einzige Office-Schreibpfad läuft über das
  Freigabe-Gate; `displayReplyForm` **öffnet** nur einen Entwurf, sendet nie; es existiert **kein
  Sende-API** im Add-in (guard-verifiziert). Ebenso **No-Auto-Create/No-Auto-Assign** bei Aufgaben.
- ✅ **KI-Kennzeichnung (EU AI Act, Art. 50):** KI-generierte Entwürfe/Aufgaben sind als KI markiert
  (`ki_generiert: true`), damit menschliche Prüfer Herkunft und Verantwortung erkennen.

### 2.3 Richtigkeit der KI-Ausgabe (Grounding-Guardrails)
- ✅ **Gehärtete Grounding-Guardrails:** Keine Zeit-/Preisangaben außerhalb der Wissensbasis, Hedging
  verbatim, keine unbedingten Garantiezusagen. Menschliches Qualitäts-Scoring vom 2026-07-15:
  **0/10 Hard-Gate-Verstöße** (Qualitätsgate bestanden; Nachweis `tests/spike_b/AB-RESULT-TEMPLATE.md`,
  `docs/DSFA-Entwurf.md` R3).

---

## 3. Verfügbarkeit und Belastbarkeit (Art. 32 Abs. 1 lit. b und c)

- ✅ **Managed-Cloud-Plattform:** Betrieb auf Azure (GWC) mit den Verfügbarkeits-/Redundanzmaßnahmen der
  Plattform (Storage-Redundanz, Plattform-Backups der genutzten Dienste). `[AUSZUFÜLLEN: konkrete
  SLA-/Redundanzstufe je Ressource bestätigen]`
- ✅ **Key Vault Soft-Delete (90 Tage) + Purge-Protection:** Schutz vor versehentlichem/böswilligem
  Löschen von Secrets (`infra/Datenfluss-AVV.md` §5).
- ✅ **Resilienz gegen Lastspitzen/Throttling:** 429-/Timeout-Mapping für den EU-SDK-Pfad; Webhook-202
  über Storage-Queue entkoppelt (kein Graph-Timeout/Retry-Sturm) (`docs/Pilot-Restliste.md` C, T9a).
- ✅ **Geringe Angriffs-/Datenoberfläche:** `/docs` + `/openapi.json` in Azure abgeschaltet; keine
  Persistenz von Mail-Inhalten.
- ◻️ **Backup-/Restore-Konzept + Wiederanlauf (RTO/RPO)** für die persistierten App-Daten (Schreibstil-
  Profil, Audit-Hashes) formal festlegen und testen `[AUSZUFÜLLEN]`.
- ◻️ **Notfall-/BCM-Plan** (Incident-Response-Runbook, Eskalation) `[AUSZUFÜLLEN]`.

---

## 4. Verfahren zur regelmäßigen Überprüfung, Bewertung und Evaluierung (Art. 32 Abs. 1 lit. d)

- ✅ **Infrastructure-as-Code (Bicep):** TOMs sind in IaC verankert und damit reproduzierbar/prüfbar
  (TLS, keyless Storage, RBAC, Retention). IaC-Drift-Kontrolle als Prozess (`docs/Pilot-Restliste.md` T7).
- ✅ **Funktionaler Nachweis statt „Build grün":** Projekt-Arbeitsregel — Freigabe erst nach funktionalem
  Proof (`CLAUDE.md`); Guard-Reviews prüfen Invarianten (No-Auto-Send).
- ✅ **DSFA als lebendes Dokument:** Review bei jeder wesentlichen Änderung (`docs/DSFA-Entwurf.md` §6).
- ◻️ **Externer Pen-Test / Sicherheitsreview** vor Produktivbetrieb (Go/No-Go Phase-4-Gate) —
  offen (`docs/Pilot-Restliste.md` E7, `docs/DSFA-Entwurf.md` §4) `[AUSZUFÜLLEN: Datum/Anbieter/Ergebnis]`.
- ◻️ **Key Vault Public-Network-Härtung** (Netzwerkrestriktion) — offener Pre-Pilot-Punkt
  (`docs/Pilot-Restliste.md` T6) `[AUSZUFÜLLEN: umsetzen/bestätigen]`.
- ◻️ **Regelmäßige TOM-/Berechtigungs-Rezertifizierung** und Datenschutz-Schulungen `[AUSZUFÜLLEN: Turnus]`.

---

## 5. Pseudonymisierung und Verschlüsselung (Art. 32 Abs. 1 lit. a)

- ✅ **Verschlüsselung in Transit:** TLS 1.2+ durchgängig (`httpsOnly`, `minTlsVersion: 1.2`).
- ✅ **Verschlüsselung at Rest:** Azure-Default-Serverseiten-Verschlüsselung für Storage, Key Vault und
  Log Analytics (`infra/Datenfluss-AVV.md` §5).
- ✅ **Client-seitige Anonymisierung der Schreibstil-Analyse:** Adressen/Namen/Telefonnummern werden
  **vor Versand im Client** durch Platzhalter ersetzt (`styleAnalysis.ts`); das gespeicherte Stil-Profil
  ist anonymisiert (`docs/DSFA-Entwurf.md` §2.2).
- ✅ **Pseudonymisierung im Audit:** Freigabe-/Audit-Protokoll **hash-only** (kein Klartext).
- ◻️ **Schlüsselmanagement-Konzept** (Rotationsfristen, Verantwortlichkeiten) formal dokumentieren
  `[AUSZUFÜLLEN]` (Key Vault + getrennte Officer-Rolle sind technisch vorhanden).

---

## 6. Datenminimierung (Art. 5 Abs. 1 lit. c i. V. m. Art. 32)

- ✅ **Je Verarbeitungsschritt nur nötige Daten** (interaktiv A–C: i. d. R. genau eine geöffnete Mail;
  keine Verarbeitung des gesamten Postfachs im Pilot).
- ✅ **Kein Mail-Inhalt in Logs** (nur Korrelations-ID) — siehe §1.4.
- ✅ **Log-Retention 30 Tage** (parametrisiert in `modules/monitoring.bicep`).
- ✅ **Least-Privilege-Scopes** (Graph/Entra): nur die je Funktion erforderlichen Berechtigungen.
- ✅ **Server-seitige Auto-Verarbeitung default AUS + gated** (Schritte D–F), um systematische
  Postfach-Verarbeitung erst nach eigener DSFA-Ergänzung zuzulassen (`docs/DSFA-Entwurf.md` §1.4, R8).
- ◻️ **Löschkonzept mit konkreten Fristen** je Datenart (Schreibstil-Profil, Audit-Hashes) durch den
  Verantwortlichen (`docs/AVV-Vorlage.md` §11, `docs/DSFA-Entwurf.md` §1.6) `[AUSZUFÜLLEN]`.

---

## 7. Zusammenfassende TOM-Matrix (Schnellübersicht)

| Schutzziel | Maßnahme (Kern) | Status |
|---|---|---|
| Vertraulichkeit — Zutritt | Azure-RZ GWC (Microsoft-zertifiziert); Büro | ✅ RZ / ◻️ Büro |
| Vertraulichkeit — Zugang | Entra-SSO, Token-Validierung, TLS 1.2+, keyless/Managed Identity | ✅ |
| Vertraulichkeit — Zugriff | Key Vault RBAC, Least-Privilege, getrennte Officer-Rolle | ✅ (◻️ Rollenreview) |
| Vertraulichkeit — Trennung | kein Inhalt in Logs, keine Persistenz von Mails | ✅ |
| Integrität — Übermittlung | EU-Residenz GWC, US-Fallback aus, TLS 1.2+ | ✅ |
| Integrität — Eingabe | hash-only-Audit, No-Auto-Send erzwungen, KI-Kennzeichnung | ✅ |
| Verfügbarkeit/Belastbarkeit | Azure-Plattform, Soft-Delete/Purge-Protection, Queue-Entkopplung | ✅ (◻️ BCM/Backup-Test) |
| Überprüfung | IaC, funktionaler Proof, DSFA-Review | ✅ (◻️ Pen-Test, KV-Netz) |
| Pseudonymisierung/Verschlüsselung | TLS, at-Rest, Client-Anonymisierung, hash-only | ✅ (◻️ Key-Mgmt-Konzept) |
| Datenminimierung | nur nötige Daten, 30-T-Retention, gated D–F | ✅ (◻️ Löschfristen) |

---

**Review-Turnus:** Diese TOM-Anlage bei jeder wesentlichen Änderung der Architektur/Hosting-Konfiguration
aktualisieren (Provider-/Regions-Wechsel, Scharfschalten D/E/F, neuer Subverarbeiter) und mit
`docs/AVV-Vorlage.md`, `docs/DSFA-Entwurf.md` sowie `infra/Datenfluss-AVV.md` konsistent halten.
Nächste Prüfung: `[Datum]`.
