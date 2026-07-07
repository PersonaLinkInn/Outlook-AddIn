import {
  createNestablePublicClientApplication,
  InteractionRequiredAuthError,
  type IPublicClientApplication,
} from '@azure/msal-browser';
import { testGetMe, testGetTodoLists } from './graphClient';
import { BACKEND_SCOPE, isBackendAppConfigured } from './authConfig';

const msalConfig = {
  auth: {
    clientId: '79230494-f888-4252-8576-baf6e7445ce6',
    authority: 'https://login.microsoftonline.com/d04b30c6-8122-4f1b-b1a7-588420b2be02',
    supportsNestedAppAuth: true,
  },
  cache: {
    cacheLocation: 'localStorage' as const,
  },
};

// Scopes required for Spike A (Tasks.ReadWrite.Shared intentionally omitted)
const LOGIN_SCOPES = [
  'User.Read',
  'Tasks.ReadWrite',
  'openid',
  'profile',
  'email',
  'offline_access',
];

// Zusatz-Scope NUR fuer die Schreibstil-Analyse aus gesendeten Mails (T15).
// Bewusst getrennt von LOGIN_SCOPES: der Lesezugriff auf das Postfach wird per
// INKREMENTELLER Zustimmung erst dann angefragt, wenn der Nutzer den Button
// wirklich drueckt -- der CRM-/Draft-Pfad braucht Mail.Read nie.
// EXTERN (Entra/Admin): 'Mail.Read' (delegiert) muss in der Add-in-App
// 79230494-... freigegeben + (org-abhaengig) Admin-Consent erteilt sein.
const MAIL_READ_SCOPES = ['Mail.Read', 'openid', 'profile', 'offline_access'];

let msalInstance: IPublicClientApplication | null = null;

/**
 * Redirect-URI fuer den MSAL-`acquireTokenPopup`-Fallback (`dialog.html`).
 *
 * Host-agnostisch via `window.location.origin`: `dialog.html` wird IMMER same-origin
 * zur Task-Pane ausgeliefert (gleicher Static-Host bzw. Dev-Server). Der Redirect ergibt
 * sich daraus automatisch korrekt — KEIN Config-Wert/env/global noetig:
 *   - Dev  (Origin `https://localhost:3000`) -> `https://localhost:3000/dialog.html`
 *   - Prod (Origin `https://<ADDIN_HOST>`)    -> `https://<ADDIN_HOST>/dialog.html`
 *
 * Bewusst KEINE backendConfig-artige Konfig: der Backend liegt cross-origin (braucht einen
 * echten Wert), `dialog.html` ist same-origin (Ableitung ist eindeutig und entfernt den Regler).
 *
 * VORAUSSETZUNG (Entra, extern/User-Aktion): BEIDE Origins muessen in der Add-in-App
 * `79230494-...` als SPA-Redirect-URI registriert sein. Hier wird nur der Origin gelesen,
 * kein Token/PII.
 */
function getDialogRedirectUri(): string {
  return `${window.location.origin}/dialog.html`;
}

async function getMsalInstance(): Promise<IPublicClientApplication> {
  if (!msalInstance) {
    msalInstance = await createNestablePublicClientApplication(msalConfig);
  }
  return msalInstance;
}

async function acquireToken(scopes: string[] = LOGIN_SCOPES): Promise<string> {
  const pca = await getMsalInstance();
  const tokenRequest = { scopes };

  // NAA: try silent first (broker handles it transparently in supported hosts)
  try {
    const result = await pca.acquireTokenSilent(tokenRequest);
    return result.accessToken;
  } catch (silentError) {
    if (!(silentError instanceof InteractionRequiredAuthError)) {
      throw silentError;
    }
  }

  // Fallback: popup (redirect lands on dialog.html — same-origin, host-agnostic; both Dev/Prod
  // origins must be registered in Azure portal as SPA, see getDialogRedirectUri)
  const result = await pca.acquireTokenPopup({
    ...tokenRequest,
    redirectUri: getDialogRedirectUri(),
  });
  return result.accessToken;
}

