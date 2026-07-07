/// <reference types="@types/office-js" />
import { testGraph, acquireGraphToken, acquireMailReadToken } from './auth';
import {
  callDraft,
  callCategorize,
  callSummary,
  callTasks,
  callStyleProfile,
  warmupBackend,
  type DraftResponse,
  type DraftVariant,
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
  stripSignature,
  extractSignatureFromSent,
} from './signature';
import {
  buildKiBadge,
  buildCategoryBadge,
  renderVariantsList,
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

function plainTextToHtml(text: string): string {
  return escapeHtml(text).replace(/\n/g, '<br>');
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
    displayReplyForm?: (html: string) => void;
    body?: {
      setAsync: (
        data: string,
        opts: { coercionType: Office.CoercionType },
        cb: (r: Office.AsyncResult<void>) => void
      ) => void;
    };
  };

  if (detectedSurface === 'reply' && typeof item.displayReplyForm === 'function') {
    item.displayReplyForm(html);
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
// Editor / Freigabe-Gate-Verdrahtung
// --------------------------------------------------------------------------- //
function getEditor(): HTMLTextAreaElement {
  return $('draftEditor') as HTMLTextAreaElement;
}

/** Setzt Editor-Text und meldet ihn dem Gate als "noch nicht freigegeben". */
function setEditorText(text: string): void {
  const editor = getEditor();
  editor.value = text;
  onEditorChanged();
}

/**
 * Laedt einen GENERIERTEN Entwurf in den Editor und haengt IMMER die hinterlegte
 * Signatur an (verbatim). So uebernimmt der Entwurf stets die bisherige Signatur;
 * der Nutzer prueft das Gesamtergebnis (inkl. Signatur) vor der Freigabe.
 */
function setDraftText(text: string): void {
  setEditorText(appendSignature(text, signature));
}

/** Jede Aenderung widerruft die Freigabe (Default ueberspringt Freigabe nie). */
function onEditorChanged(): void {
  gate.setPending(getEditor().value);
  reflectApprovalState();
}

function reflectApprovalState(): void {
  const approved = gate.isApproved();
  // Ein-Klick-Freigabe: kein separater Insert-Button mehr. Die technische Durchsetzung
  // (No-Auto-Send-Invariante) liegt unveraendert in gate.insert() (fourEyes.ts).
  $('approvalHint').textContent = approved
    ? 'Freigegeben und in die Antwort eingefuegt.'
    : 'Bitte Entwurf pruefen — ein Klick gibt frei UND fuegt in die Antwort ein.';
}

function renderAuditLog(): void {
  const entries = gate
    .getAuditLog()
    .map((r) => renderAuditEntry(r.approver, r.timestampIso, r.surface))
    .join('');
  $('auditLog').innerHTML = entries || '<li class="muted">Noch keine Freigabe protokolliert.</li>';
}

// --------------------------------------------------------------------------- //
// Aktionen
// --------------------------------------------------------------------------- //
async function onCreateDraft(): Promise<void> {
  setError('');
  setStatus('Lese Mail und erstelle KI-Entwurf …');
  const mail = await readCurrentMail();
  const draft = await callDraft({
    mail,
    options: readOptions('reply'),
    stil_profil: styleProfile || undefined,
    signatur_vorhanden: signature ? true : undefined,
  });
  lastDraft = draft;
  renderDraftResult(draft);
  setStatus('Entwurf erstellt. Variante waehlen, pruefen, freigeben.');
}

function renderDraftResult(draft: DraftResponse): void {
  // KI-Kennzeichnung (EU AI Act) -- Pflicht: /draft-Ausgabe IST KI-generiert, daher
  // Badge erzwingen (alwaysShow), unabhaengig vom evtl. fehlenden/falschen Flag (Defense-in-Depth).
  $('kiBadge').innerHTML = buildKiBadge(draft.ki_generiert, true);
  $('catBadge').innerHTML = buildCategoryBadge(draft.kategorie, draft.dringlichkeit);

  const varianten: DraftVariant[] = draft.varianten.length
    ? draft.varianten
    : [{ betreff: draft.betreff, antwort: draft.antwort }];
  $('variants').innerHTML = renderVariantsList(varianten);

  // Varianten-Auswahl verdrahten.
  $('variants')
    .querySelectorAll<HTMLButtonElement>('.variant-btn')
    .forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = parseInt(btn.dataset.variantIndex ?? '0', 10);
        const v = varianten[idx];
        if (v) setDraftText(v.antwort);
        $('draftArea').style.display = 'block';
      });
    });

  // Default: erste Variante in den Editor laden (aber NICHT freigegeben).
  // setDraftText haengt die bestehende Signatur an (immer uebernehmen).
  setDraftText(varianten[0]?.antwort ?? '');
  $('draftArea').style.display = 'block';
}

