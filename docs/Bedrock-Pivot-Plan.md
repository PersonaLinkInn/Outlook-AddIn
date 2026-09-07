# ⛔ EINGEMOTTET — Bedrock-Pivot-Plan (nicht als Fahrplan lesen)

> **Der Pivot wurde am 2026-09-05 gestoppt.** Grund: Der Kunde hat **kein eigenes
> AWS-Konto** → „Betriebsmodell A" trägt nicht, und damit ist die einzige tragende
> Begründung dieses Plans entfallen. Übrig geblieben wäre ein reiner Modellwechsel
> (Mistral → Claude), für den es keinen Beleg gibt — die EU-Engine hat das
> menschliche Qualitäts-Gate mit 59,6/60 bestanden.
>
> **Maßgeblich ist wieder `CLAUDE.md` → „Ziel-Architektur":** Add-In → Azure
> Function (GWC) → Mistral-Large-3 (Foundry, GWC). **Es wird keine Lambda gebaut.**
>
> **Dieses Dokument bleibt vollständig erhalten** — als Akte für den Fall, dass
> Bedrock je zurückkommt. Alle Design-Entscheidungen darin (1–4 + Backend-Topologie)
> waren getroffen und sind sauber begründet; sie wären bei einer Reaktivierung der
> Ausgangspunkt. Die **Backend-Topologie-Entscheidung ist mit dem Stopp hinfällig**
> (sie war mit Betriebsmodell A begründet).
>
> Was aus dem Pivot **im Code bleibt** (inaktiv, getestet, rückwärtskompatibel):
> der `bedrock`-Provider mit `eu.`-Guard, der Zwei-Modell-Split
> (`BEDROCK_MODEL_ID_FAST`) und das Prompt-Caching (`BEDROCK_PROMPT_CACHE`,
> default AUS). Der EU-Guard und `tests/test_eu_model_prefix.py` laufen weiterhin
> scharf mit, damit eine Reaktivierung nicht an der EU-Zusage vorbeigeht.

---

## Historische Fassung (Stand 2026-08-28)

Grundlage: Projekt-CLAUDE.md (Parallel-Session), „Betriebsmodell A".
Dieses Dokument hielt fest, **wie** die (Interim-)Bedrock-Anbindung auf die damals
verbindliche Ziel-Architektur umgestellt werden sollte.

## Warum ein Pivot nötig ist
Die aktuelle Anbindung ruft Bedrock aus dem **Backend** heraus mit einem
**Bedrock-API-Key** (Bearer-Token). Der Ablaufplan legt als **feste Entscheidung**
das Gegenteil fest:
- **Keine Zugangsschlüssel in der Software.** Berechtigung ausschließlich über eine
  **IAM-Rolle**; „es existiert kein Schlüssel, der ausgeliefert werden müsste".
- Datenweg: **Outlook-Add-In → Lambda im AWS-Konto DES KUNDEN (eu-central-1) →
  Bedrock (eu-central-1)**. Das Add-In ruft Bedrock **nie** direkt.
- **Betriebsmodell A:** Jeder Kunde hält sein eigenes AWS-Konto; PersonaLink richtet
  ein, betreibt nicht → für den KI-Teil **nicht Auftragsverarbeiter**.

Der API-Key-Pfad ist damit **Interim** (Dev/Verifikation), nicht der Zielzustand.

## Was heute schon ausgerichtet ist (topologie-unabhängig)
- **EU-Modelle als harte Regel:** Runtime-Guard in `engine/llm.py::call_bedrock`
  (nur `eu.`-Präfix, fail-closed, kein Opt-in) **plus** Scan-Test
  `tests/test_eu_model_prefix.py` (keine `global.`/`us.`/region-lose ID in Code/Config).
- **Korrekte Modell-IDs** in Beispielen/Doku: `eu.anthropic.claude-sonnet-5`
  (Entwürfe), `eu.anthropic.claude-haiku-4-5-20251001-v1:0` (Vorstufen).
