/**
 * plannerAssign.ts -- ZUWEISUNG/Weiterleitung erkannter Aufgaben an ANDERE Nutzer via
 * Microsoft Graph (client-seitig, Token A). BEWUSST GETRENNT vom persoenlichen To-Do-Pfad
 * (taskGraph.ts): To Do ist rein persoenlich (keine Fremd-Zuweisung via API) -> Fremd-
 * Zuweisung laeuft ueber Microsoft **Planner** (Assignments) ODER niederschwellig per
 * **Mail-Weiterleitung** (Empfaenger legt selbst an).
 *
 * Leitplanken (verbindlich):
 * - **No-Auto-Assign:** Diese Schicht schlaegt KEINE Person vor und waehlt NICHTS selbst.
 *   Ziel-Plan UND Empfaenger werden vom Aufrufer (UI, nach menschlicher 4-Augen-Bestaetigung
 *   im AssignConfirmationGate) hereingereicht. `createAssignedPlannerTask` wirft, wenn kein
 *   Empfaenger uebergeben wurde -> Defense-in-Depth zusaetzlich zum Gate.
 * - **Least-Privilege / nur DOKUMENTIERT:** Planner-Assignment braucht die delegierten Scopes
 *   `Tasks.ReadWrite` (Planner) + `GroupMember.Read.All` (Mitglieder lesen) bzw. `Group.Read.All`.
 *   Diese sind im Add-in AKTUELL NICHT angefordert (auth.ts) und brauchen Admin-Consent
 *   (User/Azure-Aktion) -> siehe docs/Aufgaben-Zuweisung-Plan-Status.md. Der Pfad ist
 *   vorbereitet, aber bis zur bewussten Scope-Erweiterung + BetrVG-Freigabe inaktiv.
 * - **Token NIE loggen / nie in URL.** Ausschliesslich im Authorization-Header (graphClient.ts).
 * - **Idempotenz/Dedupe** gegen Doppelanlage bei Retry/Doppelklick (reuse aus taskGraph-Muster).
 */
import { graphGetAllPages, graphPost, type GraphRequestOptions } from './graphClient';
import { computeClientKey, type IdempotencyStore } from './taskGraph';

// --------------------------------------------------------------------------- //
// Typen
// --------------------------------------------------------------------------- //

/** Ein Gruppen-/Team-Mitglied (Teilmenge von /groups/{id}/members). Zur MANUELLEN Wahl. */
export interface GroupMember {
  id: string;
  displayName?: string;
  mail?: string;
  userPrincipalName?: string;
}

/** Ein Plan einer Gruppe (Teilmenge von /groups/{id}/planner/plans). Zur MANUELLEN Wahl. */
export interface PlannerPlan {
  id: string;
  title?: string;
}

/** Angelegte + zugewiesene Planner-Task (Teilmenge der Graph-Antwort). */
export interface AssignedPlannerTask {
  id: string;
  title: string;
  planId?: string;
  bucketId?: string;
}

/**
 * Eingabe fuer die zugewiesene Planner-Anlage. `planId`, `title` und `assigneeId` sind
 * Pflicht -- KEINE Auto-Auswahl, KEIN Auto-Assign.
 */
export interface CreateAssignedPlannerTaskInput {
  /** Vom Menschen gewaehlter Ziel-Plan (Pflicht). */
  planId: string;
  /** Aufgaben-Titel (Pflicht). */
  title: string;
  /** Vom Menschen MANUELL gewaehlter Empfaenger (Pflicht, No-Auto-Assign). */
  assigneeId: string;
  /** Optionaler Bucket im Plan. */
  bucketId?: string;
  /** Optionaler, vom Aufrufer vergebener Idempotenz-Schluessel. */
  dedupeKey?: string;
}

/** Ergebnis einer Zuweisung inkl. Dedupe-Information. */
export interface AssignResult {
  task: AssignedPlannerTask;
  /** true = aus dem Idempotenz-Cache zurueckgegeben, KEIN erneuter POST. */
  deduped: boolean;
  /** Der verwendete Idempotenz-Schluessel (kein Token, kein Geheimnis). */
  clientUniqueId: string;
}

// --------------------------------------------------------------------------- //
// Idempotenz / Dedupe (gleiche Semantik wie taskGraph.ts, eigener In-Flight-Scope)
// --------------------------------------------------------------------------- //

