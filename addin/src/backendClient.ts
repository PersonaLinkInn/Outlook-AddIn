/**
 * backendClient.ts -- HTTP-Aufrufe an das EU-Backend (/draft, /summary, /categorize).
 *
 * Vertraege gespiegelt aus backend/schemas.py (Phase 1). Felder/Enums sind verbindlich.
 *
 * Auth-Pfad (Token-Contract / Phase-2-Auftrag §3):
 *   - isBackendAppConfigured() == false (Platzhalter, Dev): Aufruf OHNE Authorization-
 *     Header gegen ein lokal mit AUTH_DISABLED=true gestartetes Backend. Macht den MVP
 *     ohne Azure-Deploy testbar.
 *   - isBackendAppConfigured() == true (WS-3 lieferte BACKEND_APP_ID): getBackendToken()
 *     holen und als `Authorization: Bearer <token>` ueber HTTPS senden.
 *
 * Token-Hygiene (DSGVO/Secrets): Das Token wird NIE geloggt, NIE in eine URL gepackt,
 * NIE persistiert. `auth.ts` wird nur LAZY importiert (dynamic import), damit der
 * Dev-Pfad ohne MSAL/Browser laeuft und headless testbar bleibt.
 */

import { isBackendAppConfigured } from './authConfig';
import { BACKEND_BASE_URL } from './backendConfig';

// --------------------------------------------------------------------------- //
// Request-/Response-Typen (Spiegel von backend/schemas.py)
// --------------------------------------------------------------------------- //
export type Ton = 'sachlich' | 'freundlich' | 'knapp' | 'förmlich';
export type Laenge = 'kurz' | 'mittel' | 'lang';
export type Mode = 'reply' | 'improve';

export interface MailIn {
  von: string;
  betreff: string;
  body: string;
}

export interface DraftOptions {
  ton: Ton;
  laenge: Laenge;
  sprache: string;
  varianten: number; // 1..3
  mode: Mode;
}

export interface DraftRequest {
  mail: MailIn;
  options: DraftOptions;
  nutzer_text?: string; // Pflicht-Quelle fuer mode=improve
  /** Schreibstil-Profil (Einstellung, anonymisiert) -- wirkt nur auf die Formulierung. */
  stil_profil?: string;
  /** True, wenn das Add-in eine echte Signatur anhaengt -> Engine erzeugt keinen eigenen Abschluss. */
  signatur_vorhanden?: boolean;
}

export interface DraftVariant {
  betreff: string;
  antwort: string;
}

export interface DraftResponse {
  ki_generiert: boolean;
  mode: string;
  ton: string;
  laenge: string;
  sprache: string;
  kategorie: string;
  dringlichkeit: string;
  antwort_noetig: boolean;
  zusammenfassung: string[];
  varianten: DraftVariant[];
  betreff: string;
  antwort: string;
}

export interface CategorizeRequest {
  mail: MailIn;
  sprache: string;
}

export interface CategorizeResponse {
  ki_generiert: boolean;
  kategorie: string;
  dringlichkeit: string;
  antwort_noetig: boolean;
  labels: string[];
}

export interface ThreadMessage {
  von: string;
  betreff: string;
  datum: string;
  body: string;
}

export interface SummaryRequest {
  thread: ThreadMessage[];
  sprache: string;
}

export interface SummaryResponse {
  ki_generiert: boolean;
  sprache: string;
  zusammenfassung: string;
  kernpunkte: string[];
  antwortoptionen: string[];
}

// --- /tasks (Phase 3, WS3-3) -------------------------------------------------
// Spiegel von backend/schemas.py TasksRequest/TasksResponse/TaskItem.
// Extraktion = Backend/Engine (LLM, gegroundet). Anlage passiert NICHT hier,
// sondern client-seitig via Graph (taskGraph.ts) nach 4-Augen-Bestaetigung.

export interface TasksRequest {
  mail: MailIn;
}