- **Interim klar markiert** in Code/Doku (`call_bedrock`-Header, Bedrock-Provider.md).
- Bereits vorher vorhanden und weiter gültig: kein PII-Logging, keine Persistenz von
  Mailinhalt, 4-Augen-Freigabe, EU-Region-Guard, Prompt-Injection-Fencing.

## Was beim Pivot überlebt vs. sich ändert
| Baustein | Überlebt? |
|---|---|
| Prompt-Aufbau, Injection-Fencing, Guardrails, Response-Parsing | ✅ unverändert übernehmbar |
| `eu.`-Regel + Modell-IDs + „nur Messages, keine Files/Batch" | ✅ gelten in der Lambda genauso |
| **Auth: API-Key (Bearer)** | ❌ → **IAM-Rolle** (boto3-Default-Credential-Chain, kein Key) |
| **Ort des Bedrock-Calls: Backend (Azure Function)** | ❌ → **Lambda im Kundenkonto** |
| Provider `call_bedrock` (urllib + Bearer) | 🔁 wird in der Lambda zu `boto3.client("bedrock-runtime").converse(...)` (IAM) ODER SigV4-`urllib`; der Key entfällt |

## Design-Entscheidungen
### ✅ 1. Converse vs. InvokeModel/Messages — ENTSCHIEDEN 2026-09-05 (User): **Converse bleibt.**
Der Konflikt war ein **Wortlaut-Problem, kein Compliance-Problem**. CLAUDE.md Regel 7
(„nur die Bedrock-**Messages**-Schnittstelle") war als Abgrenzung gegen die
**speichernden** APIs gemeint — Files API, Batch (schreibt nach S3), Code-Ausführung —,
nicht als Wahl zwischen den beiden zustandslosen Laufzeitaufrufen. Der Interim-Pfad
`engine/llm.py::call_bedrock` nutzt Converse und stand dadurch scheinbar gegen die Regel.

**Begründung für Converse:**
- Beide Wege sind für die EU-Zusage **gleichwertig**: zustandslos, kein Artefakt,
  identische Datenresidenz (Regions-/Inferenzprofil-Guard greift unverändert), beide
  können Prompt-Caching. Ein Wechsel bringt für die vertragliche Zusage **null**.
- Converse ist **modellagnostisch** (Claude/Mistral/… auf EIN Format) — das hält den
  Provider hinter `llm_complete` austauschbar, was schon beim Mistral↔Bedrock-Wechsel
  der praktische Vorteil war.
- Converse trennt `system` als **eigenes Feld** vom User-Turn — das stützt die
  Prompt-Injection-Härtung (System vs. unvertrauenswürdiger Mailinhalt bleiben
  getrennte Kanäle) und ist der saubere Platz für den Cache-Punkt.
- Der Code läuft und ist getestet (`tests/test_engine_llm.py` ab Z. 222 prüft
  Converse-Body, System-Trennung, Endpunkt-URL). Ein Umbau wäre Wegwerf-Arbeit.

**Umgesetzt:** CLAUDE.md Regel 7 neu gefasst — erlaubt sind `Converse` **und**
`InvokeModel`; verboten bleiben Files API, Batch, Code-Ausführung. Zusätzlich dort
geklärt, dass **Prompt-Caching nur den statischen System-/Wissensbasis-Block** umfassen
darf (Cache-Punkt **vor** dem Mail-Inhalt, Mailinhalt nie im Cache) — sonst hätte die
präzisierte Regel 7 die geplante Entscheidung 3 verboten und Regel 1 („keine Caches")
widersprochen. **Für die Lambda gilt dasselbe:** `boto3` …`.converse(...)` bzw.
SigV4-`urllib`, nur der Key entfällt.

### ✅ Backend-Topologie unter der Ziel-Architektur — ENTSCHIEDEN 2026-09-05 (User)
Die von `CLAUDE.md` („Stand & Übergang") offengelassene Frage — *was wird aus dem
Azure-Backend (Graph/CRM-Orchestrierung)?* — ist entschieden: **Betriebsmodell A gilt;
das Azure-Backend wird aus dem Mailinhalts-Pfad herausgenommen.** Aufteilung:

1. **Mailinhalt geht ausschließlich `Add-In → Kunden-Lambda → Bedrock`** — alle vier
   Inferenz-Pfade (draft/summary/categorize/tasks). **Kein Mailinhalt berührt jemals
   PersonaLink-Infrastruktur.** Das ist der juristische Kern von A und nur dann wahr,
   wenn kein PersonaLink-Backend dazwischenhängt.
2. **Ausdrücklich NICHT `Add-In → Azure → Lambda`.** Diese Variante wäre betrieblich
   bequemer, macht PersonaLink aber wieder zum **Auftragsverarbeiter für Mailinhalte**
   — sie kassiert den einzigen Vorteil von A und widerspricht dem Datenweg in
   `CLAUDE.md`.
3. **Graph/CRM bleibt client-seitig** im Add-In (To-Do-/Planner-Anlage läuft bereits so).
   Dafür wird kein Backend benötigt.
4. **Wissensbasis wandert ins Kundenkonto** (mit dem Lambda-Bundle) — sonst hinge der
   Lambda-Call an einer PersonaLink-Abhängigkeit.
5. **Settings-Store** (`stil_profil`, `signatur`, keyed per OID) bleibt vorerst im
   Azure-Backend und ist damit dessen verbleibende Daseinsberechtigung: kleiner,
   gut begründbarer Umfang personenbezogener Daten **mit AVV**, nicht blockierend,
   später ebenfalls ins Kundenkonto verschiebbar.

**Konsequenz (bewusst in Kauf genommen):** Die **server-seitige Auto-Kategorisierung**
(Webhook `POST /notifications`, Storage-Queue, `notifications_worker`) passt **nicht** zu
Betriebsmodell A — sie zieht Mailinhalte durch PersonaLinks Azure-Backend. Sie ist
default-AUS und DSFA-gegated, kostet heute also nichts. **Entscheidung: parken**, nicht
umbauen; unter A müsste sie später ins Kundenkonto wandern.

**🔴 GEKLÄRT 2026-09-05 (User): Es gibt KEIN eigenes AWS-Konto beim Kunden.**
Damit **trägt Betriebsmodell A nicht** — und mit ihm fällt die gesamte tragende
Begründung dieses Pivots:
- Ohne Kundenkonto ist PersonaLink für den KI-Teil **doch Auftragsverarbeiter**.
  Der einzige echte Vorteil von A (nicht Auftragsverarbeiter, kein AVV für die
  Inferenz) ist weg — AVV mit dem Kunden + AWS als Subverarbeiter werden fällig.
- Die oben entschiedene Backend-Topologie („Azure raus aus dem Mailinhalts-Pfad")
  war **mit A begründet**. Fällt A, ist ihre Begründung hinfällig; die
  Entscheidung selbst steht damit zur Neubewertung.
- Entscheidung 4 bliebe technisch gültig, aber das **Tenant-Pinning** kehrt sich
  um: statt „ein Kunde pro Lambda, Issuer fest verdrahtet" bräuchte eine
  PersonaLink-eigene Lambda eine **Mandanten-Allowlist** — deutlich mehr
  Isolationsverantwortung auf PersonaLink-Seite.
- Die Kosten der Inferenz lägen auf **PersonaLinks** Rechnung, nicht auf der des
  Kunden. Die ct/Mail-Rechnung wird damit von einer technischen zu einer
  **Preisfrage**.

**Konsequenz: Dieser Plan ist in seiner jetzigen Form angehalten.** Die
Nachfolge-Entscheidung (Pivot stoppen vs. Lambda im PersonaLink-Konto) ist offen
und steht im SESSION-HANDOFF. **Vor ihr sollte keine Zeile Lambda gebaut werden.**

**Kosten von A (benannt, nicht schöngerechnet):** aufwendigeres Onboarding pro Kunde
(dafür Plan-Schritt 5, IaC-Vorlage); Support/Debugging in fremden AWS-Konten ist mühsam;
das Add-In spricht künftig zwei Endpunkte mit zwei Auth-Mechanismen (→ offene
Entscheidung 4).

### ✅ 2. Zwei-Modell-Split — UMGESETZT 2026-09-05
Entwürfe laufen auf dem starken, die Vorstufen auf dem günstigen Modell.
- `engine/llm.py`: `TIER_DRAFT`/`TIER_FAST`, `_bedrock_model_for_tier()`;
  `llm_complete(..., tier=...)` reicht durch. Neue Einstellung
  `bedrock_model_id_fast` (Env `BEDROCK_MODEL_ID_FAST`).
- Callsites auf `TIER_FAST`: `engine/summary.py`, `engine/categorize.py`,
  `engine/tasks.py`. **Bewusst NICHT** `engine/style.py` — die Stilanalyse zählt
  der Plan nicht zu den Vorstufen, läuft einmalig pro Nutzer (kein Kostenhebel)
  und prägt jeden späteren Entwurf: Qualität vor Ersparnis.
- **Rückwärtskompatibel:** ist kein Vorstufen-Modell konfiguriert, fällt der
  fast-Tier auf `bedrock_model_id` zurück — ein fehlendes Setting bricht nie eine
  Vorstufe.
- **Der `eu.`-Guard prüft das TATSÄCHLICH gewählte Modell**, nicht mehr nur das
  Hauptmodell — ein Nicht-EU-Vorstufenmodell wird fail-closed abgelehnt (Test).
- Nur der Provider `bedrock` kennt Tiers; die übrigen Provider haben genau ein
  Modell und ignorieren den Parameter.

### ✅ 3. Prompt-Caching der Wissensbasis — GEBAUT 2026-09-05, **default AUS**
Converse-`cachePoint` hinter dem statischen System-Block.
- `engine/draft.py`: neuer `_reply_static_prefix()` (Rolle + Guardrails +
  Wissensbasis) — der Cache-Präfix und der echte Prompt stammen aus DERSELBEN
  Quelle. `engine/llm.py::_bedrock_system_blocks()` setzt den cachePoint exakt
  dahinter.
- **Compliance (CLAUDE.md Regel 7/1):** Gecacht wird ausschließlich der statische
  Kopf. Der Mailinhalt steht im User-Turn, liegt damit immer hinter dem
  Cache-Punkt und wird nie gecacht — durch Test abgesichert.
- **Zwei Fälle, in denen bewusst NICHT gecacht wird:** (a) wenn RAG die
  Wissensbasis mailabhängig gefiltert hat (`rag.py` greift ab 6000 Zeichen KB) —
  dann ist der Kopf nicht mehr requestunabhängig und der Cache liefe ins Leere;
  (b) wenn der Präfix unter Bedrocks Cache-Minimum liegt
  (`CACHE_MIN_PREFIX_CHARS`). Zusätzlich defensiv: passt der übergebene Präfix
  nicht zum Prompt, wird gar nicht geschnitten.
- **DEFAULT AUS** (`bedrock_prompt_cache` / `BEDROCK_PROMPT_CACHE`, IaC-Param
  `bedrockPromptCache=false`): Der cachePoint ist gegen keinen echten
  Bedrock-Endpunkt erprobt (Schritt 1 steht aus). Lehnt ein Modell den Block ab,
  bräche sonst JEDER Entwurf. **Nach dem ersten verifizierten Live-Call
  einschalten.**
- **Wirksamkeit noch unbewiesen — ehrlich bleiben:** Die Live-Wissensbasis hat
  ~1850 Zeichen; mit Guardrails liegt der Präfix bei grob 1.000–1.400 Tokens und
  damit nur knapp über dem Cache-Minimum von Claude-Modellen (Haiku liegt höher).
  Die kalkulierten **2,8 → 0,85 ct/Mail sind daher eine Erwartung, keine
  gemessene Zahl.** Zum Nachmessen loggt `call_bedrock` bei aktivem Cache die
  Bedrock-Zähler `cacheReadInputTokens`/`cacheWriteInputTokens` — **nur
  Metadaten**, kein Prompt, kein Mailinhalt (Regel 1 erlaubt Metadaten-Zählung).

### ✅ 4. Add-In-Auth zur Lambda — ENTSCHIEDEN 2026-09-05 (User)
**Token B wiederverwenden · Validierung im API-Gateway-JWT-Authorizer · Tenant
über den Issuer gepinnt.** (Entscheidung dokumentiert; **implementiert wird sie
mit der Lambda**, Plan-Schritt 2/3.)

**a) Welches Token? Das bestehende Token B — kein neues Entra-App/Scope.**
`api://<BACKEND_APP_ID>/access_as_user` (`addin/src/authConfig.ts::BACKEND_SCOPE`).
- Der Add-in-Pfad (NAA/MSAL + Dialog-Fallback) ist gebaut und erprobt.
  Wiederverwendung heißt **kein neuer Admin-Consent pro Kunde** — Admin-Consent
  war in diesem Projekt wiederholt der Blocker (E11 `Mail.Read` steht bis heute
  offen). Die Add-in-Änderung schrumpft damit auf die **Ziel-URL**:
  Konfiguration, keine Auth-Arbeit.
- Die Add-in-Entra-App ist mandantenfähig; ein Registrierungspaar bedient N
  Kunden. Es wandert **kein Entra-Objekt ins Kundenkonto**.
- **Trade-off, offen benannt:** dasselbe Token öffnet dann den Settings-Store
  (Azure) *und* die Inferenz (Lambda). Getrennte Audiences wären
  least-privilege-sauberer, kosten aber je Kunde App-Registrierung +
  Admin-Consent. Bei gleichem Nutzer, gleicher Sitzung und gleichem Add-in ist
  der Gewinn gering. **Umkehrbar:** eine zweite Audience ist später eine
  Konfigurationsänderung, kein Redesign.

**b) Wo wird validiert? Im API Gateway (HTTP API) JWT-Authorizer, nicht in der
Lambda.**
- Ungültige Anfragen fliegen raus, **bevor** Lambda-Compute anfällt — eine
  Kostenbremse gegen Junk-Traffic und damit direkt auf Plan-Schritt 4 einzahlend.
- JWKS-Caching und Krypto liegen bei AWS: wir liefern **keinen eigenen
  JWT-Code** ins Kundenkonto aus.
- Deklarativ im IaC → wird Teil der Ausliefer-Vorlage (Plan-Schritt 5); pro Kunde
  sind es zwei Werte (Issuer + Audience).
- **Fallback**, falls kein API Gateway genutzt wird: Lambda Function URL +
  eigene Prüfung — dann gelten dieselben Regeln, aber wir tragen den Krypto-Code.

**c) Was wird geprüft? Nichts Neues — der bestehende Vertrag.**
Die sechs Pflichtprüfungen aus `graph/Token-Contract.md` Sec. 2.1, wie sie
`backend/auth.py::TokenValidator` heute umsetzt: (1) RS256, `alg:none`/non-RS256
hart ablehnen; (2) Issuer exakt Tenant-`/v2.0`; (3) Audience = Backend-App-ID
oder `api://<id>`; (4) `exp`/`nbf`/`iat` mit ~120 s Leeway; (5) `scp` enthält
`access_as_user`; (6) `ver == 2.0`. Die Lambda **erbt einen erprobten Vertrag**,
statt einen zweiten zu erfinden.

**d) Tenant-Pinning — sicherheitskritisch, folgt aus Prüfung (2).**
Der v2.0-Issuer ist tenant-spezifisch (`https://login.microsoftonline.com/<tid>/v2.0`).
Weil die Add-in-App mandantenfähig ist, MUSS der Authorizer je Kunde auf **dessen**
Tenant-Issuer konfiguriert werden. Ohne dieses Pinning könnte **jeder Tenant, der
der App je zugestimmt hat**, die Lambda dieses Kunden aufrufen — fremde Inferenz
auf seiner AWS-Rechnung und gegen seine Wissensbasis. Im Kundenkonto ist der
Tenant-Issuer daher ein **Pflicht-Deploy-Parameter**, kein Default.

