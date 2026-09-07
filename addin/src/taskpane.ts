/// <reference types="@types/office-js" />
import { testGraph, acquireGraphToken, acquireMailReadToken } from './auth';
import {
  callDraft,
  callCategorize,
  callSummary,
  callTasks,
  callStyleProfile,
  callPutSettings,
  warmupBackend,
  type DraftResponse,
  type MailIn,
  type TasksResponse,
  type Ton,
  type Laenge,
  type Mode,
} from './backendClient';
import { listSentMailSamples } from './graphClient';
import { buildStyleSamples, MAX_SAMPLES } from './styleAnalysis';
import {
  createRoamingSignatureStore,
  normalizeSignature,
  appendSignature,
  extractSignatureFromSent,
} from './signature';
import {
  buildKiBadge,
  buildCategoryBadge,
  renderAuditEntry,
  escapeHtml,
} from './render';
import { renderTaskProposals, renderListOptions, renderTaskAuditEntry, taskFieldId } from './crmRender';
import { ReleaseGate, type ApprovalRecord, type InsertSurface } from './fourEyes';
import { TaskConfirmationGate, type TaskConfirmationRecord } from './crmConfirm';
import {
  AUDIT_KEY_APPROVALS,
  AUDIT_KEY_CRM,
  loadAuditLog,
  saveAuditLog,
} from './auditPersist';
import { listTodoLists, createTodoTask, createSessionStore, type TodoList } from './taskGraph';
import {
  mapCategorizeToCategory,
  computeMasterCategoriesToCreate,
  computeCategoriesToAdd,
  type MasterCategoryDef,
} from './eventCategorize';
import { createRoamingStyleStore, normalizeStyleProfile } from './styleProfile';

// --------------------------------------------------------------------------- //
// Modul-Zustand
// --------------------------------------------------------------------------- //
// T3: Vier-Augen-Protokolle ueberleben den Pane-Reload (hash-only, localStorage).
// Restauriert wird NUR die Historie -- Freigaben/Bestaetigungen nie.
const gate = new ReleaseGate(
  loadAuditLog<ApprovalRecord>(AUDIT_KEY_APPROVALS),
  (log) => saveAuditLog(AUDIT_KEY_APPROVALS, log)
);
let lastDraft: DraftResponse | null = null;
let detectedSurface: InsertSurface = 'reply';

// CRM (Phase 3): Bestaetigungs-Gate (No-Auto-Create) + reload-sicherer Dedupe-Store.
const crmGate = new TaskConfirmationGate(
  loadAuditLog<TaskConfirmationRecord>(AUDIT_KEY_CRM),
  (log) => saveAuditLog(AUDIT_KEY_CRM, log)
);
const crmStore = createSessionStore();
let todoLists: TodoList[] = [];

// Schreibstil-Profil (2026-07-07): Einstellung, roamt mit dem Postfach; wird bei
// jeder /draft-Anfrage mitgesendet und wirkt in der Engine NUR auf die Formulierung.
const styleStore = createRoamingStyleStore();
let styleProfile = '';

// Signatur (2026-07-07): der KI-Entwurf uebernimmt IMMER die bisherige Signatur.
// Ist eine Signatur hinterlegt, wird sie verbatim an jeden Entwurf angehaengt und
// die Engine erzeugt keinen eigenen Abschluss (signatur_vorhanden=true).
const signatureStore = createRoamingSignatureStore();
let signature = '';

// --------------------------------------------------------------------------- //
// Hilfen
// --------------------------------------------------------------------------- //
function $(id: string): HTMLElement {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Element #${id} fehlt im DOM`);
  return el;
}

function setStatus(msg: string): void {
  $('status').textContent = msg;
}

function setError(msg: string): void {
  $('error').textContent = msg;
}

// --------------------------------------------------------------------------- //
// Design "Signature" (DESIGN-UMBAU.md) — Theme, Arbeits-Zustand, Toast
// --------------------------------------------------------------------------- //
/** Das Pane-Wurzelelement traegt Tokens, Theme und den Arbeits-Zustand. */
function pane(): HTMLElement {
  return $('pane');
}

/**
 * Theme-Sync (§6): dunkler Outlook-Hintergrund -> data-theme="dark" auf .pane.
 * Hell ist der Standard OHNE Attribut. Fallback: prefers-color-scheme.
 */
function isDarkColor(hex: string): boolean {
  const m = /^#?([0-9a-f]{6})$/i.exec((hex || '').trim());
  if (!m) return false;
  const n = parseInt(m[1], 16);
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  // Relative Luminanz (sRGB-Naeherung); < 0.5 => dunkel.
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 < 0.5;
}

function applyTheme(): void {
  let dark: boolean | null = null;
  try {
    const t = Office.context?.officeTheme as { bodyBackgroundColor?: string } | undefined;
    if (t?.bodyBackgroundColor) dark = isDarkColor(t.bodyBackgroundColor);
  } catch {
    /* officeTheme nicht verfuegbar -> Fallback unten */
  }
  if (dark === null && typeof matchMedia === 'function') {
    dark = matchMedia('(prefers-color-scheme: dark)').matches;
  }
  if (dark) pane().setAttribute('data-theme', 'dark');
  else pane().removeAttribute('data-theme');
}

/**
 * Arbeits-Zustand (§5): EINE Klasse am Pane-Wurzelelement steuert Aktivitaets-
 * linie, Loop und das Deaktivieren des generierenden Buttons.
 */
function setWorking(on: boolean, title?: string, sub?: string): void {
  pane().classList.toggle('is-working', on);
  if (on && title) $('workingTitle').textContent = title;
  if (on && sub) $('workingSub').textContent = sub;
}

let toastTimer: ReturnType<typeof setTimeout> | undefined;
/** Kurze Bestaetigung unten im Pane (§3): 2,6 s, dann weg. */
function toast(msg: string): void {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = msg;
  el.classList.add('on');
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 2600);
}

function plainTextToHtml(text: string): string {
  // In ein Block-Element wrappen: es gibt Berichte, dass New Outlook "nackte"
  // Text-HTML-Bodies ohne umschliessendes Element beim Antwortfenster still
  // verwirft (Beobachtung 2026-07-09: Fenster offen, Body leer, Status Erfolg).
  return `<div>${escapeHtml(text).replace(/\n/g, '<br>')}</div>`;
}

