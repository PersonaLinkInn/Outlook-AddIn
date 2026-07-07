/**
 * backendConfig.ts -- Aufloesung der Backend-Basis-URL (Revier addin-developer).
 *
 * NICHT zu verwechseln mit authConfig.ts (graph-integrator): dort steckt die
 * Backend-ENTRA-APP-ID (Token-Audience). Hier nur die HTTP-Basis-URL des EU-Backends.
 *
 * Aufloesungs-Reihenfolge:
 *   1) Laufzeit-Global  globalThis.__EMAILASSISTANT_BACKEND_URL__  (Host/UI kann injizieren)
 *   2) Build-Zeit-Env   process.env.BACKEND_URL  (via webpack DefinePlugin)
 *   3) Dev-Default      https://localhost:8000   (lokales Backend mit AUTH_DISABLED=true)
 *
 * Mixed-Content-Hinweis: Die Task-Pane laeuft unter https://localhost:3000. Browser
 * blockieren http-Requests aus einer https-Seite. Das lokale Dev-Backend MUSS daher
 * ueber HTTPS erreichbar sein (oder via Dev-Proxy gleicher Origin) -- siehe README/Bericht.
 */

declare const process: { env: Record<string, string | undefined> };

function stripTrailingSlash(url: string): string {
  return url.replace(/\/+$/, '');
}

function resolveBackendBaseUrl(): string {
  const g = globalThis as Record<string, unknown>;

  const fromGlobal = g['__EMAILASSISTANT_BACKEND_URL__'];
  if (typeof fromGlobal === 'string' && fromGlobal.length > 0) {
    return stripTrailingSlash(fromGlobal);
  }

  // Build-Zeit-Env: der DIREKTE Ausdruck process.env.BACKEND_URL wird vom webpack
  // DefinePlugin durch den String-Literal ersetzt (KEIN Laufzeit-`process`-Zugriff).
  // Ohne DefinePlugin (reiner ts-node-Test) wirft der Zugriff -> try/catch faengt ab.
  // WICHTIG: KEIN `typeof process`-Guard -- der wird NICHT ersetzt und ist im Browser
  // immer false, wodurch die Env nie gelesen wuerde (Bug: Fallback auf localhost).
  try {
    const fromEnv = process.env.BACKEND_URL;
    if (typeof fromEnv === 'string' && fromEnv.length > 0) {
      return stripTrailingSlash(fromEnv);
    }
  } catch {
    /* process nicht verfuegbar -- Default verwenden */
  }

  // Dev-Default: lokales Backend (AUTH_DISABLED=true) unter HTTPS.
  // Reale Dev-/Test-Ziele (z. B. der EU-Azure-Deploy) werden NICHT hier hardcodiert,
  // sondern via Laufzeit-Global (taskpane.html DEV-TEST-OVERRIDE) oder Build-Env
  // (process.env.BACKEND_URL, webpack DefinePlugin) gesetzt. Prod/Pilot -> zentrale
  // Bereitstellung mit gesetztem BACKEND_URL.
  return 'https://localhost:8000';
}

/** Basis-URL des EU-Backends, ohne abschliessenden Slash. */
export const BACKEND_BASE_URL = resolveBackendBaseUrl();
