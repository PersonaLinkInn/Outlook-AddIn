/**
 * assignConfirm.ts -- Vier-Augen-Bestaetigungs-Gate fuer die ZUWEISUNG einer Aufgabe an
 * einen ANDEREN Nutzer (No-Auto-Assign-Invariante). Analog zu crmConfirm.ts (No-Auto-Create),
 * aber das Ziel ist eine Planner-Task MIT Assignment an eine MANUELL gewaehlte Person.
 *
 * KERN DER PRODUKT-SPEC (Skill crm-task-4augen / vier-augen-review B, BetrVG §87):
 *   KI-Aufgabenvorschlag (zuweisung_vorschlag bleibt IMMER null) -> Mensch prueft/bearbeitet
 *   + waehlt MANUELL den Ziel-Plan UND den Empfaenger (aus den Gruppen-Mitgliedern)
 *   -> EXPLIZITE Bestaetigung -> erst dann Zuweisung via Graph.
 *
 * Diese Klasse ist die EINZIGE Stelle, die einen Zuweisungs-Pfad ausloesen darf:
 * Der Aufrufer (UI) ruft `createAssignedPlannerTask` ausschliesslich aus
 * `AssignConfirmationGate.create(...)` heraus auf. Ohne passende, frische Bestaetigung
 * mit MANUELL gewaehltem Empfaenger wirft `create()` -> die No-Auto-Assign-Invariante ist
 * technisch nicht umgehbar. Default ueberspringt die Bestaetigung NIE.
 *
 * Bewusst OHNE Browser-/Office-/MSAL-/Graph-Abhaengigkeiten (reine Logik), damit die
 * Invariante headless (Node) bewiesen werden kann -- siehe test/proof_assign.cjs.
 *
 * Datenminimierung (DSGVO): Im Bestaetigungs-Protokoll wird KEIN Mail-Klartext und KEIN
 * Aufgaben-Titel gespeichert -- nur ein nicht-kryptografischer Inhalts-Hash (Aenderungs-
 * Erkennung), Ziel-Plan-ID, Empfaenger-ID/-Name (fuer "wer hat wem zugewiesen"), der
 * Zuweisende (approver) und der Zeitstempel.
 *
 * ⚠️ COMPLIANCE-GATE (vorgeschaltet, NICHT durch Code aufhebbar): Der Produktiv-Rollout
 * dieser Funktion setzt Betriebsrat-Zustimmung/Betriebsvereinbarung (BetrVG §87) und eine
 * dokumentierte DSGVO-Rechtsgrundlage/AVV voraus -- siehe docs/Aufgaben-Zuweisung-Plan-Status.md.
 */

import { contentHash } from './fourEyes';

/** Ein protokollierter Zuweisungs-Vorgang (wer/wem/wann/Ziel-Plan) -- ohne Inhalt. */
export interface AssignConfirmationRecord {
  /** Stabiler Bezug auf den Vorschlag in der UI (kein Mail-Inhalt). */
  readonly taskId: string;
  /** Anzeigename/Adresse des ZUWEISENDEN (Mailbox-Nutzer). Kein Mail-Inhalt. */
  readonly approver: string;
  /** ISO-8601-Zeitstempel der Bestaetigung. */
  readonly timestampIso: string;
  /** Inhalts-Hash aus (planId,titel,assigneeId) -- nur Abgleich, kein Klartext. */
  readonly assignHash: string;
  /** Vom Menschen MANUELL gewaehlter Ziel-Plan (Pflicht, keine Auto-Auswahl). */
  readonly planId: string;
  /** Vom Menschen MANUELL gewaehlter Empfaenger (Pflicht, KEINE KI-/Auto-Vorauswahl). */
  readonly assigneeId: string;
  /** Anzeigename des Empfaengers (fuer "wer hat wem zugewiesen"). Kein Mail-Inhalt. */
  readonly assigneeName: string;
}

/**
 * Inhalts-Hash der Zuweisungs-Absicht: bindet Titel + Ziel-Plan + Empfaenger zusammen.
 * Aendert sich eines davon, passt der Hash nicht mehr -> die Bestaetigung ist ungueltig.
 * Reuse des nicht-kryptografischen djb2 aus fourEyes.ts (kein Sicherheitsmechanismus,
 * kein Inhalts-Speicher).
 */
export function assignContentHash(planId: string, title: string, assigneeId: string): string {
  //   als Feldtrenner -> keine Mehrdeutigkeit zwischen den Feldern.
  return contentHash(`${planId} ${title.trim()} ${assigneeId.trim()}`);
}

/**
 * Das Zuweisungs-Bestaetigungs-Tor. Lebenszyklus pro Aufgabenvorschlag (taskId):
 *   confirm(...) -- Mensch waehlt MANUELL Ziel-Plan UND Empfaenger und gibt EXPLIZIT frei;
 *                   gilt nur fuer exakt diese (planId,titel,assigneeId)-Kombination.
 *   revoke(...)  -- jede Bearbeitung (Titel/Plan/Empfaenger) MUSS das aufrufen.
 *   create(...)  -- weist zu; wirft, wenn keine passende Bestaetigung mit MANUELL
 *                   gewaehltem Empfaenger vorliegt.
 */