function createMemoryStore(): IdempotencyStore {
  const m = new Map<string, string>();
  return {
    get: (k) => (m.has(k) ? (m.get(k) as string) : null),
    set: (k, v) => {
      m.set(k, v);
    },
  };
}

const defaultStore: IdempotencyStore = createMemoryStore();
const inFlight = new Map<string, Promise<unknown>>();

async function dedupedCreate<T>(
  store: IdempotencyStore,
  key: string,
  create: () => Promise<T>
): Promise<{ result: T; deduped: boolean }> {
  const cached = store.get(key);
  if (cached !== null) {
    return { result: JSON.parse(cached) as T, deduped: true };
  }
  const pending = inFlight.get(key) as Promise<{ result: T; deduped: boolean }> | undefined;
  if (pending) {
    return pending;
  }
  const run = (async () => {
    const result = await create();
    store.set(key, JSON.stringify(result));
    return { result, deduped: false };
  })();
  inFlight.set(key, run);
  try {
    return await run;
  } finally {
    inFlight.delete(key);
  }
}

// --------------------------------------------------------------------------- //
// Mitglieder / Plaene lesen (fuer die MANUELLE Auswahl in der UI)
// --------------------------------------------------------------------------- //

/**
 * Liest alle Mitglieder einer Gruppe/eines Teams (paginiert via @odata.nextLink), damit
 * die UI sie zur **manuellen** Empfaengerwahl anzeigen kann. Waehlt selbst NICHTS aus und
 * schlaegt KEINE Person vor.
 *
 * @param token Token A (Graph, `GroupMember.Read.All`/`Group.Read.All`) -- vom Aufrufer beschafft.
 * @param groupId Vom Menschen gewaehlte Gruppe/Team-ID.
 */
export async function listGroupMembers(
  token: string,
  groupId: string,
  options?: GraphRequestOptions
): Promise<GroupMember[]> {
  const gid = groupId?.trim();
  if (!gid) {
    throw new Error('groupId fehlt — die Gruppe muss vom Menschen gewaehlt werden.');
  }
  // $select minimiert die Personendaten (DSGVO-Datenminimierung).
  const path = `/groups/${encodeURIComponent(gid)}/members?$select=id,displayName,mail,userPrincipalName`;
  return graphGetAllPages<GroupMember>(token, path, options);
}

/**
 * Liest alle Plaene einer Gruppe (paginiert) zur **manuellen** Ziel-Plan-Auswahl.
 *
 * @param token Token A (Graph, `Tasks.ReadWrite` fuer Planner) -- vom Aufrufer beschafft.
 * @param groupId Vom Menschen gewaehlte Gruppe/Team-ID.
 */
export async function listGroupPlans(
  token: string,
  groupId: string,
  options?: GraphRequestOptions
): Promise<PlannerPlan[]> {
  const gid = groupId?.trim();
  if (!gid) {
    throw new Error('groupId fehlt — die Gruppe muss vom Menschen gewaehlt werden.');
  }
  return graphGetAllPages<PlannerPlan>(
    token,
    `/groups/${encodeURIComponent(gid)}/planner/plans`,
    options
  );
}

// --------------------------------------------------------------------------- //
// Planner-Task MIT Assignment anlegen (nach 4-Augen-Freigabe + manueller Empfaengerwahl)
// --------------------------------------------------------------------------- //

/**
 * Baut den Planner-`assignments`-Block fuer GENAU EINEN, vom Menschen gewaehlten Empfaenger.
 * Der `orderHint` " !" ist der von Graph empfohlene Default fuer eine neue Zuweisung.
 * Exportiert fuer den headless Proof (Shape-Pruefung ohne echtes Graph).
 */
export function buildAssignments(assigneeId: string): Record<string, unknown> {
  const id = assigneeId?.trim();
  if (!id) {
    throw new Error(
      'assigneeId fehlt — der Empfaenger muss vom Menschen MANUELL gewaehlt werden ' +
        '(No-Auto-Assign, BetrVG §87).'
    );
  }
  return {
    [id]: { '@odata.type': '#microsoft.graph.plannerAssignment', orderHint: ' !' },
  };
}

