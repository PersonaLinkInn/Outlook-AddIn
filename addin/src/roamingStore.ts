/**
 * roamingStore.ts -- robuste, sitzungsübergreifende Persistenz einer Einstellung.
 *
 * Ziel (Goal 1): getroffene Einstellungen (Schreibstil-Profil, Signatur, …)
 * überleben Sitzungs- und Client-Wechsel. Zwei Schichten:
 *   1. Office `RoamingSettings` -- roamt mit dem POSTFACH über alle Outlook-Clients
 *      (der eigentliche sitzungs-/geräteübergreifende Speicher).
 *   2. `localStorage` -- schneller Fallback pro Client (falls Roaming fehlt).
 *
 * HÄRTUNG ggü. der früheren fire-and-forget-Version: `saveAsync` wird jetzt
 * AUSGEWERTET -- schlägt das Persistieren fehl, wird EINMAL erneut versucht.
 * Ein still fehlgeschlagenes Speichern (Einstellung nächste Sitzung weg) ist
 * damit unwahrscheinlich; zusätzlich hält die localStorage-Schicht den Wert lokal.
 *
 * Bewusst Office-/DOM-frei bis auf injizierbare Zugriffe -> headless testbar
 * (test/proof_roamingstore.cjs).
 */

export type LocalStorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

interface RoamingSettingsLike {
  get: (k: string) => unknown;
  set: (k: string, v: unknown) => void;
  remove: (k: string) => void;
  saveAsync: (cb: (res?: { status?: unknown }) => void) => void;
}

export interface RoamingStore {
  /** Liest den gespeicherten Wert (normalisiert; '' wenn keiner da ist). */
  read(): string;
  /** Persistiert ('' löscht). Robust (saveAsync-Retry); wirft nie. */
  persist(value: string): void;
}

function saveWithRetry(r: RoamingSettingsLike, retries = 1): void {
  let attempt = 0;
  const trySave = (): void => {
    try {
      r.saveAsync((res) => {
        // Office liefert AsyncResult.status === 'succeeded' | 'failed'.
        const status = res?.status;
        const failed =
          status !== undefined && String(status).toLowerCase() !== 'succeeded';
        if (failed && attempt < retries) {
          attempt++;
          trySave();
        }
      });
    } catch {
      /* saveAsync nicht verfügbar -> localStorage-Schicht trägt */
    }
  };
  trySave();
}

/**
 * Baut einen robusten Store für einen Einstellungs-Schlüssel.
 * @param key       RoamingSettings-/localStorage-Schlüssel.
 * @param normalize Normalisierung des Werts (trim/cap; muss idempotent sein).
 * @param getOffice Lazy-Zugriff auf das globale Office (Tests injizieren einen Fake).
 * @param getLocal  Lazy-Zugriff auf localStorage (Tests injizieren einen Fake).
 */
export function createRoamingStore(
  key: string,
  normalize: (raw: unknown) => string,
  getOffice: () => unknown = () => (globalThis as { Office?: unknown }).Office,
  getLocal: () => LocalStorageLike | null = () =>
    typeof localStorage !== 'undefined' ? localStorage : null
): RoamingStore {
  const roaming = (): RoamingSettingsLike | null => {
    try {
      const office = getOffice() as {
        context?: { roamingSettings?: RoamingSettingsLike };
      };
      return office?.context?.roamingSettings ?? null;
    } catch {
      return null;
    }
  };

  return {
    read(): string {
      // Roaming hat Vorrang (geräteübergreifend), dann localStorage-Fallback.
      try {
        const v = roaming()?.get(key);
        if (typeof v === 'string' && v.trim()) return normalize(v);
      } catch {
        /* Roaming nicht verfügbar */
      }
      try {
        return normalize(getLocal()?.getItem(key) ?? '');
      } catch {
        return '';
      }
    },
    persist(value: string): void {
      const v = normalize(value);
      // 1. localStorage (sofort, lokal).
      try {
        const l = getLocal();
        if (l) {
          if (v) l.setItem(key, v);
          else l.removeItem(key);
        }
      } catch {
        /* voll/gesperrt -> Roaming trägt */
      }
      // 2. RoamingSettings (geräteübergreifend, mit saveAsync-Retry).
      try {
        const r = roaming();
        if (r) {
          if (v) r.set(key, v);
          else r.remove(key);
          saveWithRetry(r);
        }
      } catch {
        /* Roaming nicht verfügbar -> localStorage trägt */
      }
    },
  };
}
