const GRAPH_BASE = 'https://graph.microsoft.com/v1.0';

/**
 * Optionen fuer die Graph-Transportschicht. Alle injizierbar (Tests/Mocks),
 * Defaults greifen im echten Add-in.
 *
 * Robustheit (Skill graph-api-reference / Token-Contract §4):
 * - 429-Throttling: `Retry-After`-Header respektieren, sonst exponentielles Backoff.
 * - 5xx: gleicher Backoff (transient).
 * - Token NIE in URL/Log — steckt ausschliesslich im `Authorization`-Header.
 */
export interface GraphRequestOptions {
  /** Injizierbares fetch (Tests). Default: globales fetch. */
  fetchImpl?: typeof fetch;
  /** Injizierbares sleep in ms (Tests). Default: setTimeout. */
  sleepImpl?: (ms: number) => Promise<void>;
  /** Max. Wiederholungen bei 429/5xx. Default 3. */
  maxRetries?: number;
  /** Basis-Backoff in ms, wenn kein `Retry-After` vorliegt. Default 1000. */
  baseBackoffMs?: number;
  /** Zusaetzliche Request-Header (z. B. `Prefer`). Token bleibt im Authorization-Header. */
  extraHeaders?: Record<string, string>;
}

const DEFAULT_MAX_RETRIES = 3;
const DEFAULT_BASE_BACKOFF_MS = 1000;

function defaultSleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Graph-Fehler mit HTTP-Status. Subklasse von Error → abwaertskompatibel
 * (frueherer Lesepfad warf ein nacktes Error). Enthaelt NIE das Token.
 */
export class GraphError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'GraphError';
    this.status = status;
  }
}

/**
 * `Retry-After` → Wartezeit in ms. Unterstuetzt delta-seconds (z. B. "120")
 * und HTTP-Date. Faellt auf `fallbackMs` zurueck, wenn der Header fehlt/unlesbar ist.
 */
export function retryAfterMs(headerValue: string | null, fallbackMs: number): number {
  if (!headerValue) return fallbackMs;
  const secs = Number(headerValue);
  if (Number.isFinite(secs)) return Math.max(0, secs * 1000);
  const dateMs = Date.parse(headerValue);
  if (!Number.isNaN(dateMs)) return Math.max(0, dateMs - Date.now());
  return fallbackMs;
}

async function safeText(res: Response): Promise<string> {
  try {
    return await res.text();
  } catch {
    return '';
  }
}

/**
 * Zentrale Request-Funktion mit 429/5xx-Backoff. Gibt die rohe Response zurueck;
 * der Aufrufer (graphGet/graphPost) wertet `res.ok` aus. Token nur im Header.
 */
async function graphRequest(
  token: string,
  method: 'GET' | 'POST',
  pathOrUrl: string,
  body: unknown | undefined,
  opts: GraphRequestOptions = {}
): Promise<Response> {
  const doFetch = opts.fetchImpl ?? fetch;
  const sleep = opts.sleepImpl ?? defaultSleep;
  const maxRetries = opts.maxRetries ?? DEFAULT_MAX_RETRIES;
  const baseBackoff = opts.baseBackoffMs ?? DEFAULT_BASE_BACKOFF_MS;

  // Absolute URL (z. B. @odata.nextLink) unveraendert nutzen, sonst Basis voranstellen.
  const url = /^https?:\/\//i.test(pathOrUrl) ? pathOrUrl : `${GRAPH_BASE}${pathOrUrl}`;

  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    ...(opts.extraHeaders ?? {}),
  };
  let payload: string | undefined;
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let attempt = 0;
  for (;;) {
    const res = await doFetch(url, { method, headers, body: payload });
    const retryable = res.status === 429 || res.status >= 500;
    if (!retryable || attempt >= maxRetries) {
      return res;
    }
    const expo = baseBackoff * Math.pow(2, attempt);
    const wait = res.status === 429 ? retryAfterMs(res.headers.get('Retry-After'), expo) : expo;
    attempt++;
    await sleep(wait);
  }
}

export async function graphGet<T>(
  token: string,
  path: string,
  opts?: GraphRequestOptions
): Promise<T> {
  const res = await graphRequest(token, 'GET', path, undefined, opts);
  if (!res.ok) {
    throw new GraphError(res.status, `Graph GET ${path} → ${res.status} ${await safeText(res)}`);
  }
  return res.json() as Promise<T>;
}

export async function graphPost<T>(
  token: string,
  path: string,
  body: unknown,
  opts?: GraphRequestOptions
): Promise<T> {
  const res = await graphRequest(token, 'POST', path, body, opts);
  if (!res.ok) {
    throw new GraphError(res.status, `Graph POST ${path} → ${res.status} ${await safeText(res)}`);
  }
  return res.json() as Promise<T>;
}

interface ODataCollection<T> {
  value?: T[];
  '@odata.nextLink'?: string;
}

/**
 * Sammelt alle Seiten einer Graph-Collection, indem `@odata.nextLink` gefolgt wird,
 * bis kein nextLink mehr vorliegt. Sicherheits-Guard gegen Endlosschleifen.
 */
export async function graphGetAllPages<T>(
  token: string,
  path: string,
  opts?: GraphRequestOptions
): Promise<T[]> {
  const all: T[] = [];
  let next: string | undefined = path;
  let guard = 0;
  while (next && guard < 1000) {
    const page: ODataCollection<T> = await graphGet<ODataCollection<T>>(token, next, opts);
    if (page.value) all.push(...page.value);
    next = page['@odata.nextLink'];
    guard++;
  }
  return all;
}

// --------------------------------------------------------------------------- //
// Spike-A-Lesepfad — unveraendert lauffaehig (nur intern auf graphGet gestuetzt).
// --------------------------------------------------------------------------- //

export async function testGetMe(token: string) {
  return graphGet<{ displayName: string; mail: string; id: string }>(token, '/me');
}

export async function testGetTodoLists(token: string) {
  return graphGet<{ value: Array<{ displayName: string; id: string }> }>(token, '/me/todo/lists');
}

// --------------------------------------------------------------------------- //
// Schreibstil-Analyse (T15): gesendete Mails des Nutzers lesen (Scope Mail.Read).
// Nur zur einmaligen Profil-Erstellung; die Rohmails werden client-seitig
// anonymisiert (styleAnalysis.ts) und NIE persistiert.
// --------------------------------------------------------------------------- //
export interface GraphRecipient {
  emailAddress?: { name?: string; address?: string };
}

export interface SentMailMessage {
  subject?: string;
  body?: { contentType?: string; content?: string };
  from?: GraphRecipient;
  toRecipients?: GraphRecipient[];
}

/**
 * Liest die letzten `count` gesendeten Mails (Betreff + Text-Body + Empfaenger-
 * Namen fuer die Anonymisierung). `Prefer: outlook.body-content-type="text"`
 * liefert reinen Text statt HTML. Token muss Scope `Mail.Read` tragen.
 */
export async function listSentMailSamples(
  token: string,
  count = 25,
  opts?: GraphRequestOptions
): Promise<SentMailMessage[]> {
  const top = Math.max(1, Math.min(50, count));
  const path =
    `/me/mailFolders/sentitems/messages` +
    `?$top=${top}&$select=subject,body,from,toRecipients&$orderby=sentDateTime desc`;
  const res = await graphGet<{ value?: SentMailMessage[] }>(token, path, {
    ...opts,
    extraHeaders: {
      Prefer: 'outlook.body-content-type="text"',
      ...(opts?.extraHeaders ?? {}),
    },
  });
  return res.value ?? [];
}
