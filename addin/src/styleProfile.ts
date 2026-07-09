/**
 * styleProfile.ts -- Schreibstil-Profil des Nutzers fuer die KI-Antwort-Erzeugung.
 *
 * Konzept (uebernommen aus dem Gmail-Guide "E-Mail-Automatisierung mit Claude",
 * uebertragen auf das Outlook-Add-in): EIN dauerhaft gespeichertes STILPROFIL
 * (Anrede-Muster, Aufbau des Antworttextes, Abschluss/Grussformel/Signatur,
 * Tonalitaet & Wortwahl, situative Varianten) wird bei JEDER /draft-Anfrage
 * (reply UND improve) als `stil_profil` mitgesendet. Die Engine nutzt es als
 * reine Formulierungs-Vorgabe UNTERHALB der Grounding-Guardrails -- es kann
 * weder Fakten liefern noch Regeln aufheben (engine/draft.py::_stil_block).
 *
 * Erzeugung des Profils: docs/Schreibstil-Analyse-Prompt.md (Analyse echter,
 * VORHER ANONYMISIERTER Mail-Paare). DSGVO: das Profil selbst muss anonym
 * gepflegt werden -- keine Klarnamen/Adressen Dritter.
 *
 * Speicherung: sitzungsübergreifend über den gemeinsamen `roamingStore`
 * (Office RoamingSettings mit saveAsync-Retry + localStorage-Fallback, Goal 1).
 * KEIN Mail-Inhalt.
 *
 * Bewusst Office-/DOM-frei bis auf injizierbare Storage-Zugriffe (lazy zur
 * Aufrufzeit aufgeloest) -> headless testbar (test/proof_styleprofile.cjs).
 */

import { createRoamingStore, type LocalStorageLike, type RoamingStore } from './roamingStore';

export const STYLE_PROFILE_KEY = 'emailassistant.styleprofile';

/** UI-Limit; muss <= backend/schemas.py max_length (6000) bleiben. */
export const MAX_STYLE_PROFILE_CHARS = 4000;

/** Normalisiert Nutzereingabe: CRLF -> LF, trimmen, hart kappen. */
export function normalizeStyleProfile(raw: unknown): string {
  return String(raw ?? '')
    .replace(/\r\n/g, '\n')
    .trim()
    .slice(0, MAX_STYLE_PROFILE_CHARS);
}

/** Store-Typ (Alias auf den gemeinsamen RoamingStore -- API unverändert). */
export type StyleStore = RoamingStore;

/**
 * Default-Store: sitzungsübergreifend über den gemeinsamen roamingStore
 * (RoamingSettings mit saveAsync-Retry + localStorage-Fallback, Goal 1).
 * Signatur/Parameter unverändert -> bestehende Aufrufer + Proofs bleiben gültig.
 */
export function createRoamingStyleStore(
  getOffice?: () => unknown,
  getLocal?: () => LocalStorageLike | null
): StyleStore {
  return createRoamingStore(STYLE_PROFILE_KEY, normalizeStyleProfile, getOffice, getLocal);
}