async function onImprove(): Promise<void> {
  setError('');
  const current = getEditor().value.trim();
  if (!current) {
    setError('Kein Text zum Verbessern. Bitte zuerst einen Entwurf eingeben oder erstellen.');
    return;
  }
  setStatus('Verbessere den aktuellen Text …');
  const mail = await readCurrentMail();
  // Signatur VOR dem Verbessern abtrennen: die KI ueberarbeitet nur den Rumpf,
  // die verbatim-Signatur wird danach wieder angehaengt (nie umformuliert).
  const rumpf = stripSignature(current, signature);
  const draft = await callDraft({
    mail,
    options: readOptions('improve'),
    nutzer_text: rumpf,
    stil_profil: styleProfile || undefined,
    signatur_vorhanden: signature ? true : undefined,
  });
  const improved = draft.varianten[0]?.antwort ?? draft.antwort;
  // Verbesserter Text IST KI-generiert -> Badge erzwingen (Defense-in-Depth, EU AI Act).
  $('kiBadge').innerHTML = buildKiBadge(draft.ki_generiert, true);
  setDraftText(improved);
  setStatus('Verbesserter Entwurf geladen. Bitte pruefen und freigeben.');
}

async function onSummary(): Promise<void> {
  setError('');
  setStatus('Erstelle Zusammenfassung …');
  const mail = await readCurrentMail();
  const summary = await callSummary({
    thread: [{ von: mail.von, betreff: mail.betreff, datum: '', body: mail.body }],
    sprache: ($('optSprache') as HTMLSelectElement).value,
  });
  const kernpunkte = summary.kernpunkte.map((k) => `<li>${escapeHtml(k)}</li>`).join('');
  // Zusammenfassung IST KI-generiert -> Badge erzwingen (Defense-in-Depth, EU AI Act).
  $('summaryPanel').innerHTML =
    `${buildKiBadge(summary.ki_generiert, true)}` +
    `<p>${escapeHtml(summary.zusammenfassung)}</p>` +
    (kernpunkte ? `<ul>${kernpunkte}</ul>` : '');
  $('summaryPanel').style.display = 'block';
  setStatus('Zusammenfassung erstellt.');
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

/**
 * Ein-Klick-Vier-Augen-Freigabe: der Klick IST die explizite menschliche Freigabe UND
 * fuegt den Entwurf direkt in die Outlook-Antwort ein. KEIN Auto-Versand -- der finale
 * „Senden"-Klick bleibt in Outlook beim Nutzer. Die Invariante bleibt technisch erzwungen:
 * gate.approve() (Freigabe protokollieren) + gate.insert() (wirft ohne gueltige Freigabe).
 */
async function onApproveAndInsert(): Promise<void> {
  setError('');
  const text = getEditor().value;
  if (!text.trim()) {
    setError('Leerer Entwurf kann nicht freigegeben werden.');
    return;
  }
  const profile = Office.context.mailbox.userProfile;
  const approver = profile?.displayName || profile?.emailAddress || 'unbekannter Nutzer';
  try {
    gate.approve(approver, text, detectedSurface);
    const record = await gate.insert(insertIntoOutlook, text);
    reflectApprovalState();
    renderAuditLog();
    setStatus(
      `Freigegeben von ${record.approver} und in die Antwort eingefuegt. ` +
        'Bitte in Outlook final pruefen und selbst senden.'
    );
  } catch (e) {
    setError(`Freigabe/Einfuegen fehlgeschlagen: ${(e as Error).message}`);
    reflectApprovalState();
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
  const mail = await readCurrentMail();
  const resp = await callTasks({ mail });
  renderTaskProposalsUi(resp);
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
    reflectStyleStatus();
    setStatus(styleProfile
      ? 'Schreibstil-Profil gespeichert. Es wirkt ab der naechsten KI-Antwort.'
      : 'Leeres Profil gespeichert — Standard-Stil aktiv.');
  });
  $('btnResetStyle').addEventListener('click', () => {
    styleProfile = '';
    ta.value = '';
    styleStore.persist('');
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
    reflectSignatureStatus();
    setStatus(signature
      ? 'Signatur gespeichert. Sie wird ab dem naechsten KI-Entwurf angehaengt.'
      : 'Signatur entfernt — Entwuerfe enden ohne Signatur.');
  });
  $('btnResetSignature').addEventListener('click', () => {
    signature = '';
    ta.value = '';
    signatureStore.persist('');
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
// Initialisierung
// --------------------------------------------------------------------------- //
function wireButton(id: string, handler: () => void | Promise<void>): void {
  const btn = $(id) as HTMLButtonElement;
  btn.addEventListener('click', async () => {
    btn.disabled = true;
    try {
      await handler();
    } catch (e) {
      setError(`Fehler: ${(e as Error).message ?? e}`);
    } finally {
      btn.disabled = false;
      reflectApprovalState();
    }
  });
}

Office.onReady((info) => {
  setStatus(`Bereit. Host: ${info.host ?? '(unbekannt)'} | Platform: ${info.platform ?? '(unbekannt)'}`);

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
  wireButton('btnImprove', onImprove);
  wireButton('btnSummary', onSummary);
  wireButton('btnCategorize', onCategorize);
  wireButton('btnApprove', onApproveAndInsert);
  wireButton('btnExtractTasks', onExtractTasks);
  wireButton('btnGraphTest', onGraphTest);

  getEditor().addEventListener('input', onEditorChanged);

  initStyleSettings();
  initSignatureSettings();

  onEditorChanged();
  renderAuditLog();
  renderCrmAudit();
});
