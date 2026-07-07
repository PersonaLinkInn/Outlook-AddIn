# ✍️ Schreibstil-Analyse — Stilprofil aus echten Mails erzeugen

**Zweck:** Erzeugt das **Stilprofil**, das im Add-in unter *Einstellungen (⚙) → „Schreibstil der
KI-Antworten"* eingetragen wird. Ab dann formuliert jede KI-Antwort (Erzeugen + Verbessern) im
persönlichen Stil des Nutzers — Fakten kommen weiterhin ausschließlich aus der Wissensbasis,
der Versand bleibt bei der Vier-Augen-Freigabe.

**Herkunft:** Konzept übernommen aus dem Gmail-Guide „E-Mail-Automatisierung mit Claude"
(Stilprofil aus echten Mail-Paaren, Anonymisierung vor Analyse, Entwurf statt Auto-Versand)
und auf dieses Outlook-Add-in übertragen. Technische Umsetzung: `engine/draft.py::_stil_block`
(Formulierungs-Schicht UNTERHALB der Guardrails), `backend/schemas.py::DraftRequest.stil_profil`,
`addin/src/styleProfile.ts` (RoamingSettings-Persistenz).

---

## So gehst du vor

1. **Mail-Paare sammeln:** 20–60 Paare aus den letzten ~30 Tagen — je eine eingegangene Mail
   plus die tatsächlich **selbst gesendete** Antwort darauf. (Outlook: „Gesendete Elemente";
   ohne Connector einfach als Text kopieren.)
2. **⚠️ VOR der Analyse anonymisieren (DSGVO-Pflicht, solange die EU-Gate-Sperre gilt erst recht):**
   Klarnamen → „Kontakt A/B/…", E-Mail-Adressen/Telefonnummern raus, Firmennamen Dritter →
   „Firma X". Eigene Grußformel/Signatur-STRUKTUR darf bleiben (sie IST der Stil).
3. **Prompt unten + anonymisierte Paare** an eine KI deiner Wahl geben (z. B. Claude).
4. Die **kompakte Stil-Zusammenfassung (5–10 Bulletpoints)** aus der Antwort kopieren →
   im Add-in unter Einstellungen → Stilprofil einfügen → **Übernehmen** (max. 4000 Zeichen).

---

## Der Analyse-Prompt (kopieren)

```
Du bist ein Elite Communication Analyst, spezialisiert auf die forensische
Rekonstruktion von individuellem Schreibstil aus realer E-Mail-Korrespondenz.

Ich gebe dir unten anonymisierte E-Mail-Paare aus meinem Outlook-Postfach
(eingegangene Nachricht -> meine tatsaechlich gesendete Antwort). Deine Aufgabe:
Extrahiere aus MEINEN Antworten mein individuelles Antwortmuster — Wortwahl,
Satzbau, Anrede- und Abschlussformeln, Tonalitaet — und baue daraus ein
praezises, wiederverwendbares STILPROFIL.

Regeln:
1. Anonymisierung pruefen (verpflichtend): Findest du trotz Vorab-Anonymisierung
   noch Klarnamen, Adressen, Telefonnummern oder Firmennamen Dritter, ersetze sie
   durch Platzhalter („Kontakt A", „Firma X") und nutze fuer ALLE Analyseschritte
   nur die anonymisierte Fassung. Kein Klarname darf im Output erscheinen.
2. Paarweise Analyse: Ordne jede Antwort ihrer eingehenden Mail zu. Erkenne
   wiederkehrende Muster: Wie eroeffne ich? Wie strukturiere ich den Hauptteil?
   Wie schliesse ich ab? Erfasse Varianten je Kontext (kurze Bestaetigung vs.
   ausfuehrliche Klaerung vs. Absage vs. Terminvorschlag vs. Rueckfrage).
3. Stilprofil extrahieren:
   - Anredeformen (Duzen/Siezen, Namensnutzung, typische Einstiegsfloskeln)
   - Abschlussformeln (Grussformel, Signatur-Stil, Call-to-Action-Muster)
   - Satzlaenge, Formalitaetsgrad, charakteristische Wendungen/Fuellwoerter
   - Umgang mit Rueckfragen, Absagen, Terminvorschlaegen, Small Talk
   - Je Muster 2-3 anonymisierte, wortgetreue Beispielsaetze als Beleg
4. Output:
   a) Kurzer Ueberblick (Anzahl Paare, Zeitspanne, Auffaelligkeiten)
   b) Stilprofil in Abschnitten: Anrede-Muster / Struktur des Antworttextes /
      Abschluss-Muster / Tonalitaet & Wortwahl (mit Beispielsaetzen) /
      Situative Varianten (Zusage / Absage / Rueckfrage / Termin)
   c) **Kompakte Stil-Zusammenfassung in 5-10 Bulletpoints, max. 3500 Zeichen,
      selbsterklaerend ohne den Rest des Dokuments** — geschrieben als direkte
      Formulierungs-Anweisung an einen E-Mail-Assistenten. GENAU dieser Block
      wird in die Add-in-Einstellung uebernommen. KEINE Fakten, Preise, Fristen
      oder Zusagen hineinschreiben — nur Formulierung, Aufbau, Anrede, Abschluss.

Remember: Anonymisierung hat Vorrang vor Vollstaendigkeit. Priorisiere Muster,
die sich ueber mehrere E-Mails wiederholen, gegenueber Einzelfaellen.

=== ANONYMISIERTE E-MAIL-PAARE ===
[hier einfuegen]
```

---

## Wichtige Grenzen (bewusst so gebaut)

- Das Profil **prägt nur die Formulierung**. Fakten/Preise/Fristen im Profil werden von der
  Engine ignoriert (Prompt-Injection-Abwehr, `_stil_block`-Vorrangklausel). Zeitzusagen-,
  Preis- und Dringlichkeits-Guardrails gelten unverändert.
- Gespeichert wird das Profil in den **Postfach-RoamingSettings** (roamt über alle
  Outlook-Clients) + localStorage-Fallback — **kein Mail-Inhalt**, darum anonym pflegen.
- **Automatisierte Analyse direkt aus dem Postfach** (Graph `Mail.Read` auf „Gesendete
  Elemente") ist bewusst NICHT gebaut: neuer delegierter Scope + Admin-Consent + DSGVO-Bewertung
  nötig → Pilot-Restliste T15. Bis dahin läuft die Analyse manuell wie oben.
