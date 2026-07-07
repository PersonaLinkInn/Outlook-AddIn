/**
 * Auth-Konfiguration fuer die Backend-Token-Beschaffung (Token B).
 *
 * Quelle der Wahrheit: graph/Token-Contract.md (§0/§1/§5).
 * Token B hat Audience = Backend-Entra-App (NICHT Microsoft Graph). Es wird an das
 * EU-Backend gesendet (Authorization: Bearer ...), NIE an Graph.
 *
 * WICHTIG (WS-3-Abhaengigkeit): Die Backend-Entra-App ist noch nicht registriert.
 * `BACKEND_APP_ID` ist daher ein klar markierter PLATZHALTER. Sobald WS-3
 * (azure-platform) die App registriert hat, wird die GUID hier gesetzt ODER zur
 * Build-/Laufzeit ueberschrieben (siehe resolveBackendAppId()). KEIN Hardcode eines Tokens.
 *
 * Client-ID/Tenant-ID sind laut Token-Contract §7 KEINE Secrets und duerfen im Repo stehen.
 */

/** Platzhalter bis WS-3 die Backend-App registriert. Enthaelt absichtlich '<' / '>',
 *  damit isBackendAppConfigured() den Nicht-gesetzt-Zustand sicher erkennt. */
const PLACEHOLDER_BACKEND_APP_ID = '<BACKEND_APP_ID>';

// Wie backendConfig.ts: `process` ist im Browser ohne DefinePlugin nicht definiert.
// Der DIREKTE Zugriff process.env.BACKEND_APP_ID (unten) wird vom webpack
// DefinePlugin zur Build-Zeit durch den Wert ersetzt (Prod/Pilot-Bereitstellung).
declare const process: { env: Record<string, string | undefined> };

/** Pilot-Tenant (Single-Tenant), vgl. Token-Contract §5. Keine Secret-Eigenschaft. */
export const TENANT_ID = 'd04b30c6-8122-4f1b-b1a7-588420b2be02';

/**
 * Loest die Backend-App-ID auf. Reihenfolge (jeweils OHNE Aenderung an webpack.config.js,
 * das im Revier von WS2-1/addin-developer liegt):
 *   1) Laufzeit-Global, das die Host-Seite/UI injizieren kann:
 *      (globalThis as any).__EMAILASSISTANT_BACKEND_APP_ID__ = '<guid>'
 *   2) Build-Zeit-Env via webpack DefinePlugin (falls WS2-1 process.env.BACKEND_APP_ID verdrahtet)
 *   3) Platzhalter (Default) -> getBackendToken() wirft dann einen klaren Fehler statt
 *      gegen eine ungueltige Resource-URI zu laufen.
 */
function resolveBackendAppId(): string {
  const g = globalThis as Record<string, unknown>;

  const fromGlobal = g['__EMAILASSISTANT_BACKEND_APP_ID__'];
  if (typeof fromGlobal === 'string' && fromGlobal.length > 0) {
    return fromGlobal;
  }

  // DIREKTER Ausdruck process.env.BACKEND_APP_ID -> vom webpack DefinePlugin durch den
  // Wert ersetzt. KEIN `typeof process`-Guard (der wird nicht ersetzt und ist im Browser
  // immer false -> Env wuerde nie gelesen). try/catch nur fuer den No-DefinePlugin-Fall.
  try {
    const fromEnv = process.env.BACKEND_APP_ID;
    if (typeof fromEnv === 'string' && fromEnv.length > 0) {
      return fromEnv;
    }
  } catch {
    /* process nicht verfuegbar -- Platzhalter verwenden */
  }

  // Default = Platzhalter. Die reale Backend-Entra-App-ID kommt als Dev-Override ueber das
  // Global __EMAILASSISTANT_BACKEND_APP_ID__ (in taskpane.html injiziert, WC-3a) bzw. zur Build-Zeit
  // ueber Env BACKEND_APP_ID. Ohne Override greift sauber der Platzhalter (kein Test-Hardcode im Repo).
  return PLACEHOLDER_BACKEND_APP_ID;
}

/** Backend-Entra-App-ID (GUID) oder Platzhalter, solange WS-3 nicht geliefert hat. */
export const BACKEND_APP_ID = resolveBackendAppId();

/**
 * Backend-Scope fuer Token B (Token-Contract §1.2/§5).
 * Format: api://<BACKEND_APP_ID>/access_as_user
 */
export const BACKEND_SCOPE = `api://${BACKEND_APP_ID}/access_as_user`;

/**
 * true, sobald eine echte Backend-App-ID gesetzt ist (Platzhalter ersetzt).
 * Die UI (WS2-1) kann das nutzen, um den Backend-Pfad erst freizuschalten,
 * wenn WS-3 geliefert hat.
 */
export function isBackendAppConfigured(): boolean {
  return (
    BACKEND_APP_ID !== PLACEHOLDER_BACKEND_APP_ID &&
    !BACKEND_APP_ID.includes('<') &&
    !BACKEND_APP_ID.includes('>')
  );
}
