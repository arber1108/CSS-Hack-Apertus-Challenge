export type Lang = 'de' | 'fr' | 'it';
export const LANGS: Lang[] = ['de', 'fr', 'it'];

/** UI texts. Bot wording follows the Figma mockup (CSS-12) and docs/stage-1-speech-to-text.md §8. */
const TEXTS = {
  de: {
    title: 'Assistent',
    subtitle: 'myCSS · Fragen zur Kostenbeteiligung',
    greeting:
      'Guten Tag. Ich erkläre Ihnen gerne, wie Franchise und Selbstbehalt grundsätzlich funktionieren.',
    examples: 'Zum Beispiel fragen',
    suggestions: [
      'Was ist der Unterschied zwischen Franchise und Selbstbehalt?',
      'Wie viel muss ich von meiner Rechnung selber zahlen?',
      'Zählt eine Behandlung im Dezember noch zur Franchise vom alten Jahr?',
    ],
    tapToSpeak: 'Tippen und sprechen. Mundart ist willkommen.',
    listening: 'Ich höre zu …',
    listeningHint: 'Sprechen Sie in Ihrem Dialekt. Tippen Sie auf «Fertig», wenn Sie fertig sind.',
    done: 'Fertig',
    cancel: 'Abbrechen und stattdessen tippen',
    transcribing: 'Ich schreibe auf, was Sie gesagt haben …',
    placeholder: 'Oder Frage eintippen …',
    send: 'Senden',
    upload: 'Audiodatei hochladen',
    mic: 'Aufnahme starten',
    disclaimer: 'Antworten basieren auf öffentlichen Quellen. Keine persönliche Beratung.',
    voiceMessage: 'Sprachnachricht',
    audioFile: 'Audiodatei',
    answerPending:
      'Danke, ich habe Ihre Frage verstanden. Die Antwort kommt bald: Der Antwortteil (Apertus) ist noch nicht angebunden.',
    amounts: 'Beträge',
    sources: 'Quellen',
    personalData:
      'Bitte nennen Sie keine persönlichen Daten wie Versichertennummer oder AHV-Nummer.',
    repeat: 'Ich bin nicht sicher, ob ich Sie richtig verstanden habe. Können Sie es bitte wiederholen?',
    textNotYet:
      'Danke. Antworten auf getippte Fragen kommen bald. Im Moment schreibe ich nur Sprachnachrichten auf.',
    micDenied: 'Ich habe keinen Zugriff auf das Mikrofon. Sie können eine Audiodatei hochladen oder tippen.',
    offline: 'Der Server ist nicht erreichbar. Bitte versuchen Sie es später noch einmal.',
    newChat: 'Neues Gespräch',
  },
  fr: {
    title: 'Assistant',
    subtitle: 'myCSS · Questions sur la participation aux coûts',
    greeting:
      'Bonjour. Je vous explique volontiers comment fonctionnent la franchise et la quote-part.',
    examples: 'Par exemple',
    suggestions: [
      'Quelle est la différence entre la franchise et la quote-part ?',
      'Combien dois-je payer moi-même sur ma facture ?',
      'Un traitement en décembre compte-t-il encore pour la franchise de l’année ?',
    ],
    tapToSpeak: 'Appuyez et parlez.',
    listening: 'Je vous écoute …',
    listeningHint: 'Parlez librement. Appuyez sur «Terminé» quand vous avez fini.',
    done: 'Terminé',
    cancel: 'Annuler et écrire plutôt',
    transcribing: 'Je note ce que vous avez dit …',
    placeholder: 'Ou tapez votre question …',
    send: 'Envoyer',
    upload: 'Téléverser un fichier audio',
    mic: 'Démarrer l’enregistrement',
    disclaimer: 'Les réponses se basent sur des sources publiques. Pas de conseil personnel.',
    voiceMessage: 'Message vocal',
    audioFile: 'Fichier audio',
    answerPending:
      'Merci, j’ai compris votre question. La réponse arrive bientôt : la partie réponse (Apertus) n’est pas encore connectée.',
    amounts: 'Montants',
    sources: 'Sources',
    personalData:
      'Veuillez ne pas indiquer de données personnelles comme le numéro d’assuré ou AVS.',
    repeat: 'Je ne suis pas sûr de vous avoir bien compris. Pouvez-vous répéter ?',
    textNotYet:
      'Merci. Les réponses aux questions écrites arrivent bientôt. Pour l’instant, je transcris seulement les messages vocaux.',
    micDenied: 'Je n’ai pas accès au micro. Vous pouvez téléverser un fichier audio ou écrire.',
    offline: 'Le serveur n’est pas joignable. Veuillez réessayer plus tard.',
    newChat: 'Nouvelle conversation',
  },
  it: {
    title: 'Assistente',
    subtitle: 'myCSS · Domande sulla partecipazione ai costi',
    greeting:
      'Buongiorno. Le spiego volentieri come funzionano la franchigia e l’aliquota percentuale.',
    examples: 'Per esempio',
    suggestions: [
      'Qual è la differenza tra franchigia e aliquota percentuale?',
      'Quanto devo pagare io della mia fattura?',
      'Un trattamento a dicembre conta ancora per la franchigia dell’anno?',
    ],
    tapToSpeak: 'Tocchi e parli.',
    listening: 'La sto ascoltando …',
    listeningHint: 'Parli liberamente. Tocchi «Fatto» quando ha finito.',
    done: 'Fatto',
    cancel: 'Annulla e scrivi',
    transcribing: 'Sto trascrivendo …',
    placeholder: 'Oppure scriva la domanda …',
    send: 'Invia',
    upload: 'Carica un file audio',
    mic: 'Avvia registrazione',
    disclaimer: 'Le risposte si basano su fonti pubbliche. Nessuna consulenza personale.',
    voiceMessage: 'Messaggio vocale',
    audioFile: 'File audio',
    answerPending:
      'Grazie, ho capito la sua domanda. La risposta arriverà presto: la parte di risposta (Apertus) non è ancora collegata.',
    amounts: 'Importi',
    sources: 'Fonti',
    personalData: 'Per favore non indichi dati personali come il numero d’assicurato o AVS.',
    repeat: 'Non sono sicuro di averla capita bene. Può ripetere?',
    textNotYet:
      'Grazie. Le risposte alle domande scritte arriveranno presto. Per ora trascrivo solo i messaggi vocali.',
    micDenied: 'Non ho accesso al microfono. Può caricare un file audio o scrivere.',
    offline: 'Il server non è raggiungibile. Riprovi più tardi.',
    newChat: 'Nuova conversazione',
  },
} satisfies Record<Lang, Record<string, string | string[]>>;

export type Texts = (typeof TEXTS)['de'];

export function texts(lang: Lang): Texts {
  return TEXTS[lang] ?? TEXTS.de;
}

/** Only http(s) links are rendered as links (no javascript: or relative URLs from the server). */
export function safeLink(url: string | null | undefined): string | null {
  const u = (url ?? '').trim();
  return /^https?:\/\//i.test(u) ? u : null;
}

export function toLang(value: string | null | undefined): Lang {
  const v = (value ?? '').slice(0, 2).toLowerCase();
  return (LANGS as string[]).includes(v) ? (v as Lang) : 'de';
}

/** Swiss number format, e.g. 1'200. */
export function chf(amount: number): string {
  const [int, dec] = amount.toFixed(amount % 1 ? 2 : 0).split('.');
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, '’');
  return `CHF ${grouped}${dec ? '.' + dec : ''}`;
}