/** Liest die aktuelle Mail defensiv (Lesemodus). Body via getAsync(Text). */
function readCurrentMail(): Promise<MailIn> {
  return new Promise((resolve, reject) => {
    const item = Office.context.mailbox.item as unknown as {
      subject?: string;
      from?: { emailAddress?: string; displayName?: string };
      body?: {
        getAsync: (
          coercion: Office.CoercionType,
          cb: (r: Office.AsyncResult<string>) => void
        ) => void;
      };
    };
    if (!item) {
      reject(new Error('Keine geoeffnete Mail (Office.context.mailbox.item ist leer).'));
      return;
    }
    const betreff = item.subject ?? '';
    const von = item.from?.emailAddress ?? '';
    if (!item.body || typeof item.body.getAsync !== 'function') {
      // Verfassen-Surface ohne lesbaren Body o. ae. -> leeren Body zulassen.
      resolve({ von, betreff, body: '' });
      return;
    }
    item.body.getAsync(Office.CoercionType.Text, (r) => {
      if (r.status === Office.AsyncResultStatus.Succeeded) {
        resolve({ von, betreff, body: r.value ?? '' });
      } else {
        reject(new Error(`Mail-Body konnte nicht gelesen werden: ${r.error?.message ?? 'unbekannt'}`));
      }
    });
  });
}

/** Erkennt, ob eingefuegt wird via Antwortformular (Lesen) oder setAsync (Verfassen). */
function detectSurface(): InsertSurface {
  const item = Office.context.mailbox.item as unknown as {
    displayReplyForm?: unknown;
  };
  return typeof item?.displayReplyForm === 'function' ? 'reply' : 'compose';
}

/**
 * Der EINZIGE Office-Schreibpfad. Wird ausschliesslich von gate.insert() aufgerufen
 * (No-Auto-Send-Invariante). 'reply' -> displayReplyForm (Lesen-Surface),
 * 'compose' -> body.setAsync (Verfassen-Surface).
 */
async function insertIntoOutlook(text: string): Promise<void> {
  const html = plainTextToHtml(text);
  const item = Office.context.mailbox.item as unknown as {
    displayReplyForm?: (formData: unknown) => void;
    displayReplyFormAsync?: (
      formData: unknown,
      cb: (r: Office.AsyncResult<void>) => void
    ) => void;
    body?: {
      setAsync: (
        data: string,
        opts: { coercionType: Office.CoercionType },
        cb: (r: Office.AsyncResult<void>) => void
      ) => void;
    };
  };

  if (detectedSurface === 'reply' && typeof item.displayReplyForm === 'function') {
    // ReplyFormData-OBJEKT ({ htmlBody }) statt nackter String-Form: die
    // String-Form liess in New Outlook das Antwortfenster teils LEER
    // (empirisch 2026-07-09; Fenster oeffnete, Body blieb unbefuellt).
    const formData = { htmlBody: html };
    // Bevorzugt die Async-Variante (Mailbox 1.9): liefert einen Fehler-Callback,
    // damit ein fehlgeschlagenes Befuellen NICHT mehr still untergeht
    // (Compliance-Auflage #7). Floor bleibt 1.1 (sync-Fallback darunter).
    if (
      typeof item.displayReplyFormAsync === 'function' &&
      Office.context.requirements.isSetSupported('Mailbox', '1.9')
    ) {
      await new Promise<void>((resolve, reject) => {
        item.displayReplyFormAsync!(formData, (r) => {
          if (r.status === Office.AsyncResultStatus.Succeeded) resolve();
          else reject(new Error(r.error?.message ?? 'displayReplyFormAsync fehlgeschlagen'));
        });
      });
      return;
    }
    item.displayReplyForm(formData);
    return;
  }
  if (item.body && typeof item.body.setAsync === 'function') {
    await new Promise<void>((resolve, reject) => {
      item.body!.setAsync(html, { coercionType: Office.CoercionType.Html }, (r) => {
        if (r.status === Office.AsyncResultStatus.Succeeded) resolve();
        else reject(new Error(r.error?.message ?? 'setAsync fehlgeschlagen'));
      });
    });
    return;
  }
  throw new Error('Kein unterstuetzter Einfuege-Pfad in diesem Client.');
}

// --------------------------------------------------------------------------- //
// Optionen aus den Reglern
// --------------------------------------------------------------------------- //
function readOptions(mode: Mode) {
  return {
    ton: ($('optTon') as HTMLSelectElement).value as Ton,
    laenge: ($('optLaenge') as HTMLSelectElement).value as Laenge,
    sprache: ($('optSprache') as HTMLSelectElement).value,
    varianten: parseInt(($('optVarianten') as HTMLSelectElement).value, 10) || 1,
    mode,
  };
}

// --------------------------------------------------------------------------- //
// Freigabe-Protokoll (Direkt-Antwortfenster-Flow)
// --------------------------------------------------------------------------- //
/** Sichtbare KI-Kennzeichnung (EU AI Act): bleibt im Pane erhalten, auch ohne Vorschau-Badge. */
function setDraftHint(msg: string): void {
  const el = document.getElementById('draftHint');
  if (el) el.textContent = msg;
}

function renderAuditLog(): void {
  const log = gate.getAuditLog();
  const entries = log
    .map((r) => renderAuditEntry(r.approver, r.timestampIso, r.surface))
    .join('');
  $('auditLog').innerHTML = entries || '<li class="muted">Noch keine Freigabe protokolliert.</li>';
  // Zugeklappte Zeile zeigt die Anzahl (§4.1.7).
  const c = document.getElementById('auditCount');
  if (c) c.textContent = ` · ${log.length} Freigabe${log.length === 1 ? '' : 'n'}`;
}

// --------------------------------------------------------------------------- //
// Aktionen
// --------------------------------------------------------------------------- //
/**
 * Klick „KI-Antwort erzeugen": erzeugt den Entwurf und oeffnet ihn DIREKT im
 * Outlook-Antwortfenster (keine Vorschau im Add-in). Geprueft + gesendet wird im
 * Outlook-Fenster durch den Nutzer.
 *
 * VIER-AUGEN / No-Auto-Send (Compliance-Verdikt 2026-07-08, Auflagen 1/2/5/8):
 * - Das Oeffnen laeuft AUSSCHLIESSLICH ueber das ReleaseGate: setPending → approve
 *   (protokolliert wer/wann, hash-only) → insert (einziger Office-Schreibpfad).
 *   `gate.insert` ist die einzige Stelle, die `displayReplyForm`/`setAsync` ausloest.
 * - `displayReplyForm` OEFFNET nur ein Antwortfenster und SENDET nie — der finale
 *   „Senden"-Klick bleibt in Outlook beim Nutzer (No-Auto-Send gewahrt).
 * - KI-Kennzeichnung bleibt sichtbar (Hinweiszeile), Leer-Entwurf wird blockiert.
 */