/**
 * Legt eine Planner-Task an und weist sie dem **vom Menschen gewaehlten** Empfaenger zu
 * (`POST /planner/tasks` mit `assignments`). Idempotent gegen Retry/Doppelklick.
 *
 * ⚠️ Aufruf NUR aus `AssignConfirmationGate.create(...)` heraus (Vier-Augen / No-Auto-Assign).
 * Zusaetzliche Transport-seitige Absicherung: fehlt `assigneeId`, wird hart geworfen -> es
 * ist technisch unmoeglich, hierueber ohne manuell gewaehlten Empfaenger zuzuweisen.
 *
 * @param token Token A (Graph, `Tasks.ReadWrite`).
 * @param input planId + title + assigneeId Pflicht; bucketId/dedupeKey optional.
 * @throws Error bei fehlender planId/title/assigneeId (keine Auto-Auswahl, kein Auto-Assign).
 * @throws GraphError bei nicht-2xx (Status erhalten, kein Token im Text).
 */
export async function createAssignedPlannerTask(
  token: string,
  input: CreateAssignedPlannerTaskInput,
  deps: { store?: IdempotencyStore; options?: GraphRequestOptions } = {}
): Promise<AssignResult> {
  const planId = input.planId?.trim();
  if (!planId) {
    throw new Error('planId fehlt — der Ziel-Plan muss vom Menschen gewaehlt werden.');
  }
  const title = input.title?.trim();
  if (!title) {
    throw new Error('title fehlt — Aufgaben-Titel ist Pflicht.');
  }
  const assigneeId = input.assigneeId?.trim();
  if (!assigneeId) {
    throw new Error(
      'assigneeId fehlt — der Empfaenger muss vom Menschen MANUELL gewaehlt werden ' +
        '(No-Auto-Assign, BetrVG §87).'
    );
  }

  const store = deps.store ?? defaultStore;
  // Empfaenger in den Idempotenz-Schluessel: gleiche Aufgabe an andere Person = neue Zuweisung.
  const clientUniqueId =
    input.dedupeKey?.trim() || computeClientKey(planId, title, `${assigneeId}|${input.bucketId ?? ''}`);

  const body: Record<string, unknown> = {
    planId,
    title,
    assignments: buildAssignments(assigneeId),
  };
  if (input.bucketId) {
    body.bucketId = input.bucketId;
  }

  const { result, deduped } = await dedupedCreate<AssignedPlannerTask>(store, clientUniqueId, () =>
    graphPost<AssignedPlannerTask>(token, '/planner/tasks', body, deps.options)
  );
  return { task: result, deduped, clientUniqueId };
}

// --------------------------------------------------------------------------- //
// Leichte Variante: Mail-Weiterleitung (KEINE systemseitige Personendaten-Zuweisung)
// --------------------------------------------------------------------------- //

/**
 * Beschreibung einer Aufgaben-WEITERLEITUNG per Mail. Die niederschwellige Variante ohne
 * Planner/breitere Scopes: statt die Person systemseitig zuzuweisen, wird die Aufgabe/der
 * Beleg an sie WEITERGELEITET -- sie legt selbst an. Es findet KEINE systemseitige
 * Personendaten-Zuweisung statt (BetrVG-/DSGVO-schonend).
 */
export interface ForwardDescriptor {
  /** Empfaenger-Mailadresse (vom Menschen MANUELL gewaehlt). */
  to: string;
  /** Betreff der Weiterleitung. */
  subject: string;
  /** Kurzer Hinweistext (Aufgabe/Beleg-Referenz) -- der Aufrufer haelt Klartext minimal. */
  body: string;
}

/**
 * Baut einen ForwardDescriptor fuer die UI (die ihn per Office.js an
 * `Office.context.mailbox.item.displayReplyForm`/eine neue Nachricht reicht -- KEIN Auto-Send:
 * der Mensch versendet). Reine Funktion (kein Office/DOM) -> headless beweisbar.
 *
 * @throws Error wenn kein Empfaenger gewaehlt wurde (auch hier keine Auto-Auswahl).
 */
export function buildForwardDescriptor(
  toEmail: string,
  taskTitle: string,
  note?: string
): ForwardDescriptor {
  const to = toEmail?.trim();
  if (!to) {
    throw new Error('Empfaenger-Mailadresse fehlt — bitte MANUELL waehlen (keine Auto-Auswahl).');
  }
  const title = taskTitle?.trim();
  if (!title) {
    throw new Error('Aufgaben-Titel fehlt.');
  }
  const noteLine = note?.trim() ? `\n\nHinweis: ${note.trim()}` : '';
  return {
    to,
    subject: `Aufgabe zur Uebernahme: ${title}`,
    body:
      `Bitte diese Aufgabe uebernehmen und selbst in To Do/Planner anlegen:\n\n` +
      `- ${title}${noteLine}`,
  };
}
