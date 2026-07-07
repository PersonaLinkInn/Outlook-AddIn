/**
 * render.ts -- reine (browserfreie) Darstellungs-Helfer fuer die Task-Pane.
 *
 * Hier liegt die KI-Kennzeichnung (EU AI Act) und das HTML-Escaping (XSS-Schutz beim
 * Einsetzen von Backend-Text in den DOM). Bewusst ohne DOM-Abhaengigkeit, damit
 * "KI-Badge ist vorhanden" und "Inhalt wird escaped" headless beweisbar sind
 * (test/proof_render.cjs).
 */

import type { DraftVariant } from './backendClient';

/** Sichtbarer Pflicht-Hinweis (EU AI Act). Wird NIE versteckt. */
export const KI_BADGE_TEXT = 'KI-generiert — vor Versand pruefen';

/** HTML-Escaping fuer alle aus dem Backend stammenden Texte vor innerHTML-Nutzung. */
export function escapeHtml(input: string): string {
  return input
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Markup fuer den sichtbaren KI-Badge (EU AI Act).
 *
 * `kiGeneriert` spiegelt das `ki_generiert`-Flag der Backend-Antwort.
 *
 * `alwaysShow` ist die Defense-in-Depth-Kennzeichnung (WS2-5 Fund #2): Fuer Ausgaben,
 * die nachweislich KI-generiert SIND (/draft, /draft improve, /summary), MUSS der Badge
 * erscheinen -- der Inhalt ist KI-generiert, also darf ein fehlendes/falsches Flag die
 * Pflicht-Kennzeichnung NICHT unterdruecken. In diesen Pfaden `alwaysShow=true` setzen.
 * Ohne `alwaysShow` bleibt das alte Verhalten (Badge nur bei `kiGeneriert===true`).
 */
export function buildKiBadge(kiGeneriert: boolean, alwaysShow = false): string {
  if (!kiGeneriert && !alwaysShow) {
    return '';
  }
  // Dezenter, flacher Inhalts-Marker (statt des frueheren auffaelligen Kastens):
  // kleiner Punkt + Kurz-Label am jeweiligen KI-Inhalt. Voller Hinweis als aria-label.
  return (
    `<span class="ki-mark" role="note" aria-label="${escapeHtml(KI_BADGE_TEXT)}">` +
    `KI-generiert</span>`
  );
}

/** Kurzvorschau (erste Zeile/n) eines Varianten-Texts, escaped. */
export function variantPreview(text: string, maxLen = 120): string {
  const firstLine = text.split('\n').find((l) => l.trim().length > 0) ?? '';
  const clipped = firstLine.length > maxLen ? `${firstLine.slice(0, maxLen)}…` : firstLine;
  return escapeHtml(clipped);
}

/**
 * Markup der Varianten-Auswahlliste. Reiner String -> in den DOM via innerHTML.
 * Alle Inhalte sind escaped. Index als data-Attribut fuer die Auswahl-Verdrahtung.
 */
export function renderVariantsList(varianten: DraftVariant[]): string {
  if (varianten.length === 0) {
    return '<p class="muted">Keine Varianten erhalten.</p>';
  }
  const items = varianten
    .map((v, i) => {
      const label = varianten.length > 1 ? `Variante ${i + 1}` : 'Entwurf';
      return (
        `<li><button type="button" class="variant-btn" data-variant-index="${i}">` +
        `<strong>${escapeHtml(label)}</strong>` +
        `<span class="variant-subject">${escapeHtml(v.betreff)}</span>` +
        `<span class="variant-preview">${variantPreview(v.antwort)}</span>` +
        `</button></li>`
      );
    })
    .join('');
  return `<ul class="variant-list">${items}</ul>`;
}

/** Kategorie-/Dringlichkeits-Badge-Markup (aus /categorize oder /draft). */
export function buildCategoryBadge(kategorie: string, dringlichkeit: string): string {
  const k = escapeHtml(kategorie || 'unbekannt');
  const d = escapeHtml(dringlichkeit || 'normal');
  const urgent = /hoch|dringend|urgent|high/i.test(dringlichkeit);
  const cls = urgent ? 'cat-badge urgent' : 'cat-badge';
  return `<span class="${cls}">${k} · Dringlichkeit: ${d}</span>`;
}

/** Markup einer Freigabe-Protokollzeile (wer/wann) -- kein Inhalt. */
export function renderAuditEntry(approver: string, timestampIso: string, surface: string): string {
  const t = new Date(timestampIso);
  const when = isNaN(t.getTime()) ? escapeHtml(timestampIso) : t.toLocaleString('de-DE');
  return `<li>✔ Freigegeben von <strong>${escapeHtml(approver)}</strong> am ${escapeHtml(
    when
  )} (Ziel: ${escapeHtml(surface)})</li>`;
}