async function onCreateDraft(): Promise<void> {
  setError('');
  setStatus('KI-Entwurf wird erzeugt und im Outlook-Antwortfenster geoeffnet …');
  setWorking(true, 'Entwurf wird erstellt …', 'Wissensbasis wird gelesen · Stilprofil angewendet');
  try {
    await createDraftInner();
  } finally {
    setWorking(false);
  }
}

async function createDraftInner(): Promise<void> {
  const mail = await readCurrentMail();
  const draft = await callDraft({
    mail,
    options: readOptions('reply'),
    stil_profil: styleProfile || undefined,
    signatur_vorhanden: signature ? true : undefined,
  });
  lastDraft = draft;

  // Entwurf + bestehende Signatur (immer uebernehmen).
  const body = draft.varianten[0]?.antwort ?? draft.antwort;
  const finalText = appendSignature(body, signature);
  if (!finalText.trim()) {
    setError('Leerer KI-Entwurf — es wird nichts geoeffnet.');
    return;
  }

  // Ueber das Gate oeffnen (No-Auto-Send technisch erzwungen + protokolliert).
  const profile = Office.context.mailbox.userProfile;
  const approver = profile?.displayName || profile?.emailAddress || 'unbekannter Nutzer';
  gate.setPending(finalText);
  gate.approve(approver, finalText, detectedSurface);
  const record = await gate.insert(insertIntoOutlook, finalText);

  // Plattform-Sicherheitsnetz: Entwurf zusaetzlich in die Zwischenablage.
  // Hintergrund: New Outlook meldete beim Befuellen des Antwortfensters teils
  // "Erfolg", liess den Body aber leer (2026-07-09). Mit Strg+V ist der Entwurf
  // dann trotzdem sofort einfuegbar. Best-effort, blockiert/faellt nie.
  let clipboardOk = false;
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(finalText);
      clipboardOk = true;
    }
  } catch {
    /* Zwischenablage nicht verfuegbar -- Hinweis bleibt allgemein */
  }

  renderAuditLog();
  setDraftHint(
    'KI-generiert — der Entwurf wurde ins Outlook-Antwortfenster eingefuegt. ' +
      'Bitte dort pruefen und selbst senden (kein automatischer Versand).' +
      (clipboardOk
        ? ' Falls das Antwortfenster leer sein sollte: Der Entwurf liegt zusaetzlich in der Zwischenablage (Strg+V).'
        : '')
  );
  setStatus(
    `KI-Entwurf im Outlook-Antwortfenster geoeffnet (protokolliert: ${record.approver}). ` +
      'Bitte pruefen und selbst senden.'
  );
  toast('Entwurf im Antwortfenster geöffnet');
}

/** Rendert die (kurze, stichpunktartige) Zusammenfassung: Stichpunkte im Vordergrund. */
function renderSummary(summary: {
  ki_generiert: boolean;
  zusammenfassung: string;
  kernpunkte: string[];
}): void {
  const kernpunkte = (summary.kernpunkte || [])
    .map((k) => `<li>${escapeHtml(k)}</li>`)
    .join('');
  const lead = (summary.zusammenfassung || '').trim();
  // Zusammenfassung IST KI-generiert -> Badge erzwingen (Defense-in-Depth, EU AI Act).
  // Stichpunkte stehen im Vordergrund; der Fliesstext ist nur ein knapper Einstieg.
  $('summaryPanel').innerHTML =
    `${buildKiBadge(summary.ki_generiert, true)}` +
    (kernpunkte ? `<ul class="summary-points">${kernpunkte}</ul>` : '') +
    (lead ? `<p class="summary-lead">${escapeHtml(lead)}</p>` : '');
  $('summaryPanel').style.display = 'block';
  // Lade-Hinweis/Spinner ausblenden, sobald Inhalt da ist.
  const hint = document.getElementById('summaryHint');
  if (hint) hint.hidden = true;
}

async function fetchSummary() {
  const mail = await readCurrentMail();
  return callSummary({
    thread: [{ von: mail.von, betreff: mail.betreff, datum: '', body: mail.body }],
    sprache: ($('optSprache') as HTMLSelectElement).value,
  });
}

async function onSummary(): Promise<void> {
  setError('');
  setStatus('Erstelle Zusammenfassung …');
  renderSummary(await fetchSummary());
  setStatus('Zusammenfassung erstellt.');
}

// Auto-Zusammenfassung: EINMAL beim Laden, direkt (kein simulierter Klick, kein
// Polling -> sauberer + schneller). Fehlertolerant: bei Problemen bleibt ein
// neutraler Hinweis stehen, die UI bleibt bedienbar.
let autoSummaryDone = false;
async function autoSummarizeOnce(): Promise<void> {
  if (autoSummaryDone) return;
  autoSummaryDone = true;
  try {
    renderSummary(await fetchSummary());
  } catch {
    const hint = document.getElementById('summaryHint');
    if (hint) {
      const spin = hint.querySelector('.spin');
      if (spin) spin.remove();
      hint.textContent = 'Zusammenfassung nicht verfuegbar. Über „Zusammenfassung neu" erneut versuchen.';
    }
  }
}

/**
 * Legt fehlende deutsche KI-Master-Kategorien idempotent an und setzt die passende auf die
 * AKTUELLE Mail (Office.js categories.addAsync). Manuelle Nutzer-Kategorien bleiben unberuehrt.
 * Braucht die Categories-API (Mailbox 1.8) -> sonst No-Op. KI-Kennzeichnung steckt im
 * Kategorie-Praefix "KI · " (EU AI Act).
 */
