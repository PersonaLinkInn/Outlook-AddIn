/**
 * assignRender.ts -- reine (browserfreie) Darstellungs-Helfer fuer die Aufgaben-ZUWEISUNG.
 *
 * Wie crmRender.ts ohne DOM-Abhaengigkeit, damit "Empfaenger-Dropdown ohne Auto-Auswahl"
 * (No-Auto-Assign), "Plan-Dropdown ohne Auto-Auswahl" und "Inhalt escaped" headless
 * beweisbar sind (test/proof_assign.cjs). Die DOM-Verdrahtung liegt in taskpane.ts
 * (Koordinator-Merge -- siehe docs/Aufgaben-Zuweisung-Plan-Status.md).
 */

import { escapeHtml } from './render';
import type { GroupMember, PlannerPlan } from './plannerAssign';

/**
 * Optionen fuer das Empfaenger-Dropdown. Erste Option ist ein deaktivierter Platzhalter mit
 * leerem Wert und `selected` -> es ist KEINE Person vorausgewaehlt (No-Auto-Assign). Der
 * Mensch MUSS aktiv einen Empfaenger waehlen. KEINE KI-Vorauswahl.
 */
export function renderMemberOptions(members: GroupMember[]): string {
  const placeholder =
    '<option value="" selected disabled>— Empfaenger waehlen (keine Vorauswahl) —</option>';
  const opts = members
    .map((m) => {
      const label = m.displayName || m.userPrincipalName || m.mail || m.id;
      return `<option value="${escapeHtml(m.id)}">${escapeHtml(label)}</option>`;
    })
    .join('');
  return placeholder + opts;
}

/**
 * Optionen fuer das Ziel-Plan-Dropdown. Ebenfalls ohne Vorauswahl (No-Auto-Pick).
 */
export function renderPlanOptions(plans: PlannerPlan[]): string {
  const placeholder = '<option value="" selected disabled>— Ziel-Plan waehlen —</option>';
  const opts = plans
    .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.title || p.id)}</option>`)
    .join('');
  return placeholder + opts;
}

/**
 * Markup einer Zuweisungs-Protokollzeile: WER hat WEM WANN zugewiesen -- kein Mail-Inhalt.
 */
export function renderAssignAuditEntry(
  approver: string,
  assigneeName: string,
  timestampIso: string
): string {
  const t = new Date(timestampIso);
  const when = isNaN(t.getTime()) ? escapeHtml(timestampIso) : t.toLocaleString('de-DE');
  return (
    `<li>➡ <strong>${escapeHtml(approver)}</strong> hat am ${escapeHtml(when)} ` +
    `an <strong>${escapeHtml(assigneeName || '—')}</strong> zugewiesen</li>`
  );
}