export interface TaskItem {
  /** Aufgaben-Titel (Pflicht). */
  titel: string;
  /** Faelligkeit als ISO-String oder null (nie geraten — engine-Guardrail). */
  faelligkeit?: string | null;
  /** Im MVP hart null (keine KI-Personen-Zuweisung; BetrVG §87). */
  zuweisung_vorschlag?: string | null;
  /** Textbeleg/Quelle aus der Mail (Grounding-Nachweis). */
  quelle: string;
}

export interface TasksResponse {
  ki_generiert: boolean;
  tasks: TaskItem[];
  status: string; // "ok" | "stub" | ...
  hinweis: string;
}

// --- /style-profile (T15) ----------------------------------------------------
// Spiegel von backend/schemas.py StyleProfileRequest/StyleProfileResponse.
// `samples` = bereits client-seitig ANONYMISIERTE gesendete Mail-Texte
// (styleAnalysis.ts). Das Backend/die Engine sehen nie ein rohes Postfach.

export interface StyleProfileRequest {
  samples: string[];
  sprache?: string;
}

export interface StyleProfileResponse {
  ki_generiert: boolean;
  stil_profil: string;
  analysierte: number;
}

// --- /settings (L2-Grundlage: best-effort Server-Sync der Nutzer-Einstellungen) ---
// Spiegel von backend/schemas.py StyleSettingsRequest/StyleSettingsResponse.
// Wenn der Nutzer sein Schreibstil-Profil oder seine Signatur speichert (Roaming/
// localStorage bleibt die PRIMAERE Quelle), wird beides ZUSAETZLICH an das Backend
// gespiegelt, damit der Server es kennt. Der Sync ist rein additiv, offline-tolerant
// und darf die UI NIE blockieren. Feldnamen sind verbindlich EXAKT `stil_profil`/
// `signatur`; BEIDE Felder werden immer mitgesendet (ggf. leer).
export interface StyleSettingsRequest {
  stil_profil: string;
  signatur: string;
}

export interface StyleSettingsResponse {
  stil_profil: string;
  signatur: string;
}

/** Testbarkeit: erlaubt Injektion von fetch und der Token-Beschaffung in Proofs. */
export interface BackendDeps {
  fetchImpl?: typeof fetch;
  /** Override fuer die Token-Beschaffung (Default: lazy import aus ./auth). */
  getToken?: () => Promise<string>;
  /** Override fuer die Konfig-Pruefung (Default: isBackendAppConfigured aus ./authConfig). */
  backendConfigured?: () => boolean;
  /** Override der Basis-URL (Default: BACKEND_BASE_URL). */
  baseUrl?: string;
  /** Backoff-Delays (ms) fuer den Transient-Retry. Default: DEFAULT_RETRY_DELAYS_MS.
   *  In Tests auf [0,0,0] setzen, um ohne echtes Warten zu pruefen. */
  retryDelaysMs?: number[];
}

class BackendError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string
  ) {
    super(message);
    this.name = 'BackendError';
  }
}

/** Kurzes Warten; 0 ms -> synchron aufgeloest (keine unnoetige Makrotask in Tests). */
function sleep(ms: number): Promise<void> {
  return ms > 0 ? new Promise((resolve) => setTimeout(resolve, ms)) : Promise.resolve();
}

/** Default-Backoff fuer transiente Fehler (Cold-Start/Gateway): 3 Retries nach dem 1. Versuch. */
const DEFAULT_RETRY_DELAYS_MS = [800, 2000, 4000];

/**
 * fetch mit Retry NUR bei TRANSIENTEN Fehlern:
 *   - abgewiesener fetch (Netzwerk/TypeError "Failed to fetch") -> haeufig Cold-Start-Gateway
 *   - HTTP 5xx (502/503/504 z. B. waehrend Scale-from-zero der Function App)
 * KEIN Retry bei 4xx: 401/403/422 sind deterministisch/fachlich und aendern sich nicht.
 * Der Backoff gibt der Function App Zeit, aus dem Cold-Start hochzufahren.
 */