async function applyKiCategoryToCurrentItem(desired: MasterCategoryDef): Promise<boolean> {
  if (!Office.context.requirements.isSetSupported('Mailbox', '1.8')) return false;
  const pGet = <T>(fn: (cb: (r: Office.AsyncResult<T>) => void) => void): Promise<T> =>
    new Promise((res, rej) => fn((r) =>
      r.status === Office.AsyncResultStatus.Succeeded ? res(r.value) : rej(new Error(r.error?.message ?? 'Office-Async'))));
  const pVoid = (fn: (cb: (r: Office.AsyncResult<void>) => void) => void): Promise<void> =>
    new Promise((res, rej) => fn((r) =>
      r.status === Office.AsyncResultStatus.Succeeded ? res() : rej(new Error(r.error?.message ?? 'Office-Async'))));

  const mc = Office.context.mailbox.masterCategories;
  const existing = await pGet<Office.CategoryDetails[]>((cb) => mc.getAsync(cb));
  const missing = computeMasterCategoriesToCreate((existing || []).map((c) => c.displayName));
  if (missing.length) {
    const toCreate: Office.CategoryDetails[] = missing.map((d) => ({
      displayName: d.displayName,
      color: d.officeColor as unknown as Office.MailboxEnums.CategoryColor,
    }));
    await pVoid((cb) => mc.addAsync(toCreate, cb));
  }
  const cats = Office.context.mailbox.item?.categories;
  if (!cats) return false;
  const cur = await pGet<Office.CategoryDetails[]>((cb) => cats.getAsync(cb));
  const toAdd = computeCategoriesToAdd((cur || []).map((c) => c.displayName), desired);
  if (toAdd.length) {
    await pVoid((cb) => cats.addAsync(toAdd, cb));
  }
  return true;
}

async function onCategorize(): Promise<void> {
  setError('');
  setStatus('Kategorisiere Mail …');
  const mail = await readCurrentMail();
  const cat = await callCategorize({ mail, sprache: ($('optSprache') as HTMLSelectElement).value });
  // KI-Kennzeichnung (EU AI Act): Kategorisierung ist KI-generiert -> Badge erzwingen.
  $('catBadge').innerHTML = buildKiBadge(true, true) + buildCategoryBadge(cat.kategorie, cat.dringlichkeit);
  // Deutsche KI-Kategorie auf die aktuelle Mail setzen (manuelle Kategorien bleiben unberuehrt).
  const desired = mapCategorizeToCategory(cat);
  try {
    const applied = await applyKiCategoryToCurrentItem(desired);
    setStatus(applied
      ? `Kategorie „${desired.displayName}" auf die Mail gesetzt.`
      : 'Kategorie bestimmt (Kategorie-Setzen vom Client nicht unterstuetzt).');
  } catch (e) {
    setError(`Kategorie setzen fehlgeschlagen: ${(e as Error).message}`);
  }
}

// --------------------------------------------------------------------------- //
// CRM-light: Aufgaben aus Mail (4-Augen, No-Auto-Create) — Phase 3 / WS3-3
// --------------------------------------------------------------------------- //
function renderCrmAudit(): void {
  const entries = crmGate
    .getAuditLog()
    .map((r) => renderTaskAuditEntry(r.approver, r.timestampIso, r.listName))
    .join('');
  $('crmAudit').innerHTML = entries || '<li class="muted">Noch keine Bestaetigung protokolliert.</li>';
}

/** Befuellt die Ziel-Listen-Dropdowns (Token A). Bei SSO-Fehler bleiben Vorschlaege sichtbar. */
async function loadTodoListsIntoSelects(count: number): Promise<void> {
  try {
    const token = await acquireGraphToken();
    todoLists = await listTodoLists(token);
    const optionsHtml = renderListOptions(todoLists);
    for (let i = 0; i < count; i++) {
      const sel = document.getElementById(taskFieldId(i, 'list')) as HTMLSelectElement | null;
      if (sel) sel.innerHTML = optionsHtml;
    }
  } catch (e) {
    setError(
      `To-Do-Listen konnten nicht geladen werden (SSO/Token A): ${(e as Error).message}. ` +
        'Vorschlaege bleiben sichtbar; Anlage erst nach manueller Listenwahl moeglich.'
    );
  }
}

/** Explizite Bestaetigung EINES Vorschlags inkl. manueller Listenwahl. */
/**
 * Ein-Klick-CRM-Bestaetigung (Vier-Augen): bestaetigt den Vorschlag inkl. MANUELLER
 * Listenwahl UND legt ihn in Microsoft To Do an. KEIN Auto-Anlegen -- der Klick IST die
 * explizite Bestaetigung. Invariante bleibt technisch erzwungen: crmGate.confirm() (verlangt
 * eine manuell gewaehlte Liste + Titel) + crmGate.create() (wirft ohne gueltige Bestaetigung;
 * createTodoTask laeuft ausschliesslich aus crmGate.create heraus). Keine Personen-Zuweisung.
 */
async function onConfirmAndCreateTask(
  taskId: string,
  titleEl: HTMLInputElement,
  dueEl: HTMLInputElement,
  listEl: HTMLSelectElement,
  statusEl: HTMLElement,
  btn: HTMLButtonElement,
  reflect: () => void
): Promise<void> {
  setError('');
  const listId = listEl.value;
  if (!listId) {
    setError('Bitte zuerst eine Ziel-To-Do-Liste waehlen (keine Auto-Auswahl).');
    return;
  }
  btn.disabled = true;
  const title = titleEl.value;
  const due = dueEl.value.trim() || undefined;
  const profile = Office.context.mailbox.userProfile;
  const approver = profile?.displayName || profile?.emailAddress || 'unbekannter Nutzer';
  const listName = listEl.options[listEl.selectedIndex]?.text ?? '';
  try {
    crmGate.confirm(taskId, approver, title, due, listId, listName);
    const token = await acquireGraphToken();
    // Technische Durchsetzung der No-Auto-Create-Invariante: wirft ohne gueltige Bestaetigung.
    const { result } = await crmGate.create(
      (lid) => createTodoTask(token, { listId: lid, title, due }, { store: crmStore }),
      taskId,
      title,
      due,
      listId
    );
    renderCrmAudit();
    statusEl.textContent = result.deduped
      ? `Bereits angelegt (idempotent, keine Doppelanlage). Task-ID: ${result.task.id}`
      : `Bestaetigt und in Microsoft To Do angelegt. Task-ID: ${result.task.id}`;
    setStatus('Aufgabe bestaetigt und in Microsoft To Do angelegt.');
    // Bleibt aus, bis eine Bearbeitung (onChanged) den Button reaktiviert.
    btn.disabled = true;
  } catch (e) {
    setError(`Bestaetigung/Anlage fehlgeschlagen: ${(e as Error).message}`);
    btn.disabled = false;
    reflect();
  }
}