export class AssignConfirmationGate {
  private readonly confirmations = new Map<string, AssignConfirmationRecord>();
  private readonly auditLog: AssignConfirmationRecord[] = [];

  /**
   * Explizite menschliche Bestaetigung inkl. MANUELLER Plan- UND Empfaengerwahl.
   * @throws Error wenn kein Ziel-Plan ODER kein Empfaenger MANUELL gewaehlt wurde
   *               (No-Auto-Assign: keine KI-/Default-Vorauswahl) oder kein Titel vorliegt.
   */
  confirm(
    taskId: string,
    approver: string,
    title: string,
    planId: string,
    assigneeId: string,
    assigneeName: string
  ): AssignConfirmationRecord {
    const cleanPlan = planId?.trim();
    if (!cleanPlan) {
      throw new Error(
        'Bestaetigung nicht moeglich: bitte zuerst MANUELL einen Ziel-Plan waehlen (keine Auto-Auswahl).'
      );
    }
    const cleanAssignee = assigneeId?.trim();
    if (!cleanAssignee) {
      throw new Error(
        'Bestaetigung nicht moeglich: bitte zuerst MANUELL einen Empfaenger waehlen ' +
          '(No-Auto-Assign — keine KI-/Vorauswahl der Person, BetrVG §87).'
      );
    }
    if (!title?.trim()) {
      throw new Error('Bestaetigung nicht moeglich: Aufgaben-Titel ist Pflicht.');
    }
    const record: AssignConfirmationRecord = {
      taskId,
      approver,
      timestampIso: new Date().toISOString(),
      assignHash: assignContentHash(cleanPlan, title, cleanAssignee),
      planId: cleanPlan,
      assigneeId: cleanAssignee,
      assigneeName: assigneeName ?? '',
    };
    this.confirmations.set(taskId, record);
    this.auditLog.push(record);
    return record;
  }

  /** Widerruft die Bestaetigung eines Vorschlags (z. B. nach jeder Bearbeitung). */
  revoke(taskId: string): void {
    this.confirmations.delete(taskId);
  }

  /** true, wenn fuer (taskId,titel,planId,assigneeId) eine gueltige Bestaetigung vorliegt. */
  isConfirmed(taskId: string, title: string, planId: string, assigneeId: string): boolean {
    const r = this.confirmations.get(taskId);
    return (
      !!r &&
      r.planId === planId?.trim() &&
      r.assigneeId === assigneeId?.trim() &&
      r.assignHash === assignContentHash(planId?.trim() ?? '', title, assigneeId?.trim() ?? '')
    );
  }

  /**
   * Weist die Task ueber den injizierten Graph-Aufruf zu -- ABER NUR, wenn fuer exakt
   * diese (taskId,titel,planId,assigneeId)-Kombination eine gueltige, frische Bestaetigung
   * mit MANUELL gewaehltem Empfaenger vorliegt. Technische Durchsetzung von No-Auto-Assign.
   *
   * `createFn` bekommt die bestaetigte `planId` UND `assigneeId` herein -> die Zuweisungs-
   * Schicht kann keine andere Person/keinen anderen Plan verwenden als vom Menschen bestaetigt.
   *
   * @throws Error wenn keine Bestaetigung vorliegt ODER nach der Bestaetigung Titel/Plan/
   *               Empfaenger geaendert wurden (Bestaetigung wird dann verworfen).
   */
  async create<T>(
    createFn: (planId: string, assigneeId: string) => Promise<T>,
    taskId: string,
    title: string,
    planId: string,
    assigneeId: string
  ): Promise<{ result: T; record: AssignConfirmationRecord }> {
    const r = this.confirmations.get(taskId);
    if (!r) {
      throw new Error(
        'Zuweisung blockiert: keine Bestaetigung erteilt (Vier-Augen-Prinzip / No-Auto-Assign). ' +
          'Erst Aufgabe pruefen, Ziel-Plan und Empfaenger MANUELL waehlen und explizit bestaetigen.'
      );
    }
    const cleanPlan = planId?.trim() ?? '';
    const cleanAssignee = assigneeId?.trim() ?? '';
    if (
      r.planId !== cleanPlan ||
      r.assigneeId !== cleanAssignee ||
      r.assignHash !== assignContentHash(cleanPlan, title, cleanAssignee)
    ) {
      // Titel/Plan/Empfaenger wurden nach der Bestaetigung veraendert -> ungueltig.
      this.confirmations.delete(taskId);
      throw new Error(
        'Zuweisung blockiert: Aufgabe, Ziel-Plan oder Empfaenger wurde nach der Bestaetigung ' +
          'geaendert. Bitte erneut pruefen und bestaetigen.'
      );
    }
    const result = await createFn(r.planId, r.assigneeId);
    return { result, record: r };
  }

  /** Kopie des Bestaetigungs-Protokolls (wer/wem/wann/Ziel-Plan/hash). Kein Mail-Inhalt. */
  getAuditLog(): readonly AssignConfirmationRecord[] {
    return this.auditLog.slice();
  }
}