**e) Keine AWS-Credentials im Add-in** (bestätigt, unverändert): Das Add-in sendet
ausschließlich das Bearer-Token über HTTPS, signiert nie SigV4. Die
Bedrock-Berechtigung hängt allein an der IAM-Rolle der Lambda.

**f) CORS gehört zur Entscheidung, nicht in die Fehlersuche danach.**
Das API Gateway muss den Origin des Add-in-Hosts erlauben (heute der EU-Static-
Host, später die PersonaLink-Domain), inklusive Preflight für den
`Authorization`-Header. In diesem Projekt gingen mehrere der vier gestapelten
„Failed to fetch"-Ursachen auf genau diese Naht
(`docs/Fix-Failed-to-fetch-und-Funktionsabnahme.md`) — im Runbook **vorab**
abhaken.

**Beim Bau zu klären (keine Entscheidungen, nur Werte):** Throttling-Limits,
Stage/Custom-Domain, ob API Gateway oder Function URL.

## Offene Design-Entscheidungen
**Keine mehr.** Entscheidungen 1–4 und die Backend-Topologie sind entschieden
(2026-09-05); 2 und 3 sind gebaut, 1 und 4 wirken beim Lambda-Bau.

## Sequenz (nach CLAUDE.md „Als Nächstes")
1. **Bedrock-Testaufruf** gegen `eu.anthropic.claude-sonnet-5` verifizieren
   (Interim-Key ok — nur um Modellzugang/Region zu bestätigen).
