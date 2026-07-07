/**
 * eventCategorizeRuntime.ts -- Office.js-Anbindung der ereignisbasierten
 * Auto-Kategorisierung (LaunchEvents). Traegt KEINE Fachlogik: das Mapping und die
 * Uebergangsregeln kommen aus der reinen, getesteten eventCategorize.ts.
 *
 * Diese Datei laeuft in der EVENT-RUNTIME des Add-ins (nicht in der Task-Pane) und
 * wird NUR im echten Outlook (New Outlook Windows / Web) ausgefuehrt -> sie ist NICHT
 * headless beweisbar. Der funktionale Nachweis liegt daher auf eventCategorize.ts.
 *
 * Registrierung: siehe Ende der Datei (Office.actions.associate). Die zugehoerigen
 * Manifest-Runtime-Eintraege sind in docs/Auto-Kategorisierung-Plan-Status.md
 * vorbereitet (Koordinator-Merge), damit die geteilten Manifest-Templates hier
 * nicht umgebaut werden.
 *
 * Invarianten:
 *   - KI-Kennzeichnung: gesetzte Kategorien tragen den KI-Praefix (eventCategorize.ts).
 *   - Kein Ueberschreiben manueller Kategorien (computeCategoriesToAdd/-Transition).
 *   - No-Auto-Send: der OnMessageSend-Handler BLOCKIERT/AENDERT den Versand NIE
 *     (event.completed({ allowEvent: true })). Er passt nur die Kategorie an.
 *   - Token/Claims werden nie geloggt (backendClient kapselt den Token-Pfad).
 */

import {
  mapCategorizeToCategory,
  nextCategoryAfterSend,
  computeCategoriesToAdd,
  computeMasterCategoriesToCreate,
  computeTransition,
  masterCategories,
  type MasterCategoryDef,
} from './eventCategorize';
import { callCategorize, type MailIn } from './backendClient';

/** Categories-API (item.categories / masterCategories) verlangt Mailbox 1.8. */
const CATEGORIES_REQUIREMENT = { set: 'Mailbox', version: '1.8' } as const;

function categoriesSupported(): boolean {
  try {
    return Office.context.requirements.isSetSupported(
      CATEGORIES_REQUIREMENT.set,
      CATEGORIES_REQUIREMENT.version
    );
  } catch {
    return false;
  }
}

// --------------------------------------------------------------------------- //
// Kleine Promise-Wrapper um die callback-basierten Office-APIs
// --------------------------------------------------------------------------- //
function pGet<T>(fn: (cb: (r: Office.AsyncResult<T>) => void) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    fn((r) => {
      if (r.status === Office.AsyncResultStatus.Succeeded) resolve(r.value);
      else reject(new Error(r.error?.message ?? 'Office-Async fehlgeschlagen'));
    });
  });
}

function pVoid(fn: (cb: (r: Office.AsyncResult<void>) => void) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    fn((r) => {
      if (r.status === Office.AsyncResultStatus.Succeeded) resolve();
      else reject(new Error(r.error?.message ?? 'Office-Async fehlgeschlagen'));
    });
  });
}

/** Liest die aktuelle Mail defensiv (Betreff/Absender/Body als Text). */
async function readItem(): Promise<MailIn> {
  const item = Office.context.mailbox.item as unknown as {
    subject?: string;
    from?: { emailAddress?: string };
    body?: {
      getAsync: (c: Office.CoercionType, cb: (r: Office.AsyncResult<string>) => void) => void;
    };
  };
  const betreff = item?.subject ?? '';
  const von = item?.from?.emailAddress ?? '';
  let body = '';
  if (item?.body?.getAsync) {
    body = await pGet<string>((cb) => item.body!.getAsync(Office.CoercionType.Text, cb));
  }
  return { von, betreff, body };
}

/**
 * Legt fehlende KI-Master-Kategorien idempotent an (masterCategories.addAsync).
 * Liest zuerst die vorhandenen -> ergaenzt nur die fehlenden.
 */
async function ensureMasterCategories(): Promise<void> {
  const mc = Office.context.mailbox.masterCategories;
  const existing = await pGet<Office.CategoryDetails[]>((cb) => mc.getAsync(cb));
  const existingNames = (existing || []).map((c) => c.displayName);
  const missing = computeMasterCategoriesToCreate(existingNames);
  if (missing.length === 0) return;
  const toAdd: Office.CategoryDetails[] = missing.map((d) => ({
    displayName: d.displayName,
    // Office.js erwartet den CategoryColor-Enum-Wert; die Preset-Strings sind identisch.
    color: d.officeColor as unknown as Office.MailboxEnums.CategoryColor,
  }));
  await pVoid((cb) => mc.addAsync(toAdd, cb));
}

async function getItemCategories(): Promise<string[]> {
  const cats = Office.context.mailbox.item?.categories;
  if (!cats) return [];
  const details = await pGet<Office.CategoryDetails[]>((cb) => cats.getAsync(cb));
  return (details || []).map((c) => c.displayName);
}