async function fetchWithRetry(
  fetchImpl: typeof fetch,
  url: string,
  init: RequestInit,
  delaysMs: number[]
): Promise<Response> {
  let lastError: unknown;
  for (let attempt = 0; attempt <= delaysMs.length; attempt++) {
    try {
      const res = await fetchImpl(url, init);
      if (res.status >= 500 && attempt < delaysMs.length) {
        await sleep(delaysMs[attempt]);
        continue;
      }
      return res;
    } catch (e) {
      lastError = e; // Netzwerkfehler ("Failed to fetch") -> transient, erneut versuchen.
      if (attempt < delaysMs.length) {
        await sleep(delaysMs[attempt]);
        continue;
      }
      throw e;
    }
  }
  throw lastError; // fuer TS-Vollstaendigkeit; praktisch unerreichbar
}

/**
 * Warm-up: weckt das EU-Backend (Function App, Flex Consumption skaliert von 0) mit einem
 * anonymen GET /health, damit der ERSTE echte Call (Auto-Zusammenfassung) nicht in einen
 * Cold-Start-Gateway-5xx laeuft ("Failed to fetch"). Fire-and-forget, KEIN Token noetig:
 * jeder Fehler wird bewusst geschluckt -- das Warm-up darf die UI nie stoeren oder blockieren.
 */
export function warmupBackend(deps: BackendDeps = {}): void {
  const fetchImpl = deps.fetchImpl ?? fetch;
  const baseUrl = deps.baseUrl ?? BACKEND_BASE_URL;
  try {
    void fetchImpl(`${baseUrl}/health`, { method: 'GET' }).catch(() => {
      /* Warm-up-Fehler bewusst ignorieren */
    });
  } catch {
    /* synchroner Fehler (fetch nicht verfuegbar) -- ignorieren */
  }
}

/**
 * Generischer JSON-Call (GET/POST/PUT). Setzt den Authorization-Header NUR im
 * konfigurierten Pfad. Transienter Retry (Netzwerk/5xx) via fetchWithRetry
 * (Cold-Start-Absicherung). Wirft `BackendError` bei nicht-2xx (mit strukturierter
 * Backend-Fehlermeldung, falls vorhanden). `body === undefined` -> Request OHNE Body
 * (z. B. GET); dann wird auch kein Content-Type gesetzt.
 */
async function requestJson<TReq, TRes>(
  method: 'GET' | 'POST' | 'PUT',
  path: string,
  body: TReq | undefined,
  deps: BackendDeps = {}
): Promise<TRes> {
  const fetchImpl = deps.fetchImpl ?? fetch;
  const baseUrl = deps.baseUrl ?? BACKEND_BASE_URL;
  const configured = (deps.backendConfigured ?? isBackendAppConfigured)();

  const hasBody = body !== undefined;
  const headers: Record<string, string> = {};
  if (hasBody) headers['Content-Type'] = 'application/json';

  if (configured) {
    // Scharfer Pfad: Token holen und als Bearer senden. Token wird NICHT geloggt.
    const getToken =
      deps.getToken ??
      (async () => {
        const mod = await import('./auth');
        return mod.getBackendToken();
      });
    let token: string;
    try {
      token = await getToken();
    } catch (e) {
      // Token-Beschaffung (NAA/MSAL) fehlgeschlagen -> phasengenaue Diagnose statt opakem
      // "Failed to fetch". KEIN Token/Secret in der Meldung (nur der Fehlertext von MSAL).
      const m = e instanceof Error ? e.message : String(e);
      throw new BackendError(0, 'auth_failed', `Auth (Token B) fehlgeschlagen: ${m}`);
    }
    headers['Authorization'] = `Bearer ${token}`;
  }
  // Dev-Pfad (nicht konfiguriert): KEIN Authorization-Header -> Backend mit AUTH_DISABLED=true.

  const init: RequestInit = { method, headers };
  if (hasBody) init.body = JSON.stringify(body);

  let res: Response;
  try {
    res = await fetchWithRetry(
      fetchImpl,
      `${baseUrl}${path}`,
      init,
      deps.retryDelaysMs ?? DEFAULT_RETRY_DELAYS_MS
    );
  } catch (e) {
    // fetch abgewiesen (Netzwerk/CORS/Cold-Start erschoepft) -> Phase + Ziel-URL benennen,
    // damit "Failed to fetch" nicht mehr mehrdeutig ist.
    const m = e instanceof Error ? e.message : String(e);
    throw new BackendError(0, 'network_error', `Backend nicht erreichbar (${baseUrl}${path}): ${m}`);
  }

  if (!res.ok) {
    let code = 'http_error';
    let message = `Backend ${path} -> ${res.status}`;
    try {
      const errBody = (await res.json()) as { error?: { code?: string; message?: string } };
      if (errBody?.error) {
        code = errBody.error.code ?? code;
        message = errBody.error.message ?? message;
      }
    } catch {
      /* Body kein JSON -- generische Meldung behalten. Token taucht hier nie auf. */
    }
    throw new BackendError(res.status, code, message);
  }

  return (await res.json()) as TRes;
}