2. **Lambda bauen** (eu-central-1, IAM-Rolle mit `bedrock:InvokeModel`/`Converse`,
   kein Key), Bedrock-Call dorthin verlagern. Entscheidungen 1–3 sind erledigt
   (Converse bleibt; Zwei-Modell-Split und Prompt-Caching sind gebaut und wandern
   mit dem Prompt-Aufbau unverändert in die Lambda); offen ist nur noch 4.
3. **Add-In umstellen**: ruft die Lambda (Office-SSO), nicht mehr das Backend/Modell
   direkt. Datenweg Add-In → Lambda → Bedrock. Laut Entscheidung 4 ist das eine
   **URL-Umstellung**, keine Auth-Arbeit: Token B bleibt unverändert.
4. **Prompt-Caching + AWS-Kostenbremse** (Budget/Alarme) einbauen.
5. **Ausliefer-Vorlage** für neue Kundenkonten (IaC: Konto-Setup, Lambda, IAM-Rolle,
   Bedrock-Model-Access, EU-Region — alles im Kundenkonto).
6. **Rechtspaket**: AVV (inkl. AWS als Subverarbeiter, EU-Region), TOM-Anlage,
   DSFA-Zuarbeit, Betriebsvereinbarung; Art. 50 EU AI Act (KI-Kennzeichnung, gilt
   seit 2026-08-02) über die bestehende 4-Augen-Kennzeichnung abgedeckt.