/** Rendert die Vorschlaege und verdrahtet je Aufgabe: Edit → Bestaetigen → Anlegen. */
function renderTaskProposalsUi(resp: TasksResponse): void {
  $('crmProposals').innerHTML = `<ul class="crm-task-list">${renderTaskProposals(
    resp.tasks,
    resp.ki_generiert
  )}</ul>`;
  $('crmArea').style.display = 'block';

  const HINT = 'Pruefen, Ziel-Liste waehlen — ein Klick bestaetigt (Vier-Augen) UND legt an.';
  for (let i = 0; i < resp.tasks.length; i++) {
    const taskId = `task-${i}`;
    const titleEl = $(taskFieldId(i, 'title')) as HTMLInputElement;
    const dueEl = $(taskFieldId(i, 'due')) as HTMLInputElement;
    const listEl = $(taskFieldId(i, 'list')) as HTMLSelectElement;
    const confirmBtn = $(taskFieldId(i, 'confirm')) as HTMLButtonElement;
    const statusEl = $(taskFieldId(i, 'status'));

    const reflect = (): void => {
      const done =
        statusEl.textContent?.startsWith('Bestaetigt und') ||
        statusEl.textContent?.startsWith('Bereits');
      if (!done) statusEl.textContent = HINT;
    };

    // Jede Bearbeitung (Titel/Faelligkeit/Liste) widerruft die Bestaetigung und reaktiviert den Button.
    const onChanged = (): void => {
      crmGate.revoke(taskId);
      statusEl.textContent = HINT;
      confirmBtn.disabled = false;
    };
    titleEl.addEventListener('input', onChanged);
    dueEl.addEventListener('change', onChanged);
    listEl.addEventListener('change', onChanged);

    confirmBtn.addEventListener('click', () =>
      onConfirmAndCreateTask(taskId, titleEl, dueEl, listEl, statusEl, confirmBtn, reflect)
    );
    reflect();
  }
}

async function onExtractTasks(): Promise<void> {
  setError('');
  setStatus('Lese Mail und erkenne Aufgaben (KI) …');
  setWorking(true, 'Aufgaben werden erkannt …', 'Mailtext wird gelesen · Vorschläge werden geprüft');
  let resp: TasksResponse;
  try {
    const mail = await readCurrentMail();
    resp = await callTasks({ mail });
  } finally {
    setWorking(false);
  }
  renderTaskProposalsUi(resp);
  // Zaehler-Badge in der Werkzeugzeile (§4.1.6).
  const c = document.getElementById('taskCount');
  if (c) c.textContent = resp.tasks.length ? String(resp.tasks.length) : '';
  setStatus(
    resp.tasks.length
      ? `${resp.tasks.length} Aufgabenvorschlag(e). Je Aufgabe: Liste waehlen, bestaetigen, anlegen.`
      : 'Keine Aufgaben erkannt — es wird nichts angelegt.'
  );
  if (resp.tasks.length) {
    await loadTodoListsIntoSelects(resp.tasks.length);
  }
}

async function onGraphTest(): Promise<void> {
  setError('');
  setStatus('Graph-Test laeuft …');
  try {
    const result = await testGraph();
    setStatus(result);
  } catch (e) {
    setError(`Graph-Test-Fehler: ${(e as Error).message ?? e}`);
  }
}

// --------------------------------------------------------------------------- //
// Server-Sync der Einstellungen (L2-Grundlage) — best-effort, additiv
// --------------------------------------------------------------------------- //
/**
 * Spiegelt die AKTUELLEN Einstellungen (Schreibstil-Profil + Signatur) best-effort an das
 * Backend (PUT /settings), damit der Server sie kennt. Roaming/localStorage bleibt die
 * PRIMAERE Quelle -- dieser Sync ist rein additiv: fire-and-forget, offline-tolerant,
 * blockiert die UI NIE und wirft nie. Im Dev-Pfad (Backend nicht konfiguriert) macht der
 * postJson/putJson-Pfad KEINEN echten Call. Es werden NUR die beiden Einstellungswerte
 * gesendet (beide Felder immer, ggf. leer) -- keine Mail-Inhalte, keine Secrets.
 */
function syncSettingsToBackend(): void {
  try {
    void callPutSettings({ stil_profil: styleProfile, signatur: signature }).catch(() => {
      /* best-effort: Fehler bewusst schlucken (UI/Invarianten bleiben unberuehrt) */
    });
  } catch {
    /* synchroner Fehler (z. B. fetch nicht verfuegbar) -- ignorieren */
  }
}

// --------------------------------------------------------------------------- //
// Schreibstil-Einstellungen (Settings-Overlay) — 2026-07-07
// --------------------------------------------------------------------------- //
function reflectStyleStatus(): void {
  $('styleStatus').textContent = styleProfile
    ? `Stilprofil aktiv (${styleProfile.length} Zeichen) — wirkt auf jede neue KI-Antwort und auf „Verbessern".`
    : 'Kein Stilprofil hinterlegt — Antworten nutzen den Standard-Stil (Sie-Form, professionell).';
}

/** Laedt das gespeicherte Profil, befuellt das Settings-Feld und verdrahtet die Buttons. */
function initStyleSettings(): void {
  const ta = $('setStyleProfile') as HTMLTextAreaElement;
  styleProfile = styleStore.read();
  ta.value = styleProfile;
  reflectStyleStatus();

  $('btnApplyStyle').addEventListener('click', () => {
    styleProfile = normalizeStyleProfile(ta.value);
    ta.value = styleProfile;
    styleStore.persist(styleProfile);
    syncSettingsToBackend(); // additiv: Server-Sync best-effort (Roaming bleibt primaer)
    reflectStyleStatus();
    setStatus(styleProfile
      ? 'Schreibstil-Profil gespeichert. Es wirkt ab der naechsten KI-Antwort.'
      : 'Leeres Profil gespeichert — Standard-Stil aktiv.');
  });
  $('btnResetStyle').addEventListener('click', () => {
    styleProfile = '';
    ta.value = '';
    styleStore.persist('');
    syncSettingsToBackend(); // additiv: Server-Sync best-effort (Roaming bleibt primaer)
    reflectStyleStatus();
    setStatus('Schreibstil-Profil entfernt — Standard-Stil aktiv.');
  });

  // T15: Profil automatisch aus gesendeten Mails erstellen.
  $('btnGenerateStyle').addEventListener('click', () => onGenerateStyleFromSent(ta));
}

