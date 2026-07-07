/**
 * signature.ts -- persoenliche E-Mail-Signatur fuer den KI-Entwurf.
 *
 * Ziel (Nutzer-Wunsch 2026-07-07): Der KI-Entwurf soll IMMER die bisherige
 * Formatierung und Signatur uebernehmen. Dazu wird die echte Nutzer-Signatur
 * einmal hinterlegt (aus den gesendeten Mails befuellbar, editierbar) und danach
 * VERBATIM an jeden generierten Entwurf angehaengt -- unter der Vier-Augen-
 * Freigabe mitgeprueft. Die Engine erfindet dann keinen eigenen Abschluss mehr
 * (Flag ``signatur_vorhanden`` an /draft), sodass keine doppelte Grussformel
 * entsteht.
 *
 * Speicherung wie styleProfile.ts: Office RoamingSettings (roamt ueber alle
 * Outlook-Clients) + localStorage-Fallback. Bewusst Office-/DOM-/Netz-frei bis
 * auf injizierbare Storage-Zugriffe -> headless testbar (test/proof_signature.cjs).
 */

import type { SentMailMessage } from './graphClient';

export const SIGNATURE_KEY = 'emailassistant.signature';
export const MAX_SIGNATURE_CHARS = 1200;

/** Grussformeln, die typischerweise einen Signatur-Block einleiten (de + gängig). */
const GREETING_RE =
  /^(mit freundlichen gr(ü|ue)(ß|ss)en|freundliche gr(ü|ue)(ß|ss)e|beste gr(ü|ue)(ß|ss)e|viele gr(ü|ue)(ß|ss)e|herzliche gr(ü|ue)(ß|ss)e|liebe gr(ü|ue)(ß|ss)e|mit besten gr(ü|ue)(ß|ss)en|mfg|best regards|kind regards)\b/i;

export function normalizeSignature(raw: unknown): string {
  return String(raw ?? '')
    .replace(/\r\n/g, '\n')
    .replace(/[ \t]+\n/g, '\n')
    .trim()
    .slice(0, MAX_SIGNATURE_CHARS);
}

type LocalStorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

export interface SignatureStore {
  read(): string;
  persist(value: string): void;
}

/** Store analog zu styleProfile.createRoamingStyleStore (Roaming + localStorage). */
export function createRoamingSignatureStore(
  getOffice: () => unknown = () => (globalThis as { Office?: unknown }).Office,
  getLocal: () => LocalStorageLike | null = () =>
    typeof localStorage !== 'undefined' ? localStorage : null
): SignatureStore {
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
        const v = roaming()?.get(SIGNATURE_KEY);
        if (typeof v === 'string' && v.trim()) return normalizeSignature(v);
      } catch {
        /* Roaming nicht verfuegbar -> Fallback */
      }
      try {
        return normalizeSignature(getLocal()?.getItem(SIGNATURE_KEY) ?? '');
      } catch {
        return '';
      }
    },
    persist(value: string): void {
      const v = normalizeSignature(value);
      try {
        const l = getLocal();
        if (l) {
          if (v) l.setItem(SIGNATURE_KEY, v);
          else l.removeItem(SIGNATURE_KEY);
        }
      } catch {
        /* localStorage voll/gesperrt */
      }
      try {
        const r = roaming();
        if (r) {
          if (v) r.set(SIGNATURE_KEY, v);
          else r.remove(SIGNATURE_KEY);
          r.saveAsync(() => {
            /* fire-and-forget */
          });
        }
      } catch {
        /* Roaming nicht verfuegbar */
      }
    },
  };
}

/** Kandidat fuer den Signatur-Block EINER gesendeten Mail (Text). */
function candidateFromBody(bodyText: string): string {
  const lines = bodyText.replace(/\r\n/g, '\n').split('\n');
  // Letzte Grussformel-Zeile suchen -> von dort bis Ende ist die Signatur.
  let start = -1;
  for (let i = lines.length - 1; i >= 0; i--) {
    if (GREETING_RE.test(lines[i].trim())) {
      start = i;
      break;
    }
  }
  let block: string[];
  if (start >= 0) {
    block = lines.slice(start);
  } else {
    // Kein Gruss erkannt -> die letzten bis zu 6 nicht-leeren Zeilen.
    const nonEmpty = lines.map((l) => l.trimEnd());
    while (nonEmpty.length && !nonEmpty[nonEmpty.length - 1].trim()) nonEmpty.pop();
    block = nonEmpty.slice(Math.max(0, nonEmpty.length - 6));
  }
  return normalizeSignature(block.join('\n'));
}

/**
 * Extrahiert die wahrscheinlichste Signatur aus den ROH-Texten gesendeter Mails
 * (der eigene Name/Signatur soll erhalten bleiben -> laeuft VOR der Anonymisierung,
 * rein client-seitig, nie versendet). Bevorzugt den Block, der sich ueber MEHRERE
 * Mails wiederholt. '' wenn nichts Belastbares gefunden wird.
 */
export function extractSignatureFromSent(messages: SentMailMessage[]): string {
  const counts = new Map<string, number>();
  let firstNonEmpty = '';
  for (const m of messages ?? []) {
    const cand = candidateFromBody(m.body?.content ?? '');
    if (!cand) continue;
    if (!firstNonEmpty) firstNonEmpty = cand;
    counts.set(cand, (counts.get(cand) ?? 0) + 1);
  }
  if (!counts.size) return '';
  // Haeufigsten Block waehlen; bei Gleichstand den laengsten (informativsten).
  let best = '';
  let bestScore = -1;
  for (const [cand, n] of counts) {
    const score = n * 1000 + cand.length; // Frequenz dominiert, Laenge bricht Gleichstand
    if (score > bestScore) {
      bestScore = score;
      best = cand;
    }
  }
  return best || firstNonEmpty;
}

/**
 * Haengt die Signatur an den Entwurfstext an -- verbatim, mit Leerzeile davor.
 * Idempotent: endet der Text bereits mit der Signatur, bleibt er unveraendert
 * (kein Doppel-Anhaengen bei erneuter Variantenauswahl/Verbesserung).
 */
export function appendSignature(text: string, signature: string): string {
  const sig = normalizeSignature(signature);
  if (!sig) return text;
  const body = (text ?? '').replace(/\s+$/, '');
  if (!body) return sig;
  if (body.endsWith(sig)) return body;
  return `${body}\n\n${sig}`;
}

/**
 * Entfernt eine am Ende angehaengte Signatur wieder (Gegenstueck zu
 * appendSignature). Dient dem Verbessern-Pfad: die KI soll nur den RUMPF
 * ueberarbeiten, nie die verbatim-Signatur umformulieren. Ohne passende
 * Endung bleibt der Text unveraendert.
 */
export function stripSignature(text: string, signature: string): string {
  const sig = normalizeSignature(signature);
  const body = (text ?? '').replace(/\s+$/, '');
  if (!sig || !body.endsWith(sig)) return text ?? '';
  return body.slice(0, body.length - sig.length).replace(/\s+$/, '');
}
