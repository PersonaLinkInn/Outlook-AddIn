/**
 * auditPersist.ts -- hash-only-Persistenz der Vier-Augen-Protokolle (T3).
 *
 * Schliesst Phase-2-Fund #3 / Phase-3-Fund #2: die Audit-Logs der beiden Gates
 * (fourEyes.ReleaseGate, crmConfirm.TaskConfirmationGate) lebten nur in-memory
 * und waren nach jedem Task-Pane-Reload leer.
 *
 * Gespeichert wird AUSSCHLIESSLICH, was die Gates ohnehin protokollieren:
 * Freigebender, Zeitstempel, Inhalts-HASH, Surface bzw. Ziel-Liste -- NIE
 * Mail-/Entwurfs-Klartext (Datenminimierung, DSGVO). Ablage: localStorage
 * (bewusst NICHT RoamingSettings: dort gilt ein 32-KB-Gesamtlimit und Logs
 * wachsen). Kappung auf die letzten MAX_AUDIT_ENTRIES Eintraege.
 *
 * Office-/DOM-frei bis auf injizierbare Storage-Zugriffe -> headless testbar
 * (test/proof_auditpersist.cjs).
 */

export const AUDIT_KEY_APPROVALS = 'emailassistant.audit.approvals';
export const AUDIT_KEY_CRM = 'emailassistant.audit.crmtasks';

/** Obergrenze je Protokoll -- aelteste Eintraege fallen zuerst raus. */
export const MAX_AUDIT_ENTRIES = 200;

type LocalStorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

function defaultLocal(): LocalStorageLike | null {
  return typeof localStorage !== 'undefined' ? localStorage : null;
}

/** Laedt ein persistiertes Protokoll; bei Fehlern/Muell immer []. */
export function loadAuditLog<T>(
  key: string,
  local: LocalStorageLike | null = defaultLocal()
): T[] {
  try {
    const raw = local?.getItem(key);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as T[]) : [];
  } catch {
    return [];
  }
}

/** Persistiert ein Protokoll (gekappt auf die LETZTEN MAX_AUDIT_ENTRIES). Wirft nie. */
export function saveAuditLog<T>(
  key: string,
  log: readonly T[],
  local: LocalStorageLike | null = defaultLocal()
): void {
  try {
    local?.setItem(key, JSON.stringify(log.slice(-MAX_AUDIT_ENTRIES)));
  } catch {
    /* voll/gesperrt -> Protokoll bleibt in-memory, UI laeuft weiter */
  }
}
