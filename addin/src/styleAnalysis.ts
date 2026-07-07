/**
 * styleAnalysis.ts -- Client-seitige Aufbereitung der gesendeten Mails fuer die
 * Schreibstil-Analyse (T15). Wandelt rohe Graph-Nachrichten in ANONYMISIERTE
 * Textproben, BEVOR irgendetwas das Add-in verlaesst.
 *
 * DSGVO / Datenminimierung (verbindlich): Die Analyse-Sperre des Projekts
 * erlaubt "synthetische/ANONYMISIERTE Mails". Diese Datei ist die technische
 * Umsetzung: nur der scrub-Output geht an das Backend/die EU-Engine. Rohe
 * Mail-Inhalte werden weder gespeichert noch versendet. Der Analyse-Prompt
 * (engine/style.py) erzwingt zusaetzlich Anonymitaet im AUSGEGEBENEN Profil
 * (Defense-in-Depth). Gespeichert wird am Ende nur das Stilprofil.
 *
 * Bewusst Office-/DOM-/Netz-frei (reine Funktionen) -> headless beweisbar
 * (test/proof_styleanalysis.cjs).
 */

import type { SentMailMessage, GraphRecipient } from './graphClient';

/** Obergrenzen -- muessen zu backend/schemas.StyleProfileRequest + engine.style passen. */
export const MAX_SAMPLES = 25;
export const MAX_SAMPLE_CHARS = 1500;

const RE_EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
const RE_URL = /https?:\/\/\S+/gi;
// Telefon: +/Ziffern-Gruppen mit Trennern, min. ~7 Stellen. Bewusst grosszuegig
// (Ueber-Redaktion ist hier sicher) -- kann auch Auftrags-/IBAN-Nummern treffen.
const RE_PHONE = /\+?\d[\d\s/().-]{5,}\d/g;

/** Sammelt Anzeigenamen aus from/to (fuer die Namens-Anonymisierung). */
function collectNames(msg: SentMailMessage): string[] {
  const names: string[] = [];
  const add = (r?: GraphRecipient): void => {
    const n = r?.emailAddress?.name?.trim();
    if (n) names.push(n);
  };
  add(msg.from);
  for (const r of msg.toRecipients ?? []) add(r);
  return names;
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/**
 * Ersetzt bekannte Namen (voller Anzeigename + einzelne Namens-Token ab 3 Zeichen)
 * durch `[Name]`. Wort-Grenzen, case-insensitiv.
 */
export function redactNames(text: string, names: string[]): string {
  const tokens = new Set<string>();
  for (const full of names) {
    const clean = full.trim();
    if (clean.length >= 3) tokens.add(clean);
    for (const part of clean.split(/\s+/)) {
      if (part.length >= 3) tokens.add(part);
    }
  }
  // Laengste zuerst -> "Max Mustermann" vor "Max".
  const sorted = [...tokens].sort((a, b) => b.length - a.length);
  let out = text;
  for (const t of sorted) {
    out = out.replace(new RegExp(`\\b${escapeRegExp(t)}\\b`, 'gi'), '[Name]');
  }
  return out;
}

/** Vollständige Anonymisierung EINES Textes: E-Mail, URL, Telefon, bekannte Namen. */
export function anonymizeText(text: string, names: string[] = []): string {
  let out = (text ?? '')
    .replace(RE_EMAIL, '[E-Mail]')
    .replace(RE_URL, '[Link]')
    .replace(RE_PHONE, '[Telefon]');
  out = redactNames(out, names);
  // Mehrfach-Leerraum/Whitespace normalisieren.
  return out.replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
}

/**
 * Rohe gesendete Mails -> anonymisierte Textproben (Betreff + Body), gekappt.
 * Leere Ergebnisse werden ausgelassen. Reihenfolge bleibt erhalten.
 */
export function buildStyleSamples(
  messages: SentMailMessage[],
  maxSamples = MAX_SAMPLES,
  maxChars = MAX_SAMPLE_CHARS
): string[] {
  const out: string[] = [];
  for (const msg of messages ?? []) {
    if (out.length >= maxSamples) break;
    const names = collectNames(msg);
    const betreff = anonymizeText(msg.subject ?? '', names);
    const body = anonymizeText(msg.body?.content ?? '', names);
    const combined = `${betreff ? `Betreff: ${betreff}\n` : ''}${body}`.trim();
    if (combined) out.push(combined.slice(0, maxChars));
  }
  return out;
}