// --------------------------------------------------------------------------- //
// Signatur-Einstellungen — der KI-Entwurf uebernimmt IMMER die bisherige Signatur.
// --------------------------------------------------------------------------- //
function reflectSignatureStatus(): void {
  $('signatureStatus').textContent = signature
    ? `Signatur aktiv (${signature.length} Zeichen) — wird an jeden KI-Entwurf angehaengt.`
    : 'Keine Signatur hinterlegt — der Entwurf endet ohne Signatur. „Aus gesendeten E-Mails erstellen" befüllt sie automatisch.';
}

/** Laedt die gespeicherte Signatur, befuellt das Feld und verdrahtet die Buttons. */
function initSignatureSettings(): void {
  const ta = $('setSignature') as HTMLTextAreaElement;
  signature = signatureStore.read();
  ta.value = signature;
  reflectSignatureStatus();

  $('btnApplySignature').addEventListener('click', () => {
    signature = normalizeSignature(ta.value);
    ta.value = signature;
    signatureStore.persist(signature);
    syncSettingsToBackend(); // additiv: Server-Sync best-effort (Roaming bleibt primaer)
    reflectSignatureStatus();
    setStatus(signature
      ? 'Signatur gespeichert. Sie wird ab dem naechsten KI-Entwurf angehaengt.'
      : 'Signatur entfernt — Entwuerfe enden ohne Signatur.');
  });
  $('btnResetSignature').addEventListener('click', () => {
    signature = '';
    ta.value = '';
    signatureStore.persist('');
    syncSettingsToBackend(); // additiv: Server-Sync best-effort (Roaming bleibt primaer)
    reflectSignatureStatus();
    setStatus('Signatur entfernt — Entwuerfe enden ohne Signatur.');
  });
}

/**
 * Erstellt das Stilprofil AUTOMATISCH aus den zuletzt gesendeten Mails (T15):
 * Graph liest die „Gesendeten Elemente" (Scope Mail.Read) -> die Rohmails werden
 * CLIENT-SEITIG anonymisiert (styleAnalysis) -> nur die anonymen Proben gehen an
 * die EU-Engine -> das zurueckgegebene Profil landet im Editor (noch NICHT
 * gespeichert; der Nutzer prueft und klickt „Übernehmen"). Kein Auto-Speichern.
 */
async function onGenerateStyleFromSent(ta: HTMLTextAreaElement): Promise<void> {
  setError('');
  const btn = $('btnGenerateStyle') as HTMLButtonElement;
  btn.disabled = true;
  try {
    setStatus('Lese gesendete E-Mails (einmalige Freigabe fuer Postfach-Lesezugriff moeglich) …');
    const token = await acquireMailReadToken();
    const messages = await listSentMailSamples(token, MAX_SAMPLES);
    // Signatur aus den ROH-Mails ableiten (eigener Name/Signatur bleibt erhalten;
    // laeuft VOR der Anonymisierung, rein client-seitig, wird NIE versendet).
    // Nur vorschlagen, wenn noch keine hinterlegt ist -- nichts ueberschreiben.
    const sigTa = document.getElementById('setSignature') as HTMLTextAreaElement | null;
    let sigSuggested = false;
    if (sigTa && !signature) {
      const detected = extractSignatureFromSent(messages);
      if (detected) {
        sigTa.value = detected;
        sigSuggested = true;
        reflectSignatureStatus();
      }
    }
    // Anonymisierung VOR jeglichem Versand ans Backend (DSGVO).
    const samples = buildStyleSamples(messages);
    if (!samples.length) {
      setError('Keine auswertbaren gesendeten E-Mails gefunden. Bitte manuell ein Profil eintragen.');
      return;
    }
    setStatus(`Analysiere ${samples.length} anonymisierte gesendete E-Mail(s) (KI) …`);
    const resp = await callStyleProfile({
      samples,
      sprache: ($('optSprache') as HTMLSelectElement).value,
    });
    const profil = normalizeStyleProfile(resp.stil_profil);
    if (!profil) {
      setError('Die KI konnte kein Stilprofil ableiten. Bitte manuell eintragen.');
      return;
    }
    ta.value = profil;
    setStatus(
      `Stilprofil aus ${resp.analysierte} gesendeten E-Mail(s) erstellt. ` +
        (sigSuggested ? 'Auch ein Signatur-Vorschlag wurde eingetragen. ' : '') +
        'Bitte pruefen und mit „Übernehmen" speichern.'
    );
  } catch (e) {
    const m = (e as Error).message ?? String(e);
    setError(
      `Schreibstil-Analyse fehlgeschlagen: ${m}. ` +
        'Falls der Postfach-Lesezugriff (Mail.Read) fehlt, muss ihn ggf. der ' +
        'Administrator freigeben. Alternativ manuell ein Profil eintragen.'
    );
  } finally {
    btn.disabled = false;
  }
}

// --------------------------------------------------------------------------- //
// Firmen-Branding (Kunden-Kopfzeile) — 2026-09-05 aus dem Inline-<script> nach
// hier verlagert: im PROD-Build verbietet die CSP 'unsafe-inline' fuer Skripte,
// der Inline-Block lief dort also NIE (Zahnrad ohne Funktion, Branding nie
// angewendet). Gebuendelt ('self') laeuft er in beiden Builds.
// Speichert Firmenname + Logo via RoamingSettings (Postfach) mit
// localStorage-Fallback. "EmailAssistant" bleibt fix.
// --------------------------------------------------------------------------- //
const BRANDING_KEY = 'emailassistant.branding';

type Branding = { company?: string; logo?: string; brandbar?: boolean };

function readBranding(): Branding {
  try {
    const v = Office.context?.roamingSettings?.get(BRANDING_KEY);
    if (v) return v as Branding;
  } catch {
    /* RoamingSettings nicht verfuegbar -> localStorage */
  }
  try {
    return JSON.parse(localStorage.getItem(BRANDING_KEY) || 'null') || {};
  } catch {
    return {};
  }
}

function persistBranding(data: Branding): void {
  try {
    localStorage.setItem(BRANDING_KEY, JSON.stringify(data));
  } catch {
    /* Storage gesperrt -- Roaming bleibt der Versuch unten */
  }
  try {
    const rs = Office.context?.roamingSettings;
    if (rs) {
      rs.set(BRANDING_KEY, data);
      rs.saveAsync(() => undefined);
    }
  } catch {
    /* best-effort */
  }
}

