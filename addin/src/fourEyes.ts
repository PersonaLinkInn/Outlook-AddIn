/**
 * fourEyes.ts -- Vier-Augen-Freigabe-Gate (No-Auto-Send-Invariante).
 *
 * KERN DER PRODUKT-SPEC (Skill vier-augen-review B / addin-4augen-ui):
 *   KI-Entwurf  ->  Mensch prueft/bearbeitet  ->  EXPLIZITE Freigabe  ->  erst dann einfuegen.
 *
 * Diese Datei ist die EINZIGE Stelle, die einen Insert-/Schreibpfad ausloest.
 * `taskpane.ts` ruft ausschliesslich `ReleaseGate.insert(...)` auf; `displayReplyForm`
 * / `body.setAsync` werden nirgends sonst aufgerufen. Dadurch ist die Invariante
 * technisch nicht umgehbar: ohne passende, frische Freigabe wirft `insert()`.
 *
 * Bewusst OHNE Browser-/Office-/MSAL-Abhaengigkeiten gehalten (reine Logik), damit
 * die Invariante headless (Node) bewiesen werden kann -- siehe test/proof_foureyes.cjs.
 *
 * Datenminimierung (DSGVO): Im Freigabe-Protokoll wird KEIN Mail-/Entwurfs-Inhalt
 * gespeichert, nur ein nicht-kryptografischer Inhalts-Hash (Aenderungs-Erkennung),
 * der Freigebende und der Zeitstempel.
 */

/** Ein protokollierter Freigabe-Vorgang (wer/wann) -- ohne Inhalt. */
export interface ApprovalRecord {
  /** Anzeigename/Adresse des Freigebenden (Mailbox-Nutzer). Kein Mail-Inhalt. */
  readonly approver: string;
  /** ISO-8601-Zeitstempel der Freigabe. */
  readonly timestampIso: string;
  /** Inhalts-Hash des freigegebenen Texts (nur zum Abgleich, kein Klartext). */
  readonly draftHash: string;
  /** In welche Oberflaeche eingefuegt wurde (Doku/Telemetrie). */
  readonly surface: InsertSurface;
}

export type InsertSurface = 'reply' | 'compose';

/** Signatur des eigentlichen Office-Insert-Aufrufs (von taskpane.ts injiziert). */
export type InsertFn = (text: string) => Promise<void>;

/**
 * Nicht-kryptografischer Hash (djb2) -- dient ausschliesslich der Erkennung, ob der
 * eingefuegte Text exakt der freigegebene ist. KEIN Sicherheitsmechanismus, KEIN
 * Inhalts-Speicher: aus dem Hash laesst sich der Text nicht rekonstruieren.
 */
export function contentHash(text: string): string {
  let h = 5381;
  for (let i = 0; i < text.length; i++) {
    h = ((h << 5) + h + text.charCodeAt(i)) >>> 0;
  }
  // Laenge mit einmischen, damit triviale Kollisionen unwahrscheinlicher werden.
  return `djb2:${h.toString(16)}:${text.length}`;
}

/**
 * Das Freigabe-Tor. Lebenszyklus pro Entwurf:
 *   setPending(text)  -- markiert den aktuellen Editor-Text als "noch nicht freigegeben".
 *                        Jede Bearbeitung MUSS das erneut aufrufen -> widerruft Freigabe.
 *   approve(...)      -- Mensch gibt EXPLIZIT frei; nur gueltig fuer den exakt gleichen Text.
 *   insert(...)       -- fuegt ein; wirft, wenn keine passende Freigabe vorliegt.
 */
export class ReleaseGate {
  private pendingHash: string | null = null;
  private approval: ApprovalRecord | null = null;
  private readonly auditLog: ApprovalRecord[];
  private readonly onLogChanged?: (log: readonly ApprovalRecord[]) => void;