// --------------------------------------------------------------------------- //
// Funktion A -- Auto-Set bei Eingang (LaunchEvent OnNewMessageReceived)
// --------------------------------------------------------------------------- //
export async function onNewMessageReceived(event: Office.AddinCommands.Event): Promise<void> {
  try {
    if (!categoriesSupported()) return; // defensiv: aeltere Clients ohne Categories-API

    const mail = await readItem();
    const res = await callCategorize({ mail, sprache: 'de' });
    const desired: MasterCategoryDef = mapCategorizeToCategory(res);

    await ensureMasterCategories();

    const existing = await getItemCategories();
    const toAdd = computeCategoriesToAdd(existing, desired); // [] wenn schon KI-triagiert
    if (toAdd.length > 0) {
      await pVoid((cb) => Office.context.mailbox.item!.categories.addAsync(toAdd, cb));
    }
  } catch {
    // Ereignis-Handler duerfen NIE haengen bleiben -- Fehler bewusst schlucken.
    // (Kein Token/Inhalt ins Log; Diagnose spaeter ueber Backend-Telemetrie.)
  } finally {
    event.completed();
  }
}

// --------------------------------------------------------------------------- //
// Funktion B -- Auto-Change nach Bearbeitung (LaunchEvent OnMessageSend, Smart Alerts)
// --------------------------------------------------------------------------- //
/**
 * Optionaler Graph-Updater fuer die URSPRUNGS-Mail. OnMessageSend feuert auf dem
 * AUSGEHENDEN (Compose-)Item -- die Kategorie der eingegangenen Original-Mail laesst
 * sich nur ueber Microsoft Graph (conversationId -> Nachricht -> PATCH categories)
 * aendern. Das braucht den Graph-Scope Mail.ReadWrite und ist Koordinator-/M365-gated
 * (dokumentiert in docs/Auto-Kategorisierung-Plan-Status.md). Ohne konfigurierten
 * Updater wird der Uebergang NUR berechnet und nicht scharf geschrieben.
 */
export type OriginalCategoryUpdater = (plan: {
  toRemove: string[];
  toAdd: string[];
}) => Promise<void>;

let originalCategoryUpdater: OriginalCategoryUpdater | null = null;

/** Setzt den (Graph-)Updater fuer die Original-Mail. Standard: nicht konfiguriert. */
export function configureOriginalCategoryUpdater(updater: OriginalCategoryUpdater | null): void {
  originalCategoryUpdater = updater;
}

export async function onMessageSend(event: Office.AddinCommands.Event): Promise<void> {
  try {
    if (!categoriesSupported()) return;

    // Heuristik "Rueckantwort erwartet": im MVP konservativ false (kein Blockieren,
    // keine Ueberinterpretation). Feinregeln (Fragezeichen/Frist im Text) spaeter.
    const target = nextCategoryAfterSend(null, { erwarteRueckantwort: false });

    if (originalCategoryUpdater) {
      // Uebergang auf der URSPRUNGS-Mail (via Graph). Nur KI-Kategorien werden ersetzt.
      const existing = await getOriginalCategoriesViaGraph();
      const plan = computeTransition(existing, target);
      if (plan.toRemove.length > 0 || plan.toAdd.length > 0) {
        await originalCategoryUpdater(plan);
      }
    }
  } catch {
    /* Uebergang darf den Versand nie stoeren -- Fehler schlucken. */
  } finally {
    // No-Auto-Send-Invariante: Versand IMMER zulassen, nie blockieren/veraendern.
    event.completed({ allowEvent: true });
  }
}

/**
 * Platzhalter fuer den Graph-Lookup der Original-Kategorien (conversationId). Wird erst
 * mit konfiguriertem Updater + Graph-Scope scharf. Standard: leere Liste (kein Effekt).
 */
async function getOriginalCategoriesViaGraph(): Promise<string[]> {
  return [];
}

// --------------------------------------------------------------------------- //
// Registrierung in der Event-Runtime (nur im echten Office ausfuehren)
// --------------------------------------------------------------------------- //
// Guard: In Node/Headless existiert `Office` nicht -> KEINE Registrierung, damit die
// Datei importierbar bleibt, ohne die Runtime zu benoetigen.
export function registerHandlers(): void {
  const g = globalThis as unknown as { Office?: { actions?: { associate?: Function } } };
  if (g.Office?.actions?.associate) {
    g.Office.actions.associate('onNewMessageReceived', onNewMessageReceived);
    g.Office.actions.associate('onMessageSend', onMessageSend);
  }
}

// Bei echter Ausfuehrung in der Event-Runtime registrieren; im Node-Proof No-Op.
try {
  const g = globalThis as unknown as { Office?: unknown };
  if (g.Office) registerHandlers();
} catch {
  /* ignore */
}