function applyBranding(data: Branding): void {
  const name = (data.company || '').trim();
  const nameEl = document.getElementById('brandCompany');
  const img = document.getElementById('brandLogoImg') as HTMLImageElement | null;
  if (nameEl) nameEl.textContent = name || 'Ihr Unternehmen';
  if (img) {
    img.src = data.logo || '';
    img.alt = name ? `${name} Logo` : '';
  }
  // Kunden-Kopfzeile ein/aus (§4: ist sie aus, bleibt nur das Zahnrad oben).
  pane().classList.toggle('has-brandbar', !!data.brandbar);
  const n = document.getElementById('setCompanyName') as HTMLInputElement | null;
  if (n) n.value = name;
  const u = document.getElementById('setCompanyLogoUrl') as HTMLInputElement | null;
  if (u) u.value = data.logo && /^https?:/i.test(data.logo) ? data.logo : '';
  const cb = document.getElementById('setBrandbarOn') as HTMLInputElement | null;
  if (cb) cb.checked = !!data.brandbar;
}

/** Liest die Branding-Eingaben (inkl. optionaler Datei) und liefert sie zurueck. */
function brandingFromInputs(cb: (d: Branding) => void): void {
  const name = (document.getElementById('setCompanyName') as HTMLInputElement | null)?.value || '';
  const url = (document.getElementById('setCompanyLogoUrl') as HTMLInputElement | null)?.value || '';
  const on = !!(document.getElementById('setBrandbarOn') as HTMLInputElement | null)?.checked;
  const fileInput = document.getElementById('setCompanyLogoFile') as HTMLInputElement | null;
  const file = fileInput?.files?.[0];
  if (file) {
    const r = new FileReader();
    r.onload = () => cb({ company: name, logo: String(r.result), brandbar: on });
    r.readAsDataURL(file);
    return;
  }
  cb({ company: name, logo: url.trim() || readBranding().logo || '', brandbar: on });
}

function initBrandingSettings(): void {
  applyBranding(readBranding());
  // Bestands-Hooks (versteckt): identische Semantik wie zuvor im Inline-Script.
  $('btnApplyBranding').addEventListener('click', () => {
    brandingFromInputs((data) => {
      persistBranding(data);
      applyBranding(data);
    });
  });
  $('btnResetBranding').addEventListener('click', () => {
    const empty: Branding = { company: '', logo: '', brandbar: false };
    persistBranding(empty);
    applyBranding(empty);
    const f = document.getElementById('setCompanyLogoFile') as HTMLInputElement | null;
    if (f) f.value = '';
  });
}

// --------------------------------------------------------------------------- //
// Einstellungen: Tabs + EIN Speichern fuer alle Tabs (DESIGN-UMBAU.md §4.6)
//
// Die bisherigen drei Uebernehmen/Zuruecksetzen-Paare bleiben als VERSTECKTE
// Buttons im DOM und behalten ihre Handler -- die Speichern-Leiste loest sie aus.
// So aendert sich die Bedienung, aber keine Logik und keine Invariante.
// --------------------------------------------------------------------------- //
const SETTINGS_FIELDS = ['setStyleProfile', 'setSignature', 'setCompanyName', 'setCompanyLogoUrl'];
let settingsBaseline: Record<string, string> = {};

function snapshotSettings(): Record<string, string> {
  const snap: Record<string, string> = {};
  for (const id of SETTINGS_FIELDS) {
    const el = document.getElementById(id) as HTMLInputElement | HTMLTextAreaElement | null;
    snap[id] = el?.value ?? '';
  }
  const cb = document.getElementById('setBrandbarOn') as HTMLInputElement | null;
  snap['setBrandbarOn'] = cb?.checked ? '1' : '';
  return snap;
}

function reflectSettingsChanges(): void {
  const now = snapshotSettings();
  const n = Object.keys(now).filter((k) => now[k] !== settingsBaseline[k]).length;
  const el = document.getElementById('settingsChanges');
  if (el) el.textContent = n === 0 ? 'Keine Änderungen' : `${n} Änderung${n === 1 ? '' : 'en'}`;
}

function restoreSettings(snap: Record<string, string>): void {
  for (const id of SETTINGS_FIELDS) {
    const el = document.getElementById(id) as HTMLInputElement | HTMLTextAreaElement | null;
    if (el) el.value = snap[id] ?? '';
  }
  const cb = document.getElementById('setBrandbarOn') as HTMLInputElement | null;
  if (cb) cb.checked = !!snap['setBrandbarOn'];
}

function selectTab(tabId: string): void {
  const tabs = Array.from(document.querySelectorAll<HTMLElement>('.tabs .tab'));
  for (const t of tabs) {
    const on = t.id === tabId;
    t.setAttribute('aria-selected', on ? 'true' : 'false');
    const sec = document.getElementById(t.dataset.tab || '');
    if (sec) (sec as HTMLElement).hidden = !on;
  }
}

function initSettingsUi(): void {
  const overlay = $('settingsOverlay');
  const gear = $('btnSettings');

  const open = (): void => {
    overlay.hidden = false;
    settingsBaseline = snapshotSettings();
    reflectSettingsChanges();
    (document.getElementById('setStyleProfile') as HTMLTextAreaElement | null)?.focus();
  };
  const close = (): void => {
    overlay.hidden = true;
    gear.focus();
  };

  gear.addEventListener('click', open);
  $('btnSettingsClose').addEventListener('click', close);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !overlay.hidden) close();
  });

  for (const t of Array.from(document.querySelectorAll<HTMLElement>('.tabs .tab'))) {
    t.addEventListener('click', () => selectTab(t.id));
  }

  for (const id of [...SETTINGS_FIELDS, 'setBrandbarOn', 'setCompanyLogoFile']) {
    const el = document.getElementById(id);
    el?.addEventListener('input', reflectSettingsChanges);
    el?.addEventListener('change', reflectSettingsChanges);
  }

  // EIN Speichern fuer alle Tabs: loest die unveraenderten Bestands-Handler aus.
  $('btnSettingsSave').addEventListener('click', () => {
    ($('btnApplyStyle') as HTMLButtonElement).click();
    ($('btnApplySignature') as HTMLButtonElement).click();
    ($('btnApplyBranding') as HTMLButtonElement).click();
    settingsBaseline = snapshotSettings();
    reflectSettingsChanges();
    toast('Einstellungen gespeichert');
  });

  // Verwerfen: Felder auf den Stand beim Oeffnen zuruecksetzen (nichts speichern).
  $('btnSettingsDiscard').addEventListener('click', () => {
    restoreSettings(settingsBaseline);
    reflectSettingsChanges();
    setStatus('Änderungen verworfen.');
  });

  // Zuruecksetzen: leert Stilprofil, Signatur und Branding dauerhaft.
  $('btnSettingsReset').addEventListener('click', () => {
    ($('btnResetStyle') as HTMLButtonElement).click();
    ($('btnResetSignature') as HTMLButtonElement).click();
    ($('btnResetBranding') as HTMLButtonElement).click();
    settingsBaseline = snapshotSettings();
    reflectSettingsChanges();
    toast('Einstellungen zurückgesetzt');
  });

  selectTab('tabStyle');
}