  /**
   * @param initialLog   persistiertes Protokoll (T3, hash-only) -- wird form-
   *                     validiert uebernommen. Stellt NUR die Historie wieder
   *                     her; eine FREIGABE wird nie restauriert (pending/
   *                     approval starten immer leer -> Invariante unveraendert).
   * @param onLogChanged wird nach jedem neuen Protokoll-Eintrag mit einer
   *                     Kopie des Logs aufgerufen (z. B. zum Persistieren).
   */
  constructor(
    initialLog: readonly ApprovalRecord[] = [],
    onLogChanged?: (log: readonly ApprovalRecord[]) => void
  ) {
    this.auditLog = (initialLog ?? []).filter(
      (r) =>
        !!r &&
        typeof r.approver === 'string' &&
        typeof r.timestampIso === 'string' &&
        typeof r.draftHash === 'string'
    );
    this.onLogChanged = onLogChanged;
  }

  /**
   * Setzt den aktuell zu pruefenden Entwurfstext. Widerruft eine bestehende
   * Freigabe IMMER (Default ueberspringt die Freigabe also nie -- auch nicht nach
   * einer Bearbeitung des bereits freigegebenen Texts).
   */
  setPending(draftText: string): void {
    this.pendingHash = contentHash(draftText);
    this.approval = null;
  }

  /** true, wenn fuer den zuletzt via setPending gesetzten Text eine Freigabe vorliegt. */
  isApproved(): boolean {
    return (
      this.approval !== null &&
      this.pendingHash !== null &&
      this.approval.draftHash === this.pendingHash
    );
  }

  /**
   * Explizite menschliche Freigabe. Gueltig nur, wenn `draftText` exakt dem zuletzt
   * via setPending gesetzten Text entspricht (verhindert Freigabe von "Phantom"-Text).
   * Protokolliert wer/wann + Inhalts-Hash (kein Klartext).
   *
   * @throws Error wenn kein pending-Text gesetzt ist oder der Text abweicht.
   */
  approve(approver: string, draftText: string, surface: InsertSurface): ApprovalRecord {
    const h = contentHash(draftText);
    if (this.pendingHash === null) {
      throw new Error('Freigabe nicht moeglich: kein Entwurf zur Pruefung gesetzt.');
    }
    if (h !== this.pendingHash) {
      throw new Error(
        'Freigabe nicht moeglich: zu pruefender Text weicht vom angezeigten Entwurf ab.'
      );
    }
    const record: ApprovalRecord = {
      approver,
      timestampIso: new Date().toISOString(),
      draftHash: h,
      surface,
    };
    this.approval = record;
    this.auditLog.push(record);
    this.onLogChanged?.(this.getAuditLog());
    return record;
  }

  /**
   * Fuegt den Entwurf ueber den injizierten Office-Aufruf ein -- ABER NUR, wenn fuer
   * exakt diesen Text eine gueltige, frische Freigabe vorliegt. Dies ist die technische
   * Durchsetzung der No-Auto-Send-Invariante.
   *
   * @throws Error wenn keine Freigabe vorliegt ODER der Text nach der Freigabe geaendert wurde.
   */
  async insert(insertFn: InsertFn, draftText: string): Promise<ApprovalRecord> {
    if (this.approval === null) {
      throw new Error(
        'Einfuegen blockiert: keine Freigabe erteilt (Vier-Augen-Prinzip). ' +
          'Erst den Entwurf pruefen und explizit freigeben.'
      );
    }
    const h = contentHash(draftText);
    if (this.approval.draftHash !== h) {
      // Editor-Text wurde nach der Freigabe veraendert -> Freigabe ist ungueltig.
      this.approval = null;
      throw new Error(
        'Einfuegen blockiert: Entwurf wurde nach der Freigabe geaendert. Bitte erneut pruefen und freigeben.'
      );
    }
    await insertFn(draftText);
    return this.approval;
  }

  /** Kopie des Freigabe-Protokolls (wer/wann/hash). Kein Mail-Inhalt enthalten. */
  getAuditLog(): readonly ApprovalRecord[] {
    return this.auditLog.slice();
  }
}
