export type Lang = 'de' | 'fr' | 'it';
export const LANGS: Lang[] = ['de', 'fr', 'it'];

/** UI texts. Bot wording follows the Figma mockup (CSS-12) and docs/stage-1-speech-to-text.md §8. */
const TEXTS = {
  de: {
    calcTitle: 'Berechnung (CHF)',
    calcNote: 'Gerechnet vom Rechner, nicht vom Sprachmodell.',
    summaryTitle: 'Zusammenfassung zum Mitnehmen',
    summaryPrivacy: 'Ohne Namen und Versichertennummer.',
    nextSteps: 'So geht es weiter',
    uncertainTitle: 'Keine gesicherte Quelle · Sicherheit: tief',
    uncertainText: 'Ich antworte nur, wenn eine Quelle von BAG oder CSS die Frage abdeckt. Deshalb rate ich hier nicht.',
    unclearTitle: 'Ich brauche noch eine Angabe',
    howContinue: 'Wie möchten Sie weiterfahren?',
    rephrase: 'Frage anders stellen',
    backToTopic: 'Zurück zu Franchise und Selbstbehalt',
    backToTopicQuestion: 'Was ist der Unterschied zwischen Franchise und Selbstbehalt?',
    comparePremiums: 'Prämien vergleichen auf priminfo.ch',
    callCss: 'Mit CSS-Beratung sprechen',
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
    samplePdf: 'Muster-PDF',
    sampleOnly: 'Bitte nur die zwei synthetischen Muster-PDFs verwenden. Keine echte Rechnung hochladen.',
    sampleTooLarge: 'Das Muster-PDF ist zu gross.',
    sampleDefaultQuestion: 'Wie ist diese Musterabrechnung aufgeteilt, und stimmt die Rechnung?',
    removePdf: 'Muster-PDF entfernen',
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
    modelUnavailable: 'Apertus ist gerade nicht erreichbar. Bitte versuchen Sie es später erneut.',
    consentTitle: 'Bevor Sie starten',
    consentText:
      'Der Assistent beantwortet allgemeine Fragen zur Kostenbeteiligung. Bitte nennen Sie keine persönlichen Daten. Mit «Akzeptieren» stimmen Sie den Nutzungsbedingungen und der Datenschutzerklärung zu.',
    consentAccept: 'Akzeptieren',
    consentDecline: 'Ablehnen',
    declinedTitle: 'Kein Problem.',
    declinedText:
      'Ohne Ihre Zustimmung verarbeite ich keine Fragen, auch nicht per Sprache. Hier finden Sie das Wichtigste trotzdem, ganz ohne Chat:',
    declinedFacts: 'Kurz erklärt',
    declinedContacts: 'Persönlich weiter',
    declinedSource: 'Quelle',
    declinedHint: 'Der Chat ist gesperrt, bis Sie zustimmen.',
    consentAgain: 'Doch zustimmen und chatten',
    terms: 'Nutzungsbedingungen',
    privacy: 'Datenschutzerklärung',
    termsPlaceholder: 'Platzhalter: Hier stehen später die Nutzungsbedingungen der CSS für den Assistenten.',
    privacyPlaceholder:
      'Platzhalter: Hier steht später die Datenschutzerklärung der CSS. Der Assistent speichert keine Gesprächsinhalte.',
    about: 'So arbeitet der Assistent',
    aboutIntro: 'Sie sprechen Mundart, der Assistent antwortet in Text. Jede Antwort mit Fakten zeigt ihre Quelle.',
    aboutStepTitles: ['Sprache erkennen', 'Antwort mit Quelle', 'Rechnen ohne KI', 'Grenzen'],
    aboutStepTexts: [
      'Whisper (Open Weights) schreibt Ihre Mundart mit. Sie sehen das Transkript in Ihrer Nachricht.',
      'Apertus, das offene Schweizer Sprachmodell, antwortet nur mit Inhalten aus BAG- und CSS-Quellen.',
      'Franchise und Selbstbehalt (10 %, max. CHF 700 pro Jahr, Kinder CHF 350) rechnet ein fester Rechner.',
      'Keine Quelle, keine Antwort. Keine persönliche Empfehlung, keine medizinische Beratung. Sonst nennt er Ihnen die passende CSS-Kontaktstelle.',
    ],
    aboutSovTitle: 'Souverän betrieben',
    aboutSovText:
      'Nur Apertus und offene Hilfsmodelle, kein geschlossener KI-Dienst. Ihre Aufnahme wird auf unserem Server in Text umgewandelt, an Apertus (CSCS, Schweiz) geht nur der Text.',
    aboutPrivacy: 'Das Gespräch wird nicht gespeichert. Der Verlauf bleibt nur in diesem Fenster.',
    aboutBack: 'Zurück zum Gespräch',
    newChat: 'Neues Gespräch',
  },
  fr: {
    calcTitle: 'Calcul (CHF)',
    calcNote: 'Calculé par le calculateur, pas par le modèle de langage.',
    summaryTitle: 'Résumé à emporter',
    summaryPrivacy: 'Sans nom ni numéro d’assuré.',
    nextSteps: 'Et ensuite',
    uncertainTitle: 'Pas de source sûre · Fiabilité : faible',
    uncertainText: 'Je réponds seulement si une source de l’OFSP ou de la CSS couvre la question. Je ne devine donc pas ici.',
    unclearTitle: 'Il me manque une information',
    howContinue: 'Comment souhaitez-vous continuer ?',
    rephrase: 'Reformuler la question',
    backToTopic: 'Revenir à la franchise et la quote-part',
    backToTopicQuestion: 'Quelle est la différence entre la franchise et la quote-part ?',
    comparePremiums: 'Comparer les primes sur priminfo.ch',
    callCss: 'Parler à un conseiller CSS',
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
    samplePdf: 'PDF d’exemple',
    sampleOnly: 'Veuillez utiliser seulement les deux PDF d’exemple synthétiques. Ne téléversez aucune vraie facture.',
    sampleTooLarge: 'Le PDF d’exemple est trop volumineux.',
    sampleDefaultQuestion: 'Comment ce décompte type est-il réparti, et le calcul est-il correct ?',
    removePdf: 'Retirer le PDF d’exemple',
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
    modelUnavailable: 'Apertus est momentanément indisponible. Veuillez réessayer plus tard.',
    consentTitle: 'Avant de commencer',
    consentText:
      'L’assistant répond à des questions générales sur la participation aux coûts. Veuillez ne pas indiquer de données personnelles. En cliquant sur «Accepter», vous acceptez les conditions d’utilisation et la déclaration de protection des données.',
    consentAccept: 'Accepter',
    consentDecline: 'Refuser',
    declinedTitle: 'Pas de problème.',
    declinedText:
      'Sans votre accord, je ne traite aucune question, ni écrite ni vocale. Voici quand même l’essentiel, sans chat :',
    declinedFacts: 'En bref',
    declinedContacts: 'Contact personnel',
    declinedSource: 'Source',
    declinedHint: 'Le chat reste bloqué tant que vous n’avez pas accepté.',
    consentAgain: 'Accepter et discuter',
    terms: 'Conditions d’utilisation',
    privacy: 'Protection des données',
    termsPlaceholder: 'Texte provisoire : les conditions d’utilisation de la CSS pour l’assistant figureront ici.',
    privacyPlaceholder:
      'Texte provisoire : la déclaration de protection des données de la CSS figurera ici. L’assistant n’enregistre pas le contenu des conversations.',
    about: 'Comment fonctionne l’assistant',
    aboutIntro: 'Vous parlez, l’assistant répond par écrit. Chaque réponse factuelle indique sa source.',
    aboutStepTitles: ['Reconnaître la parole', 'Réponse avec source', 'Calcul sans IA', 'Limites'],
    aboutStepTexts: [
      'Whisper (open weights) transcrit ce que vous dites. Vous voyez la transcription dans votre message.',
      'Apertus, le modèle de langage ouvert suisse, répond uniquement avec des contenus de l’OFSP et de la CSS.',
      'Franchise et quote-part (10 %, max. CHF 700 par an, enfants CHF 350) sont calculées par un calculateur fixe.',
      'Pas de source, pas de réponse. Pas de recommandation personnelle, pas de conseil médical. Sinon, il vous indique le bon contact CSS.',
    ],
    aboutSovTitle: 'Exploitation souveraine',
    aboutSovText:
      'Seulement Apertus et des modèles ouverts, aucun service d’IA fermé. Votre enregistrement est transcrit sur notre serveur, seul le texte va à Apertus (CSCS, Suisse).',
    aboutPrivacy: 'La conversation n’est pas enregistrée. L’historique reste uniquement dans cette fenêtre.',
    aboutBack: 'Retour à la conversation',
    newChat: 'Nouvelle conversation',
  },
  it: {
    calcTitle: 'Calcolo (CHF)',
    calcNote: 'Calcolato dal calcolatore, non dal modello linguistico.',
    summaryTitle: 'Riassunto da portare con sé',
    summaryPrivacy: 'Senza nome né numero d’assicurato.',
    nextSteps: 'Come procedere',
    uncertainTitle: 'Nessuna fonte sicura · Affidabilità: bassa',
    uncertainText: 'Rispondo solo se una fonte dell’UFSP o della CSS copre la domanda. Per questo qui non tiro a indovinare.',
    unclearTitle: 'Mi serve ancora un’informazione',
    howContinue: 'Come desidera continuare?',
    rephrase: 'Riformulare la domanda',
    backToTopic: 'Tornare a franchigia e aliquota',
    backToTopicQuestion: 'Qual è la differenza tra franchigia e aliquota percentuale?',
    comparePremiums: 'Confrontare i premi su priminfo.ch',
    callCss: 'Parlare con la consulenza CSS',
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
    samplePdf: 'PDF di esempio',
    sampleOnly: 'Utilizzi solo i due PDF di esempio sintetici. Non carichi fatture reali.',
    sampleTooLarge: 'Il PDF di esempio è troppo grande.',
    sampleDefaultQuestion: 'Come è ripartito questo conteggio di esempio, e il calcolo è corretto?',
    removePdf: 'Rimuovi PDF di esempio',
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
    modelUnavailable: 'Apertus non è al momento raggiungibile. Riprovi più tardi.',
    consentTitle: 'Prima di iniziare',
    consentText:
      'L’assistente risponde a domande generali sulla partecipazione ai costi. Per favore non indichi dati personali. Con «Accetto» accetta le condizioni d’uso e l’informativa sulla protezione dei dati.',
    consentAccept: 'Accetto',
    consentDecline: 'Rifiuto',
    declinedTitle: 'Nessun problema.',
    declinedText:
      'Senza il suo consenso non elaboro domande, né scritte né vocali. Ecco comunque l’essenziale, senza chat:',
    declinedFacts: 'In breve',
    declinedContacts: 'Contatto personale',
    declinedSource: 'Fonte',
    declinedHint: 'La chat resta bloccata finché non accetta.',
    consentAgain: 'Accetto e inizio la chat',
    terms: 'Condizioni d’uso',
    privacy: 'Protezione dei dati',
    termsPlaceholder: 'Testo provvisorio: qui figureranno le condizioni d’uso della CSS per l’assistente.',
    privacyPlaceholder:
      'Testo provvisorio: qui figurerà l’informativa sulla protezione dei dati della CSS. L’assistente non salva il contenuto delle conversazioni.',
    about: 'Come funziona l’assistente',
    aboutIntro: 'Lei parla, l’assistente risponde per iscritto. Ogni risposta con fatti indica la sua fonte.',
    aboutStepTitles: ['Riconoscere la voce', 'Risposta con fonte', 'Calcolo senza IA', 'Limiti'],
    aboutStepTexts: [
      'Whisper (open weights) trascrive ciò che dice. Vede la trascrizione nel suo messaggio.',
      'Apertus, il modello linguistico aperto svizzero, risponde solo con contenuti dell’UFSP e della CSS.',
      'Franchigia e aliquota (10 %, max. CHF 700 all’anno, bambini CHF 350) le calcola un calcolatore fisso.',
      'Nessuna fonte, nessuna risposta. Nessuna raccomandazione personale, nessuna consulenza medica. Altrimenti le indica il contatto CSS giusto.',
    ],
    aboutSovTitle: 'Gestione sovrana',
    aboutSovText:
      'Solo Apertus e modelli aperti, nessun servizio di IA chiuso. La registrazione viene trascritta sul nostro server, ad Apertus (CSCS, Svizzera) va solo il testo.',
    aboutPrivacy: 'La conversazione non viene salvata. La cronologia resta solo in questa finestra.',
    aboutBack: 'Torna alla conversazione',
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