/**
 * Generischer POST-Call (Duennschicht ueber requestJson). Signatur/Verhalten
 * unveraendert -> alle bestehenden Aufrufer (/draft, /summary, …) bleiben gueltig.
 */
async function postJson<TReq, TRes>(
  path: string,
  body: TReq,
  deps: BackendDeps = {}
): Promise<TRes> {
  return requestJson<TReq, TRes>('POST', path, body, deps);
}

export function callDraft(req: DraftRequest, deps?: BackendDeps): Promise<DraftResponse> {
  return postJson<DraftRequest, DraftResponse>('/draft', req, deps);
}

export function callCategorize(
  req: CategorizeRequest,
  deps?: BackendDeps
): Promise<CategorizeResponse> {
  return postJson<CategorizeRequest, CategorizeResponse>('/categorize', req, deps);
}

export function callSummary(req: SummaryRequest, deps?: BackendDeps): Promise<SummaryResponse> {
  return postJson<SummaryRequest, SummaryResponse>('/summary', req, deps);
}

/**
 * Ruft `POST /tasks` (Phase 3): Mail rein -> Aufgabenvorschlaege raus.
 * Identischer Auth-Pfad wie /draft (Dev ohne Token / scharf mit Bearer). Diese
 * Funktion legt NICHTS an — sie liefert nur Vorschlaege. Die Anlage erfolgt erst
 * nach expliziter 4-Augen-Bestaetigung client-seitig via Graph (taskGraph.ts).
 */
export function callTasks(req: TasksRequest, deps?: BackendDeps): Promise<TasksResponse> {
  return postJson<TasksRequest, TasksResponse>('/tasks', req, deps);
}

/**
 * Ruft `POST /style-profile` (T15): anonymisierte gesendete Mails rein ->
 * Schreibstil-Profil raus. Identischer Auth-Pfad wie /draft. Sendet NUR die
 * bereits anonymisierten `samples` (nie Rohmails).
 */
export function callStyleProfile(
  req: StyleProfileRequest,
  deps?: BackendDeps
): Promise<StyleProfileResponse> {
  return postJson<StyleProfileRequest, StyleProfileResponse>('/style-profile', req, deps);
}

/**
 * Ruft `PUT /settings` (L2-Grundlage): spiegelt Schreibstil-Profil + Signatur best-effort
 * an das Backend. BEIDE Felder werden immer mitgesendet (ggf. leer). Identischer Auth-Pfad
 * wie /draft (Dev ohne Token / scharf mit Bearer). Der Aufrufer verwendet das fire-and-forget
 * (der Server-Sync ist rein additiv und darf die UI nie blockieren) — die Funktion selbst
 * lehnt bei Netzwerk-/HTTP-Fehlern ab wie die uebrigen Calls.
 */
export function callPutSettings(
  req: StyleSettingsRequest,
  deps?: BackendDeps
): Promise<StyleSettingsResponse> {
  return requestJson<StyleSettingsRequest, StyleSettingsResponse>('PUT', '/settings', req, deps);
}

/**
 * Ruft `GET /settings` (optional): liest die server-gespiegelten Einstellungen. Kein Body.
 * Roaming/localStorage bleibt die primaere Quelle -- dieser Call ist nur zusaetzlich verfuegbar.
 */
export function callGetSettings(deps?: BackendDeps): Promise<StyleSettingsResponse> {
  return requestJson<undefined, StyleSettingsResponse>('GET', '/settings', undefined, deps);
}

export { BackendError };
