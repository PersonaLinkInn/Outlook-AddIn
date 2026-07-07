/**
 * styleProfile.ts -- Schreibstil-Profil des Nutzers fuer die KI-Antwort-Erzeugung.
 *
 * Konzept (uebernommen aus dem Gmail-Guide "E-Mail-Automatisierung mit Claude",
 * uebertragen auf das Outlook-Add-in): EIN dauerhaft gespeichertes STILPROFIL
 * (Anrede-Muster, Aufbau des Antworttextes, Abschluss/Grussformel/Signatur,
 * Tonalitaet & Wortwahl, situative Varianten) wird bei JEDER /draft-Anfrage
 * (reply UND improve) als `stil_profil` mitgesendet. Die Engine nutzt es als
 * reine Formulierungs-Vorgabe UNTERHALB der Grounding-Guardrails -- es kann
 * weder Fakten liefern noch Regeln aufheben (engine/draft.py::_stil_block).
 *
 * Erzeugung des Profils: docs/Schreibstil-Analyse-Prompt.md (Analyse echter,
 * VORHER ANONYMISIERTER Mail-Paare). DSGVO: das Profil selbst muss anonym
 * gepflegt werden -- keine Klarnamen/Adressen Dritter.
 *
 * Speicherung wie das Firmen-Branding: Office RoamingSettings (roamt mit dem
 * Postfach ueber alle Clients) mit localStorage-Fallback. KEIN Mail-Inhalt.
 *
 * Bewusst Office-/DOM-frei bis auf injizierbare Storage-Zugriffe (lazy zur
 * Aufrufzeit aufgeloest) -> headless testbar (test/proof_styleprofile.cjs).
 */

export const STYLE_PROFILE_KEY = 'emailassistant.styleprofile';

/** UI-Limit; muss <= backend/schemas.py max_length (6000) bleiben. */
export const MAX_STYLE_PROFILE_CHARS = 4000;

/** Normalisiert Nutzereingabe: CRLF -> LF, trimmen, hart kappen. */
export function normalizeStyleProfile(raw: unknown): string {
  return String(raw ?? '')
    .replace(/\r\n/g, '\n')
    .trim()
    .slice(0, MAX_STYLE_PROFILE_CHARS);
}

export interface StyleStore {
  /** Liest das gespeicherte Profil (normalisiert; '' wenn keines da ist). */
  read(): string;
  /** Persistiert das Profil ('' loescht). Fire-and-forget, wirft nie. */
  persist(value: string): void;
}

type LocalStorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

/**
 * Default-Store: RoamingSettings (falls Office bereit) + localStorage-Fallback.
 * Beide Quellen werden LAZY zur Aufrufzeit aufgeloest -- das Modul kann damit
 * vor Office.onReady geladen werden. Alle Zugriffe sind fehlertolerant.
 */
export function createRoamingStyleStore(
  getOffice: () => unknown = () => (globalThis as { Office?: unknown }).Office,
  getLocal: () => LocalStorageLike | null = () =>
    typeof localStorage !== 'undefined' ? localStorage : null
): StyleStore {
  const roaming = (): {
    get: (k: string) => unknown;
    set: (k: string, v: unknown) => void;
    remove: (k: string) => void;
    saveAsync: (cb: () => void) => void;
  } | null => {
    try {
      const office = getOffice() as {
        context?: { roamingSettings?: ReturnType<typeof roaming> };
      };
      return office?.context?.roamingSettings ?? null;
    } catch {
      return null;
    }
  };

  return {
    read(): string {
      try {
        const r = roaming();
        const v = r?.get(STYLE_PROFILE_KEY);
        if (typeof v === 'string' && v.trim()) return normalizeStyleProfile(v);
      } catch {
        /* RoamingSettings nicht verfuegbar -> Fallback */
      }
      try {
        const l = getLocal();
        return normalizeStyleProfile(l?.getItem(STYLE_PROFILE_KEY) ?? '');
      } catch {
        return '';
      }
    },
    persist(value: string): void {
      const v = normalizeStyleProfile(value);
      try {
        const l = getLocal();
        if (l) {
          if (v) l.setItem(STYLE_PROFILE_KEY, v);
          else l.removeItem(STYLE_PROFILE_KEY);
        }
      } catch {
        /* localStorage voll/gesperrt -> Roaming reicht */
      }
      try {
        const r = roaming();
        if (r) {
          if (v) r.set(STYLE_PROFILE_KEY, v);
          else r.remove(STYLE_PROFILE_KEY);
          r.saveAsync(() => {
            /* fire-and-forget */
          });
        }
      } catch {
        /* Roaming nicht verfuegbar -> localStorage reicht */
      }
    },
  };
}
