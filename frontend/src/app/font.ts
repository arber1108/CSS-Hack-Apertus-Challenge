import nunitoSans from '../assets/fonts/nunito-sans-latin-wght-normal.woff2';

/**
 * Registers the bundled Nunito Sans (SIL Open Font License 1.1, see src/assets/fonts/OFL.txt).
 * The font is inlined in the bundle as a data URL: no CDN and no extra file to host (hard rule 1).
 * @font-face only works at document level, not inside a Shadow DOM, so it goes into <head> once.
 * The family is declared for weights 300 to 700; docs/design-standards.md allows 300/400/600/700.
 */
export function registerFont(doc: Document = document): void {
  if (doc.getElementById('vb-font')) return;
  const style = doc.createElement('style');
  style.id = 'vb-font';
  style.textContent = `@font-face { font-family: 'Nunito Sans'; font-style: normal; font-weight: 300 700; font-display: swap; src: url(${nunitoSans}) format('woff2'); }`;
  doc.head.append(style);
}
