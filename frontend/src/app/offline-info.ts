import { Lang } from './i18n';

/**
 * What the widget shows when the user declines the consent banner (CSS-38): no question is sent
 * anywhere, so instead of a dead end the user gets fixed contact channels and a few static facts.
 * Facts and numbers from docs/domain.md, each card with its source from src/knowledge/.
 */
export interface InfoCard {
  title: string;
  text: string;
  source: { title: string; url: string };
}

export interface Contact {
  label: string;
  value: string;
  /** tel: or https: link. */
  href: string;
  note: string;
}

const BAG_DE = {
  title: 'BAG: Kostenbeteiligung für in der Schweiz wohnhafte Versicherte',
  url: 'https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte',
};
const BAG_FR = {
  title: 'OFSP : Participation aux coûts pour assurés domiciliés en Suisse',
  url: 'https://www.bag.admin.ch/fr/assurance-maladie-participation-aux-couts-pour-assures-domicilies-en-suisse',
};
const PRIMINFO = {
  de: { title: 'BAG Priminfo: FAQ Kostenbeteiligung', url: 'https://www.priminfo.admin.ch/de/faq' },
  fr: { title: 'OFSP Priminfo : FAQ participation aux coûts', url: 'https://www.priminfo.admin.ch/fr/faq' },
  it: { title: 'UFSP Priminfo: FAQ partecipazione ai costi', url: 'https://www.priminfo.admin.ch/it/faq' },
};

const CARDS: Record<Lang, InfoCard[]> = {
  de: [
    {
      title: 'Franchise',
      text: 'Der feste Betrag pro Kalenderjahr, den Sie selbst zahlen, bevor die Krankenkasse zahlt. Für Erwachsene CHF 300 bis CHF 2’500.',
      source: BAG_DE,
    },
    {
      title: 'Selbstbehalt',
      text: '10 % der Kosten über der Franchise, höchstens CHF 700 pro Jahr für Erwachsene und CHF 350 für Kinder.',
      source: BAG_DE,
    },
    {
      title: 'Welches Jahr zählt?',
      text: 'Das Behandlungsdatum entscheidet, nicht das Rechnungsdatum.',
      source: PRIMINFO.de,
    },
  ],
  fr: [
    {
      title: 'Franchise',
      text: 'Le montant fixe par année civile que vous payez vous-même avant que la caisse-maladie ne paie. Pour les adultes de CHF 300 à CHF 2’500.',
      source: BAG_FR,
    },
    {
      title: 'Quote-part',
      text: '10 % des coûts au-delà de la franchise, au maximum CHF 700 par année pour les adultes et CHF 350 pour les enfants.',
      source: BAG_FR,
    },
    {
      title: 'Quelle année compte ?',
      text: 'C’est la date du traitement qui compte, pas la date de la facture.',
      source: PRIMINFO.fr,
    },
  ],
  it: [
    {
      title: 'Franchigia',
      text: 'L’importo fisso per anno civile che paga lei stesso prima che paghi la cassa malati. Per gli adulti da CHF 300 a CHF 2’500.',
      source: BAG_DE,
    },
    {
      title: 'Aliquota percentuale',
      text: 'Il 10 % dei costi oltre la franchigia, al massimo CHF 700 all’anno per gli adulti e CHF 350 per i bambini.',
      source: BAG_DE,
    },
    {
      title: 'Quale anno conta?',
      text: 'Conta la data della cura, non la data della fattura.',
      source: PRIMINFO.it,
    },
  ],
  // CSS-77: no English sources exist, so the cards cite the German pages.
  en: [
    {
      title: 'Deductible (Franchise)',
      text: 'The fixed amount per calendar year that you pay yourself before the health insurer pays. For adults CHF 300 to CHF 2’500.',
      source: BAG_DE,
    },
    {
      title: 'Co-payment (Selbstbehalt)',
      text: '10 % of the costs above the deductible, at most CHF 700 per year for adults and CHF 350 for children.',
      source: BAG_DE,
    },
    {
      title: 'Which year counts?',
      text: 'The date of treatment decides, not the date of the bill.',
      source: PRIMINFO.de,
    },
  ],
};

const CONTACTS: Record<Lang, Contact[]> = {
  de: [
    { label: 'Kundenservice CSS', value: '0844 277 277', href: 'tel:+41844277277', note: 'Mo–Fr 8–18 Uhr' },
    { label: 'Medizinische Beratung', value: '+41 58 277 77 77', href: 'tel:+41582777777', note: '24/7, Erstberatung kostenlos' },
    { label: 'Notfall', value: '144', href: 'tel:144', note: 'gratis, 24/7' },
    { label: 'Eigene Abrechnungen', value: 'my.css.ch', href: 'https://my.css.ch', note: 'myCSS App / Portal' },
    { label: 'Franchisenrechner', value: 'priminfo.admin.ch', href: 'https://www.priminfo.admin.ch/de/', note: 'offizieller Vergleich (BAG)' },
  ],
  fr: [
    { label: 'Service clientèle CSS', value: '0844 277 277', href: 'tel:+41844277277', note: 'lu–ve 8h–18h' },
    { label: 'Conseil médical', value: '+41 58 277 77 77', href: 'tel:+41582777777', note: '24h/24, premier conseil gratuit' },
    { label: 'Urgence', value: '144', href: 'tel:144', note: 'gratuit, 24h/24' },
    { label: 'Vos décomptes', value: 'my.css.ch', href: 'https://my.css.ch', note: 'app / portail myCSS' },
    { label: 'Calculateur de franchise', value: 'priminfo.admin.ch', href: 'https://www.priminfo.admin.ch/fr/', note: 'comparateur officiel (OFSP)' },
  ],
  it: [
    { label: 'Servizio clienti CSS', value: '0844 277 277', href: 'tel:+41844277277', note: 'lu–ve 8–18' },
    { label: 'Consulenza medica', value: '+41 58 277 77 77', href: 'tel:+41582777777', note: '24 ore su 24, prima consulenza gratuita' },
    { label: 'Emergenza', value: '144', href: 'tel:144', note: 'gratuito, 24 ore su 24' },
    { label: 'I suoi conteggi', value: 'my.css.ch', href: 'https://my.css.ch', note: 'app / portale myCSS' },
    { label: 'Calcolatore franchigia', value: 'priminfo.admin.ch', href: 'https://www.priminfo.admin.ch/it/', note: 'confronto ufficiale (UFSP)' },
  ],
  en: [
    { label: 'CSS customer service', value: '0844 277 277', href: 'tel:+41844277277', note: 'Mon–Fri 8 am–6 pm' },
    { label: 'Medical advice', value: '+41 58 277 77 77', href: 'tel:+41582777777', note: '24/7, first advice free of charge' },
    { label: 'Emergency', value: '144', href: 'tel:144', note: 'free, 24/7' },
    { label: 'Your statements', value: 'my.css.ch', href: 'https://my.css.ch', note: 'myCSS app / portal' },
    { label: 'Deductible calculator', value: 'priminfo.admin.ch', href: 'https://www.priminfo.admin.ch/de/', note: 'official comparison (FOPH)' },
  ],
};

export function infoCards(lang: Lang): InfoCard[] {
  return CARDS[lang] ?? CARDS.de;
}

export function contacts(lang: Lang): Contact[] {
  return CONTACTS[lang] ?? CONTACTS.de;
}