## Aufräumen beim/ nach Pivot
- Interim-API-Key-Pfad (`call_bedrock` Bearer, `resolve_bedrock_key`,
  `AWS_BEARER_TOKEN_BEDROCK`, `BEDROCK_API_KEY_SECRET_NAME`) auf Dev-only
  einschränken oder entfernen, sobald die Lambda steht.
- `docs/Bedrock-Provider.md` auf die schlüssellose Variante umschreiben.

> ~~Hinweis Architektur-Divergenz~~ — **ÜBERHOLT, korrigiert 2026-09-05.** Diese Notiz
> entstand am 2026-08-28 um 11:28. Die Repo-`CLAUDE.md` wurde **danach** (11:35)
> überarbeitet und enthält die Zusammenführung bereits: Abschnitt „Ziel-Architektur
> (**maßgeblich**)" = Lambda im Kundenkonto / Betriebsmodell A, Regel 4 „Der KI-Pfad
> ist schlüssellos (IAM)", Abschnitt „Stand & Übergang (Ist ≠ Ziel)" weist die
> Azure-Function ausdrücklich als **Ist-Stand** aus. Eine zweite `CLAUDE.md` existiert
> im Repo nicht. **Es gibt keine offene Topologie-Frage mehr** — die verbliebene
> Teilfrage (Backend-Rolle) ist unten entschieden.
