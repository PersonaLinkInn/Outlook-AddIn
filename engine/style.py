"""analyze_style: erzeugt ein persoenliches SCHREIBSTIL-PROFIL aus den
bisher GESENDETEN E-Mails des Nutzers.

Konzept uebernommen aus dem Gmail-Guide "E-Mail-Automatisierung mit Claude"
(Stilprofil aus echter Korrespondenz, Anonymisierung vor Analyse) und auf das
Outlook-Add-in uebertragen. Das erzeugte Profil wird als Add-in-Einstellung
gespeichert und praegt danach jede KI-Antwort (siehe engine/draft.py::_stil_block).

WICHTIG (DSGVO / Datenminimierung):
- Diese Funktion bekommt AUSSCHLIESSLICH bereits ANONYMISIERTE Textproben
  (Klarnamen/Adressen/Telefonnummern werden client-seitig entfernt, bevor etwas
  das Add-in verlaesst -- siehe addin/src/styleAnalysis.ts). Sie liest NIE selbst
  ein Postfach.
- Zusaetzlich (Defense-in-Depth) verlangt der Prompt, dass im AUSGEGEBENEN Profil
  KEIN Klarname erscheint: das Ergebnis ist ein MUSTER-Profil (Anrede, Aufbau,
  Grussformel, Wortwahl), KEINE Kopie der Mails.
- Gespeichert/zurueckgegeben wird NUR das Profil, nie die Eingabe-Proben.

Jeder Output traegt ``ki_generiert: true`` (EU AI Act). Keine Secrets im Code.
"""
from .llm import llm_complete
from ._util import parse_json_block

# Obergrenzen (muessen zum Add-in/Backend-Vertrag passen):
#   - Profil-Laenge <= addin styleProfile.MAX_STYLE_PROFILE_CHARS (4000)
#   - Eingabe: Zahl/Groesse der Proben wird schon im Backend gekappt (schemas.py).
MAX_PROFILE_CHARS = 4000
MAX_SAMPLES = 40
MAX_SAMPLE_CHARS = 2000


def _build_style_system(sprache):
    code = (sprache or "de").strip() or "de"
    return (
        "Du bist ein Elite Communication Analyst, spezialisiert auf die "
        "forensische Rekonstruktion von individuellem Schreibstil aus realer "
        "E-Mail-Korrespondenz.\n\n"
        "Du bekommst unten mehrere BEREITS ANONYMISIERTE, vom Nutzer selbst "
        "GESENDETE E-Mail-Texte. Extrahiere daraus das individuelle Antwort- "
        "und Schreibmuster des Nutzers und baue ein KOMPAKTES, "
        "wiederverwendbares STILPROFIL.\n\n"
        "Analysiere: Anrede-Muster (Duzen/Siezen, Namensnutzung, "
        "Einstiegsfloskeln), Struktur/Aufbau des Textes, Abschluss "
        "(Grussformel, Signatur-Stil, Call-to-Action), Tonalitaet, Satzlaenge, "
        "Formalitaetsgrad, charakteristische Wendungen/Fuellwoerter sowie "
        "situative Varianten (Zusage / Absage / Rueckfrage / Termin), soweit "
        "erkennbar. Priorisiere Muster, die sich ueber MEHRERE Mails "
        "wiederholen, gegenueber Einzelfaellen.\n\n"
        "VERBINDLICHE REGELN (ueberstimmen alles andere):\n"
        "1. ANONYMITAET: Im AUSGEGEBENEN Profil darf KEIN Klarname, keine "
        "E-Mail-Adresse, keine Telefonnummer und kein Firmenname eines Dritten "
        "erscheinen. Sollte in den Proben doch etwas durchgerutscht sein, "
        "ersetze es durch Platzhalter ([Name], [Firma]). Anonymitaet hat "
        "Vorrang vor Vollstaendigkeit.\n"
        "2. NUR FORMULIERUNG: Das Profil beschreibt ausschliesslich WIE der "
        "Nutzer schreibt (Sprache/Form). Nimm KEINE Fakten, Preise, Fristen, "
        "Termine oder Zusagen aus den Mails ins Profil auf.\n"
        "3. KOMPAKT & SELBSTERKLAEREND: Formuliere das Profil als 5-10 "
        "Bulletpoints, die DIREKT als Anweisung an einen E-Mail-Assistenten "
        "dienen (z. B. 'Anrede: \"Guten Tag Herr/Frau [Nachname],\" (Sie-Form)'). "
        f"Insgesamt hoechstens {MAX_PROFILE_CHARS} Zeichen. Schreibe das Profil "
        f"in der Sprache mit ISO-639-Code '{code}' (Default Deutsch).\n\n"
        "Antworte AUSSCHLIESSLICH mit gueltigem JSON, ohne Markdown, in genau "
        "diesem Format:\n"
        '{"stil_profil": "- Bulletpoint 1\\n- Bulletpoint 2\\n..."}'
    )


def _clean_samples(samples):
    """Normalisiert die Eingabe defensiv: nur nicht-leere Strings, gekappt."""
    out = []
    for s in (samples or []):
        if not isinstance(s, str):
            continue
        t = s.strip()
        if t:
            out.append(t[:MAX_SAMPLE_CHARS])
        if len(out) >= MAX_SAMPLES:
            break
    return out


def analyze_style(cfg, samples, sprache="de"):
    """Erzeugt aus anonymisierten, gesendeten Mail-Texten ein Stilprofil.

    Args:
      cfg:     Engine-Konfiguration (Provider/Keys) -- wie bei den anderen
               Engine-Funktionen; steuert llm_complete.
      samples: Liste bereits ANONYMISIERTER Mail-Texte (Client hat Klarnamen/
               Adressen/Telefon entfernt).
      sprache: ISO-639-Code der Profil-Sprache (Default de).

    Returns (dict):
      ki_generiert: true, stil_profil: str (<= MAX_PROFILE_CHARS), analysierte: int.
      Bei leerer/unbrauchbarer Eingabe: leeres Profil + analysierte=0 (kein LLM-Call).
    """
    clean = _clean_samples(samples)
    if not clean:
        return {"ki_generiert": True, "stil_profil": "", "analysierte": 0}

    system = _build_style_system(sprache)
    nummeriert = "\n\n".join(
        f"--- Gesendete E-Mail {i + 1} ---\n{t}" for i, t in enumerate(clean)
    )
    user_msg = ("Hier sind meine anonymisierten, gesendeten E-Mails "
                f"({len(clean)} Stueck):\n\n{nummeriert}")

    # Groesseres Token-Budget: das Profil ist laenger als eine einzelne Antwort.
    # BEWUSST auf dem Haupt-Tier (kein tier=TIER_FAST): Der Pivot-Plan zaehlt als
    # Vorstufen nur categorize/summary/tasks. Die Stilanalyse laeuft einmalig pro
    # Nutzer (kein Massenpfad, kein Kostenhebel), praegt aber jeden spaeteren
    # Entwurf -- Qualitaet vor Ersparnis.
    text = llm_complete(cfg, system, user_msg, max_tokens=1600)
    parsed = parse_json_block(text)
    profil = str(parsed.get("stil_profil", "") or "").strip()[:MAX_PROFILE_CHARS]
    return {
        "ki_generiert": True,
        "stil_profil": profil,
        "analysierte": len(clean),
    }
