/**
 * crmRender.ts -- reine (browserfreie) Darstellungs-Helfer fuer die CRM-Task-UI.
 *
 * Wie render.ts ohne DOM-Abhaengigkeit, damit "KI-Badge je Vorschlag vorhanden",
 * "Inhalt escaped" und "Dropdown ohne Auto-Auswahl" headless beweisbar sind
 * (test/proof_crmtasks.cjs). Die eigentliche DOM-Verdrahtung liegt in taskpane.ts.
 */

import { escapeHtml, buildKiBadge } from './render';
import type { TaskItem } from './backendClient';
import type { TodoList } from './taskGraph';

/** Stabile DOM-Id-Bausteine je Vorschlag (taskpane.ts verdrahtet darauf). */
export function taskFieldId(index: number, field: string): string {
  return `crmTask-${index}-${field}`;
}

/**
 * Optionen fuer das Ziel-Listen-Dropdown. Erste Option ist ein deaktivierter
 * Platzhalter mit leerem Wert und `selected` -> es ist KEINE Liste vorausgewaehlt
 * (No-Auto-Pick). Der Mensch muss aktiv eine Liste waehlen.
 */
export function renderListOptions(lists: TodoList[]): string {
  const placeholder = '<option value="" selected disabled>— Ziel-Liste waehlen —</option>';
  const opts = lists
    .map(
      (l) =>
        `<option value="${escapeHtml(l.id)}">${escapeHtml(l.displayName || l.id)}</option>`
    )
    .join('');
  return placeholder + opts;
}

/**
 * Markup der Aufgabenvorschlaege. Reiner String -> via innerHTML in den DOM.
 * Jede Aufgabe traegt einen ERZWUNGENEN KI-Badge (EU AI Act, alwaysShow=true):
 * die Vorschlaege SIND KI-generiert, daher darf ein fehlendes/falsches Flag die
 * Pflicht-Kennzeichnung nicht unterdruecken. Titel + Faelligkeit sind editierbar;
 * das Ziel-Listen-Dropdown bleibt ohne Vorauswahl.
 */
export function renderTaskProposals(tasks: TaskItem[], kiGeneriert: boolean): string {
  if (!tasks.length) {
    return '<p class="muted">Keine Aufgaben in dieser Mail erkannt (nichts wird angelegt).</p>';
  }
  return tasks
    .map((t, i) => {
      const title = escapeHtml(t.titel ?? '');
      // Datums-Picker (<input type="date">) erwartet YYYY-MM-DD -> auf den Datumsteil kappen.
      const due = escapeHtml((t.faelligkeit ?? '').slice(0, 10));
      const quelle = (t.quelle ?? '').trim();
      const quelleHtml = quelle
        ? `<p class="crm-source"><span class="muted">Beleg:</span> ${escapeHtml(quelle)}</p>`
        : '';
      return (
        `<li class="card crm-task" data-task-index="${i}">` +
        // KI-Kennzeichnung je Vorschlag, erzwungen (Defense-in-Depth).
        `<div>${buildKiBadge(kiGeneriert, true)}</div>` +
        `<label class="crm-field">Titel` +
        `<input type="text" id="${taskFieldId(i, 'title')}" class="crm-title" value="${title}" />` +
        `</label>` +
        `<label class="crm-field">Faelligkeit (optional)` +
        `<input type="date" id="${taskFieldId(i, 'due')}" class="crm-due" value="${due}" />` +
        `</label>` +
        quelleHtml +
        `<label class="crm-field">Ziel-To-Do-Liste (manuell waehlen)` +
        `<select id="${taskFieldId(i, 'list')}" class="crm-list"></select>` +
        `</label>` +
        `<div class="row">` +
        // Ein-Klick-Bestaetigung: bestaetigt (Vier-Augen, manuelle Listenwahl) UND legt an.
        `<button type="button" id="${taskFieldId(i, 'confirm')}" class="approve crm-confirm">Bestaetigen &amp; in To Do anlegen</button>` +
        `</div>` +
        `<p class="crm-status muted" id="${taskFieldId(i, 'status')}">Pruefen, Ziel-Liste waehlen — ein Klick bestaetigt (Vier-Augen) UND legt an.</p>` +
        `</li>`
      );
    })
    .join('');
}

/** Markup einer Bestaetigungs-Protokollzeile (wer/wann/Ziel-Liste) -- kein Inhalt. */
export function renderTaskAuditEntry(
  approver: string,
  timestampIso: string,
  listName: string
): string {
  const t = new Date(timestampIso);
  const when = isNaN(t.getTime()) ? escapeHtml(timestampIso) : t.toLocaleString('de-DE');
  return (
    `<li>✔ Bestaetigt von <strong>${escapeHtml(approver)}</strong> am ${escapeHtml(when)} ` +
    `(Ziel-Liste: ${escapeHtml(listName || '—')})</li>`
  );
}