// --------------------------------------------------------------------------- //
// Erster Start (§4.7) und Verfassen-Modus (§4.5)
// --------------------------------------------------------------------------- //
/**
 * Zeigt den Erste-Schritte-Screen, solange NICHTS eingerichtet ist.
 * Bewusst OHNE neuen Speicherzustand: der Zustand wird aus den bestehenden
 * Stores abgeleitet (Stilprofil / Signatur / Branding). „Später" gilt nur fuer
 * diese Sitzung -- sobald etwas eingerichtet ist, verschwindet der Screen von
 * selbst und kommt nie wieder.
 */
function initFirstRun(): void {
  const brand = readBranding();
  const nothingSetUp = !styleProfile && !signature && !(brand.company || brand.logo);
  const box = document.getElementById('firstRun');
  if (!box) return;
  const show = (on: boolean): void => {
    box.hidden = !on;
    pane().classList.toggle('is-firstrun', on);
  };
  show(nothingSetUp);
  $('btnFirstRunSetup').addEventListener('click', () => {
    show(false);
    ($('btnSettings') as HTMLButtonElement).click();
  });
  $('btnFirstRunSkip').addEventListener('click', () => show(false));
}

/**
 * Verfassen-Modus (§4.5): keine eingegangene Mail -> keine Zusammenfassung.
 * Die Hauptaktion heisst dort „Entwurf erstellen". Struktur bleibt sonst gleich.
 * (Die im Spec zusaetzlich beschriebenen Felder „Worum geht es?" / Absicht-Chips /
 * Stichworte waeren neue Funktionen und sind in diesem Schritt ausgenommen.)
 */
function applyComposeMode(): void {
  if (detectedSurface !== 'compose') return;
  const summary = document.getElementById('panelSummary');
  if (summary) summary.hidden = true;
  $('btnCreateDraft').textContent = '✦ Entwurf erstellen';
  const sub = document.getElementById('btnSummary') as HTMLButtonElement | null;
  if (sub) sub.disabled = true;   // ohne eingegangene Mail sinnlos
}

// --------------------------------------------------------------------------- //
// Initialisierung
// --------------------------------------------------------------------------- //
function wireButton(
  id: string,
  handler: () => void | Promise<void>,
  working?: { title: string; sub: string }
): void {
  const btn = $(id) as HTMLButtonElement;
  btn.addEventListener('click', async () => {
    btn.disabled = true;
    if (working) setWorking(true, working.title, working.sub);
    try {
      await handler();
    } catch (e) {
      setError(`Fehler: ${(e as Error).message ?? e}`);
    } finally {
      if (working) setWorking(false);
      btn.disabled = false;
    }
  });
}

Office.onReady((info) => {
  setStatus(`Bereit. Host: ${info.host ?? '(unbekannt)'} | Platform: ${info.platform ?? '(unbekannt)'}`);

  // Theme zuerst: sonst blitzt das helle Standard-Theme im dunklen Outlook auf.
  applyTheme();
  try {
    // Office-Theme-Wechsel zur Laufzeit nachziehen (falls der Client es meldet).
    const mb = Office.context?.mailbox as unknown as {
      addHandlerAsync?: (ev: unknown, h: () => void) => void;
    };
    const ev = (Office.EventType as unknown as { OfficeThemeChanged?: unknown })?.OfficeThemeChanged;
    if (ev && typeof mb?.addHandlerAsync === 'function') mb.addHandlerAsync(ev, applyTheme);
  } catch {
    /* Client kennt das Ereignis nicht -- Fallback bleibt prefers-color-scheme */
  }
  if (typeof matchMedia === 'function') {
    try {
      matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);
    } catch {
      /* aeltere WebViews ohne addEventListener auf MediaQueryList */
    }
  }

  if (info.host !== Office.HostType.Outlook) {
    setError(`Warnung: Unerwarteter Host "${info.host}". Add-in inaktiv.`);
    return;
  }

  // Defensiv gegen Requirement Sets (Floor = Mac). Mailbox 1.1 ist Minimum.
  if (!Office.context.requirements.isSetSupported('Mailbox', '1.1')) {
    $('requirementWarning').style.display = 'block';
  }

  // Backend vorwaermen (fire-and-forget, anonymes /health): weckt die Function App aus
  // dem Cold-Start, bevor die Auto-Zusammenfassung den ersten echten Call macht ->
  // verhindert Cold-Start-Gateway-5xx ("Failed to fetch"). Blockiert die UI nicht.
  warmupBackend();

  detectedSurface = detectSurface();
  $('surfaceInfo').textContent =
    detectedSurface === 'reply' ? 'Modus: Lesen (Antwort)' : 'Modus: Verfassen';

  wireButton('btnCreateDraft', onCreateDraft);
  wireButton('btnSummary', onSummary, {
    title: 'Zusammenfassung wird erstellt …',
    sub: 'Mailtext wird gelesen',
  });
  wireButton('btnCategorize', onCategorize, {
    title: 'Mail wird kategorisiert …',
    sub: 'Kategorie und Dringlichkeit werden bestimmt',
  });
  wireButton('btnExtractTasks', onExtractTasks);
  wireButton('btnGraphTest', onGraphTest);

  initStyleSettings();
  initSignatureSettings();
  initBrandingSettings();
  initSettingsUi();
  // Nach den Stores: der Erste-Start-Screen leitet seinen Zustand aus ihnen ab.
  initFirstRun();
  applyComposeMode();

  renderAuditLog();
  renderCrmAudit();

  // Zusammenfassung direkt einmalig laden (deterministisch, ohne simulierten
  // Klick/Polling). Fire-and-forget: blockiert die Initialisierung nicht.
  // Im Verfassen-Modus gibt es keine eingegangene Mail -> kein Aufruf.
  if (detectedSurface !== 'compose') void autoSummarizeOnce();
});