/**
 * Graph-Token A fuer die CRM-light Task-Anlage (WS3-2 `taskGraph.ts`, WS3-3 CRM-UI).
 *
 * - Liefert ein **Microsoft-Graph-Token** (Audience Graph) mit Scope `Tasks.ReadWrite`
 *   (Teil von `LOGIN_SCOPES`), passend fuer `/me/todo/lists` und `POST .../tasks`.
 * - Nutzt die **identische** NAA-Fallback-Kette und `pca`-Instanz wie der bestehende
 *   Graph-Lesepfad (`testGraph`): `acquireTokenSilent` → Fallback `acquireTokenPopup`
 *   auf `${window.location.origin}/dialog.html` (host-agnostisch, s. getDialogRedirectUri).
 *   Reine Wiederverwendung von `acquireToken`,
 *   damit Token A und der bestehende Pfad nicht divergieren.
 * - Klar getrennt von `getBackendToken` (Token B, Audience Backend-App). Ein Token hat
 *   genau EINE Audience — dieses hier geht NIE ans Backend.
 * - Das Token wird vom Aufrufer ausschliesslich im `Authorization: Bearer`-Header
 *   verwendet (siehe graphClient.ts). Es wird hier NICHT geloggt/persistiert/in URLs gepackt.
 */
export async function acquireGraphToken(): Promise<string> {
  return acquireToken();
}

/**
 * Graph-Token mit Scope `Mail.Read` — NUR fuer die Schreibstil-Analyse aus
 * gesendeten Mails (T15). Getrennter Acquire mit inkrementeller Zustimmung:
 * der Broker fragt `Mail.Read` erst beim tatsaechlichen Button-Klick an, nicht
 * beim normalen Add-in-Start. Gleiche NAA-Fallback-Kette wie der Lesepfad.
 * Das Token geht ausschliesslich an Microsoft Graph (Audience Graph), NIE ans
 * Backend, und wird nicht geloggt/persistiert.
 */
export async function acquireMailReadToken(): Promise<string> {
  return acquireToken(MAIL_READ_SCOPES);
}

/**
 * Spike-A smoke test: acquires a token via NAA, calls /me and /me/todo/lists,
 * returns the combined JSON string. No token is logged.
 */
export async function testGraph(): Promise<string> {
  const token = await acquireToken();
  const [me, lists] = await Promise.all([testGetMe(token), testGetTodoLists(token)]);
  return JSON.stringify({ me, lists }, null, 2);
}

/**
 * Backend-Token (Token B) nach Token-Contract §1.2.
 *
 * - Audience = Backend-Entra-App (Scope `api://<BACKEND_APP_ID>/access_as_user`),
 *   getrennt von Token A (Microsoft Graph). Ein Token hat genau EINE Audience.
 * - Nutzt DIESELBE NAA/MSAL-`pca`-Instanz wie der Graph-Pfad; MSAL trennt die Tokens
 *   per Scope/Resource im Cache. Token A bleibt dadurch unberuehrt.
 * - Fallback-Kette (Pflicht laut CLAUDE.md / Token-Contract §1.4):
 *     1) NAA `acquireTokenSilent`
 *     2) `acquireTokenPopup` -> `${window.location.origin}/dialog.html` (host-agnostisch;
 *        Dev/Prod-Origin jeweils als SPA-Redirect in Entra registriert, s. getDialogRedirectUri)
 *
 * Das zurueckgegebene Token wird vom Aufrufer (WS2-1) ausschliesslich als
 * `Authorization: Bearer <token>` ueber HTTPS ans Backend gesendet. Es wird hier
 * NICHT geloggt, NICHT persistiert und NICHT in eine URL gepackt (DSGVO/Secrets).
 *
 * @throws Error wenn die Backend-App-ID noch nicht konfiguriert ist (WS-3 ausstehend).
 */
export async function getBackendToken(): Promise<string> {
  if (!isBackendAppConfigured()) {
    // Frueher, klarer Fehler statt eines verwirrenden MSAL-Fehlers gegen eine
    // Platzhalter-Resource-URI. WS-3 (azure-platform) muss BACKEND_APP_ID liefern.
    throw new Error(
      'Backend-App-ID nicht konfiguriert (BACKEND_APP_ID-Platzhalter). ' +
        'WS-3 muss die Backend-Entra-App registrieren; danach BACKEND_APP_ID setzen ' +
        '(authConfig.ts oder __EMAILASSISTANT_BACKEND_APP_ID__ / process.env.BACKEND_APP_ID).'
    );
  }

  const pca = await getMsalInstance();
  const tokenRequest = { scopes: [BACKEND_SCOPE] };

  // NAA: silent first (broker handles it transparently in supported hosts)
  try {
    const result = await pca.acquireTokenSilent(tokenRequest);
    return result.accessToken;
  } catch (silentError) {
    if (!(silentError instanceof InteractionRequiredAuthError)) {
      throw silentError;
    }
  }

  // Fallback: popup (redirect lands on dialog.html — same-origin, host-agnostic; both Dev/Prod
  // origins must be registered in Azure portal as SPA, see getDialogRedirectUri)
  const result = await pca.acquireTokenPopup({
    ...tokenRequest,
    redirectUri: getDialogRedirectUri(),
  });
  return result.accessToken;
}
