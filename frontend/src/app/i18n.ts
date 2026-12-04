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
    uncertainText: 'Dazu habe ich keine Quelle von BAG oder CSS gefunden. Bevor ich Ihnen etwas Falsches sage, rate ich lieber nicht.',
    unclearTitle: 'Ich brauche noch eine Angabe',
    howContinue: 'Wie darf ich Ihnen weiterhelfen?',
    rephrase: 'Frage anders stellen',
    backToTopic: 'Zurück zu Franchise und Selbstbehalt',
    backToTopicQuestion: 'Was ist der Unterschied zwischen Franchise und Selbstbehalt?',
    comparePremiums: 'Prämien vergleichen auf priminfo.ch',
    callCss: 'Mit CSS-Beratung sprechen',
    title: 'Assistent',
    subtitle: 'myCSS · Fragen zur Kostenbeteiligung',
    hello: ['Guten Morgen', 'Guten Tag', 'Guten Abend'],
    greeting:
      'Ich bin Ihr CSS-Assistent und erkläre Ihnen gerne, wie Franchise und Selbstbehalt funktionieren. Fragen Sie einfach, gerne auch auf Mundart.',
    feedbackAsk: 'War das hilfreich?',
    feedbackYes: 'Ja, hilfreich',
    feedbackNo: 'Nein, nicht hilfreich',
    feedbackThanks: 'Danke für Ihre Rückmeldung!',
    feedbackSorry: 'Danke. Stellen Sie die Frage gerne anders, oder rufen Sie uns an: 0844 277 277.',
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
    thinking: ['Ich suche in den Quellen von BAG und CSS …', 'Ich prüfe die Angaben …', 'Ich formuliere die Antwort …', 'Gleich fertig …'],
    recording: 'Aufnahme',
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
    repeat: 'Entschuldigung, das habe ich nicht ganz verstanden. Sagen Sie es bitte noch einmal?',
    textNotYet:
      'Danke. Antworten auf getippte Fragen kommen bald. Im Moment schreibe ich nur Sprachnachrichten auf.',
    micDenied: 'Ich komme leider nicht an Ihr Mikrofon. Kein Problem: Tippen Sie Ihre Frage einfach unten ein.',
    offline: 'Da hat etwas nicht geklappt, ich erreiche den Server gerade nicht. Versuchen Sie es bitte gleich noch einmal.',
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
      'Platzhalter: Hier steht später die Datenschutzerklärung der CSS. Der Server speichert keine Gesprächsinhalte.',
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
    aboutPrivacySaved:
      'Der Server speichert kein Gespräch. Ihre Gespräche bleiben nur auf diesem Gerät gespeichert, bis Sie sie löschen.',
    aboutBack: 'Zurück zum Gespräch',
    newChat: 'Neues Gespräch',
    chats: 'Meine Gespräche',
    backToChat: 'Zurück zum Gespräch',
    chatsEmpty: 'Noch keine gespeicherten Gespräche.',
    chatsNote:
      'Ihre Gespräche werden nur auf diesem Gerät in diesem Browser gespeichert, nicht auf dem Server. Nach 30 Tagen oder ab 20 Gesprächen werden die ältesten gelöscht. Sie können sie hier jederzeit löschen.',
    openChat: 'Gespräch öffnen',
    deleteChat: 'Gespräch löschen',
    deleteAll: 'Alle Gespräche löschen',
    deleteAllConfirm: 'Wirklich alle löschen?',
    removedPersonalData: '[entfernt: persönliche Daten]',
    consentSaving:
      'Ihre Gespräche werden nur auf diesem Gerät gespeichert, damit Sie sie später fortsetzen können. Sie können sie jederzeit löschen.',
  },
  fr: {
    calcTitle: 'Calcul (CHF)',
    calcNote: 'Calculé par le calculateur, pas par le modèle de langage.',
    summaryTitle: 'Résumé à emporter',
    summaryPrivacy: 'Sans nom ni numéro d’assuré.',
    nextSteps: 'Et ensuite',
    uncertainTitle: 'Pas de source sûre · Fiabilité : faible',
    uncertainText: 'Je n’ai trouvé aucune source de l’OFSP ou de la CSS à ce sujet. Plutôt que de vous dire quelque chose de faux, je préfère ne pas deviner.',
    unclearTitle: 'Il me manque une information',
    howContinue: 'Comment puis-je vous aider ?',
    rephrase: 'Reformuler la question',
    backToTopic: 'Revenir à la franchise et la quote-part',
    backToTopicQuestion: 'Quelle est la différence entre la franchise et la quote-part ?',
    comparePremiums: 'Comparer les primes sur priminfo.ch',
    callCss: 'Parler à un conseiller CSS',
    title: 'Assistant',
    subtitle: 'myCSS · Questions sur la participation aux coûts',
    hello: ['Bonjour', 'Bonjour', 'Bonsoir'],
    greeting:
      'Je suis votre assistant CSS et je vous explique volontiers comment fonctionnent la franchise et la quote-part. Posez simplement votre question.',
    feedbackAsk: 'Cela vous a-t-il aidé ?',
    feedbackYes: 'Oui, utile',
    feedbackNo: 'Non, pas utile',
    feedbackThanks: 'Merci pour votre retour !',
    feedbackSorry: 'Merci. N’hésitez pas à reformuler, ou appelez-nous : 0844 277 277.',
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
    thinking: ['Je cherche dans les sources de l’OFSP et de la CSS …', 'Je vérifie les informations …', 'Je formule la réponse …', 'Presque terminé …'],
    recording: 'Enregistrement',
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
    repeat: 'Pardon, je n’ai pas bien compris. Pouvez-vous répéter ?',
    textNotYet:
      'Merci. Les réponses aux questions écrites arrivent bientôt. Pour l’instant, je transcris seulement les messages vocaux.',
    micDenied: 'Je n’ai malheureusement pas accès au micro. Pas de souci : écrivez simplement votre question ci-dessous.',
    offline: 'Quelque chose n’a pas fonctionné, le serveur ne répond pas. Réessayez dans un instant.',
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
      'Texte provisoire : la déclaration de protection des données de la CSS figurera ici. Le serveur n’enregistre pas le contenu des conversations.',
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
    aboutPrivacySaved:
      'Le serveur n’enregistre aucune conversation. Vos conversations restent seulement sur cet appareil, jusqu’à ce que vous les supprimiez.',
    aboutBack: 'Retour à la conversation',
    newChat: 'Nouvelle conversation',
    chats: 'Mes conversations',
    backToChat: 'Retour à la conversation',
    chatsEmpty: 'Aucune conversation enregistrée.',
    chatsNote:
      'Vos conversations sont enregistrées uniquement sur cet appareil, dans ce navigateur, et non sur le serveur. Après 30 jours ou au-delà de 20 conversations, les plus anciennes sont supprimées. Vous pouvez les supprimer ici à tout moment.',
    openChat: 'Ouvrir la conversation',
    deleteChat: 'Supprimer la conversation',
    deleteAll: 'Supprimer toutes les conversations',
    deleteAllConfirm: 'Vraiment tout supprimer ?',
    removedPersonalData: '[supprimé : données personnelles]',
    consentSaving:
      'Vos conversations sont enregistrées uniquement sur cet appareil, pour que vous puissiez les reprendre plus tard. Vous pouvez les supprimer à tout moment.',
  },
  it: {
    calcTitle: 'Calcolo (CHF)',
    calcNote: 'Calcolato dal calcolatore, non dal modello linguistico.',
    summaryTitle: 'Riassunto da portare con sé',
    summaryPrivacy: 'Senza nome né numero d’assicurato.',
    nextSteps: 'Come procedere',
    uncertainTitle: 'Nessuna fonte sicura · Affidabilità: bassa',
    uncertainText: 'Non ho trovato una fonte dell’UFSP o della CSS su questo. Piuttosto che dirle qualcosa di sbagliato, preferisco non tirare a indovinare.',
    unclearTitle: 'Mi serve ancora un’informazione',
    howContinue: 'Come posso aiutarla?',
    rephrase: 'Riformulare la domanda',
    backToTopic: 'Tornare a franchigia e aliquota',
    backToTopicQuestion: 'Qual è la differenza tra franchigia e aliquota percentuale?',
    comparePremiums: 'Confrontare i premi su priminfo.ch',
    callCss: 'Parlare con la consulenza CSS',
    title: 'Assistente',
    subtitle: 'myCSS · Domande sulla partecipazione ai costi',
    hello: ['Buongiorno', 'Buongiorno', 'Buonasera'],
    greeting:
      'Sono il suo assistente CSS e le spiego volentieri come funzionano la franchigia e l’aliquota percentuale. Chieda pure.',
    feedbackAsk: 'Le è stato utile?',
    feedbackYes: 'Sì, utile',
    feedbackNo: 'No, non utile',
    feedbackThanks: 'Grazie per il riscontro!',
    feedbackSorry: 'Grazie. Può riformulare la domanda o chiamarci: 0844 277 277.',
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
    thinking: ['Cerco nelle fonti dell’UFSP e della CSS …', 'Verifico le informazioni …', 'Formulo la risposta …', 'Quasi fatto …'],
    recording: 'Registrazione',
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
    repeat: 'Mi scusi, non ho capito bene. Può ripetere?',
    textNotYet:
      'Grazie. Le risposte alle domande scritte arriveranno presto. Per ora trascrivo solo i messaggi vocali.',
    micDenied: 'Purtroppo non ho accesso al microfono. Nessun problema: scriva la sua domanda qui sotto.',
    offline: 'Qualcosa non ha funzionato, il server non risponde. Riprovi tra un attimo.',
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
      'Testo provvisorio: qui figurerà l’informativa sulla protezione dei dati della CSS. Il server non salva il contenuto delle conversazioni.',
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
    aboutPrivacySaved:
      'Il server non salva alcuna conversazione. Le sue conversazioni restano solo su questo dispositivo, finché non le elimina.',
    aboutBack: 'Torna alla conversazione',
    newChat: 'Nuova conversazione',
    chats: 'Le mie conversazioni',
    backToChat: 'Torna alla conversazione',
    chatsEmpty: 'Ancora nessuna conversazione salvata.',
    chatsNote:
      'Le sue conversazioni sono salvate solo su questo dispositivo, in questo browser, non sul server. Dopo 30 giorni o oltre 20 conversazioni, le più vecchie vengono eliminate. Può eliminarle qui in qualsiasi momento.',
    openChat: 'Apri la conversazione',
    deleteChat: 'Elimina la conversazione',
    deleteAll: 'Elimina tutte le conversazioni',
    deleteAllConfirm: 'Eliminare davvero tutto?',
    removedPersonalData: '[rimosso: dati personali]',
    consentSaving:
      'Le sue conversazioni sono salvate solo su questo dispositivo, così può riprenderle più tardi. Può eliminarle in qualsiasi momento.',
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
