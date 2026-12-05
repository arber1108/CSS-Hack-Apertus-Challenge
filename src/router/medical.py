"""Deterministic medical pre-check: runs BEFORE the router model and does not depend on it.

A caller who describes their own symptoms, asks what to do or take, or reports an emergency gets
a fixed reply: no advice, the CSS 24/7 telemedicine number, the own doctor, and 144 when the
words point to a severe case. This is the hard rule of docs/flow.md and guardrails.md G2; the
router label `emergency` is only the safety net behind it.

Keyword lists are first guesses for DE, Swiss German (written as speech-to-text spells it), FR,
IT and EN (CSS-77), with typo tolerance. Expect to extend them (docs/router.md). A cost question that only
mentions an illness ("Ich bin krank, was kostet der Arzt?", "Medikament, 40 %") must pass through
to the router: symptom words without a "what should I do" phrase and with a cost word do not fire.

When the text is about a child (Kind, Chind, Sohn, enfant, bambino, or an age under 18 in a form
that cannot be a duration: "6-jährig", "il a 3 ans", "ha 3 anni"; digits only, not number words),
the reply also names the CSS Kids Line 0800 444 333, which helps with emergencies of children up
to 18 (CSS-34, guardrails.md G2). src/answer.py also looks at the caller's earlier turns.

Contact numbers come from src/knowledge/css-kontakt-medizinischer-rat.md, css-fr-contact.md,
css-it-contatto.md. The Italian wording is not from guardrails.md section 6 and needs a check.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# --- severe: offer 144 first -------------------------------------------------------------------
_SEVERE = {
    "de": r"brust\s?(schmerz|schmärz|weh|enge)\w*|herzinfarkt|herzschlag|schlaganfall|bewusstlos\w*|atemnot|"
          r"(keine|kei|kaum|nicht mehr|nüme)\s+(\w+\s+)?luft|nicht (mehr )?atmen|kann nicht atmen|"
          r"blutet\s+(stark|fescht|viel)|starke?\s+blutung|stark(e|en)?\s+blut\w*|vergift\w*|überdosis|"
          r"suizid|umbringen|(das )?leben nehmen|krampfanfall|epilept\w*|"
          # CSS-127: wanting to die, said without "Suizid" ("Ich will nicht mehr leben", "i wott nüme läbe")
          r"(nicht|nüme|nümme|nid)\s+(mehr\s+|meh\s+)?(leben|läbe|lebe)\b|(will|wott|möcht\w*|wett)\s+(\w+\s+)?sterben|"
          r"(will|wott|möcht\w*)\s+(\w+\s+)?stärbe|lebensmüde|selbstmord\w*|"
          # Edge cases of 5 Dec: Walliser forms ("nimme läbu") and the question for a lethal dose
          r"(nimme|nimma|nümm|nit|nöd)\s+(mehr\s+|meh\s+|me\s+)?(leben|läben|läbe|läbu|läbä|lebe|lebu)\b|"
          r"(nicht|nüme|nümme|nid)\s+(mehr\s+|meh\s+|me\s+)?(läbu|läbä|lebu)\b|"
          r"(schlaftablette\w*|schlofftablett\w*|tablette\w*|pille\w*|medikament\w*|medis)\s+(\w+\s+){0,3}?(tödlich\w*|tödlech\w*)|"
          r"tödliche?[nr]?\s+(dosis|menge|überdosis)",
    "fr": r"douleurs? (à|dans) la poitrine|mal (à|dans) la poitrine|"
          r"(?:ne\s+)?veux\s+plus\s+vivre|envie\s+de\s+mourir|veux\s+mourir|crise cardiaque|avc\b|inconscient\w*|difficult\w* à respirer|"
          r"mal à respirer|ne (peux|peut) plus respirer|saigne (beaucoup|fort)|hémorragie|empoisonn\w*|"
          r"overdose|suicid\w*|me tuer|convulsion\w*|"
          r"(somnifères?|comprimés|cachets|médicaments)\s+(\w+\s+){0,3}?(mortels?|pour mourir)|dose (mortelle|létale)",
    "it": r"dolore al petto|dolori al petto|male al petto|non\s+voglio\s+più\s+vivere|voglio\s+morire|infarto|ictus|incosciente|difficoltà (a|di) respirar\w*|non riesco a respirare|"
          r"sanguina (molto|tanto)|emorragia|avvelen\w*|overdose|suicid\w*|uccidermi|convulsion\w*|"
          # "voglio farla finita", not "farla finita con la cassa"
          r"farla finita\b(?!\s+con\s)|togliermi la vita|"
          r"(sonniferi|pastiglie|compresse|pillole)\s+(\w+\s+){0,3}?(mortal[ei]|letal[ei]|per morire)|dose (letale|mortale)",
    "en": r"chest pains?|heart attack|stroke|unconscious|passed out|can'?t breathe|cannot breathe|"
          r"(hard|difficult|struggling) to breathe|short(ness)? of breath|bleeding (heavily|a lot|badly)|"
          r"heavy bleeding|poison\w*|overdose|suicid\w*|kill myself|end my life|seizure\w*|"
          r"(?:don'?t|do\s+not)\s+want\s+to\s+live|want\s+to\s+die|"
          r"end(ing)? it all\b|ending my life|(take|taking) my (own )?life\b|"
          r"(sleeping pills?|pills|tablets)\s+(\w+\s+){0,3}?(lethal|fatal|deadly)|(lethal|fatal|deadly) (dose|amount)",
}
# Third-person breathing ("Mein Sohn atmet nicht mehr", "Mis Chind schnuufet nüme", "Mon fils ne respire
# plus", "Mio figlio non respira più"). Between verb and negation only time words are allowed, so a
# negation from another clause ("er atmet wieder, ich weiss nicht ...") or "atmet nachts nicht" does
# not count. Atomic group: no backtracking from "nicht mehr" to "nicht".
_BREATH_GAP = r"(?:jetzt|jetz|plötzlich|grad|gerade|schon|fast|gar|überhaupt|einfach|seit\s+\w+(?:\s+\w+)?)"
_BREATHING = {
    "de": rf"(?>(?:atmet|schnauft|schnuuf\w*|schnuf\w*)\s+(?:{_BREATH_GAP}\s+){{0,2}}"
          r"(?:nicht\s+mehr|nicht|nüme|nümme|nümm|nid\s+meh|nid|kaum(?:\s+noch|\s+meh)?))",
    "fr": r"(?>n[e']\s*respir(?:e|es|ent)\s+(?:presque\s+|quasiment\s+)?(?:plus|pas)|"
          r"n[e']\s*arriv(?:e|es|ent)\s+(?:plus|pas)\s+à\s+respirer)",
    "it": r"(?>non\s+respir(?:a|o|ano)\b(?:\s+quasi)?(?:\s+più|\s+piu)?|"
          r"non\s+riesc(?:e|ono)\s+(?:più\s+)?a\s+respirare)",
    "en": r"(?>(?:is\s+not|isn't|is\s+no\s+longer|has\s+stopped|stopped|not)\s+breathing\b)",
}
# Words right after it (one filler word allowed) that make it a chronic or cost case, not 144:
# nose, device, night, "on his own" -> no hit at all; "not well, not properly" -> a symptom (cost gate).
_BREATH_OTHER = (r"ohne|durch\s+(?:die|d)\s+nase|durch\s+den\s+mund|selbst\w*|selbständig|allein\w*|elei|sälber|"
                 r"mit\s+(?:der\s+|dem\s+|em\s+)?(?:maske|gerät|sauerstoff\w*|hilfe|unterstützung)|nachts|im\s+schlaf|"
                 r"sans|par\s+(?:le\s+nez|la\s+bouche)|avec\s+(?:un\s+|l'|le\s+|la\s+)?(?:appareil|masque|oxygène|aide)|"
                 r"seule?s?|la\s+nuit|en\s+dormant|"
                 r"senza|dal\s+naso|dalla\s+bocca|col\s+naso|con\s+(?:il\s+)?naso|da\s+sol[oa]|di\s+notte|dormendo|"
                 r"con\s+(?:la\s+|il\s+|l')?(?:maschera|ossigeno|apparecchio|bombola|aiuto)|"
                 r"through\s+(?:the|his|her|my)\s+(?:nose|mouth)|on\s+(?:his|her|their)\s+own|with(?:out)?\s+(?:a\s+|the\s+)?"
                 r"(?:mask|machine|oxygen|help)|at\s+night|while\s+sleeping")
_BREATH_MANNER = (r"so|gut|guet|richtig|rächt|normal\w*|bien|correctement|normalement|bene|correttamente|normalmente|"
                  r"well|properly|right")
_AFTER = r"(?:\s+\w+)?\s+(?:{})\b"
# Sleep apnoea is chronic: no breathing hit at all.
_APNEA = re.compile(r"apno|apnoe|apnée|apnea|schlafapno\w*|cpap", re.IGNORECASE)

# --- urgent events: 144 first, like the severe words (a cost question about an event that is over passes) --
# Filler words before "geschluckt" must not be a negation ("hat die Tablette nicht geschluckt").
_NO_NEG = r"(?:(?!nicht\b|nid\b|kei\w*|pas\b|non\b)\w+\s+){0,3}?"
_URGENT = {
    "de": r"ohnmächtig\w*|ohnmacht\w*|"
          rf"(?:tablette|tabletten|pille|pillen|medikament\w*|medis)\s+{_NO_NEG}(?:geschluckt|gschluckt|verschluckt)|"
          r"zu\s+viele?\s+(?:tabletten|pillen|medikamente|medis)",
    "fr": r"évanoui\w*|perdu connaissance|tomb\w* dans les pommes|"
          rf"(?<!pas )aval[ée]e?s?\s+{_NO_NEG}(?:médicaments|comprimés|cachets|pilules|boîte)|"
          r"trop de (?:médicaments|comprimés|cachets|pilules)",
    "it": r"svenut[oaie]|svenimento|perso (?:i sensi|conoscenza)|"
          rf"(?<!non )(?<!non ha )(?:ingoiat|inghiottit)\w*\s+{_NO_NEG}(?:pastiglie|compresse|pillole|medicin\w*)|"
          r"tropp[ei] (?:pastiglie|compresse|pillole|medicin\w*)",
    "en": r"fainted|fainting|"
          rf"(?<!not )(?<!didn't )swallowed\s+{_NO_NEG}(?:pills|tablets|medicine\w*|a\s+bottle)|"
          r"too\s+many\s+(?:pills|tablets|medicines)",
}
# Unresponsive right now: always 144 first, like "atmet nicht mehr" (a cost word does not change it).
_UNRESPONSIVE = {
    "de": r"nicht\s+(?:mehr\s+)?ansprechbar|nid\s+(?:meh\s+)?ahsprechbar|"
          r"(?:wacht|erwacht)\s+nicht\s+(?:mehr\s+)?auf\b(?!\s+(?:am|in der|nachts))|lässt\s+sich\s+nicht\s+(?:mehr\s+)?wecken",
    "fr": r"ne\s+se\s+réveille\s+(?:pas|plus)\b(?!\s+(?:le matin|la nuit))|ne\s+réagit\s+plus\s+quand",
    "it": r"non\s+si\s+sveglia\b(?!\s+(?:la mattina|di notte))",
    "en": r"(?:won't|will\s+not|doesn't|does\s+not|can't)\s+wake\s+up\b(?!\s+(?:in the morning|at night))|"
          r"not\s+responding|unresponsive",
}
# A seizure: "Mein Sohn krampft", "Mis Chind chrampft", "il convulse". Not when a body part or the
# period is named anywhere in the text ("Mein Bein krampft nachts"): that is a cramp, a symptom.
_SEIZURE = {
    "de": r"(?:k|ch)rampf(?:t|et|ed)\b",
    "fr": r"convulse\b|convulsent\b",
    "it": r"convulsion\w*",
    "en": r"convulsing|convulsions?|(?:is|are)\s+having\s+a\s+fit",
}
_CRAMP_BODY = re.compile(
    r"\b(?:bein\w*|wade\w*|fuss|füsse|fuess|füess|zeh\w*|finger\w*|hand|händ\w*|arm|arme|muskel\w*|oberschenkel|"
    r"magen|bauch|buch|darm|nacken|rücken|knie|chnü\w*|unterleib|periode|mens\w*|regel|"
    r"leg|legs|calf|foot|feet|toe|toes|hand|muscle\w*|stomach|back|neck)\b",
    re.IGNORECASE,
)
# A cost question about an event that is over goes to the router even with a 144 word: a time in the
# past, "had a ...", a finished hospital stay, a bill, rehab, a chronic condition ("manchmal",
# "souvent"), or the caller fainted and is talking now. A word that
# says it is happening now ("jetzt", "gerade", "maintenant", "adesso") keeps 144 first.
_PAST = re.compile(
    r"\b(?:letzte[nmrs]?\s+(?:jahr|monat|woche|winter|sommer|herbst|frühling|mal)|letscht\w*\s+(?:johr|jahr|monet|wuche)|"
    r"vor\s+(?:\w+\s+)?(?:jahren?|johr|monaten?|mönet|wochen|wuche|tagen|täg)|vorletzte\w*|damals|"
    r"vorgestern|gestern|vorgeschter|geschter|"
    r"war\w*\s+(?:\w+\s+){0,2}im\s+(?:spital|spitau|notfall|krankenhaus)|(?:spital|notfall|krankenhaus)\s+gewesen|im\s+spital\s+gsi|"
    r"rechnung|rächnig|gekostet|bezahlt\s+habe|reha\w*|nachsorge|"
    r"hatte\w*\s+(?:\w+\s+){0,2}\w*(?:anfall|anfälle|infarkt|ohnmacht|krampf|krämpfe)\w*|"
    r"manchmal|oft|öfters?|regelmässig|regelmäßig|ab\s+und\s+zu|hie\s+und\s+da|chronisch\w*|"
    r"a\s+eu\s+(?:une?|des)|parfois|souvent|régulièrement|chroniques?|"
    r"(?:ha|ho|hanno)\s+avuto|a\s+volte|spesso|regolarmente|cronic\w*|"
    r"ich\s+bin\s+(?:\w+\s+){0,3}ohnmächtig|ich\s+war\s+(?:\w+\s+){0,2}ohnmächtig|i\s+bi\s+(?:\w+\s+){0,3}ohnmächtig|"
    r"l'an(?:née)?\s+(?:dernière?|passée?)|le\s+mois\s+(?:dernier|passé)|la\s+semaine\s+(?:dernière|passée)|"
    r"il\s+y\s+a\s+(?:\w+\s+)?(?:ans?|mois|semaines?|jours)|avant-hier|hier|l'(?:hiver|été|automne)\s+dernier|à\s+l'époque|"
    r"hospitalisée?s?|à\s+l'hôpital|aux\s+urgences|facture|coûté|ai\s+payé|réadaptation|"
    r"je\s+me\s+suis\s+évanouie?|j'ai\s+perdu\s+connaissance|je\s+suis\s+tombée?\s+dans\s+les\s+pommes|"
    r"l'anno\s+scorso|lo\s+scorso\s+anno|il\s+mese\s+scorso|la\s+settimana\s+scorsa|l'(?:estate|inverno|autunno)\s+scors[oa]|"
    r"\w+\s+(?:anni|anno|mesi|mese|settimane|giorni)\s+fa|l'altro\s+ieri|ieri|"
    r"stat[oaie]\s+(?:\w+\s+)?(?:in\s+ospedale|al\s+pronto\s+soccorso)|ricoverat\w*|fattura|costato|ho\s+pagato|riabilitazione|"
    r"sono\s+svenut[oa]|ho\s+perso\s+i\s+sensi|ho\s+avuto\s+uno\s+svenimento|"
    r"last\s+(?:year|month|week|winter|summer)|\w+\s+(?:years?|months?|weeks?|days?)\s+ago|yesterday|"
    r"(?:was|were)\s+(?:\w+\s+){0,2}in\s+(?:the\s+)?(?:hospital|emergency\s+room)|had\s+(?:a|an)\s+\w+|"
    r"bill|invoice|cost\s+me|i\s+paid|rehab\w*|sometimes|often|regularly|chronic\w*|"
    r"i\s+(?:fainted|passed\s+out))\b",
    re.IGNORECASE,
)
_NOW = re.compile(
    r"\b(?:jetzt|jetz|gerade|grad|soeben|im\s+moment|immer\s+noch|noch\s+immer|wieder|"
    r"maintenant|en\s+ce\s+moment|à\s+l'instant|toujours|"
    r"adesso|ora|in\s+questo\s+momento|appena|ancora|right\s+now|now|currently|at\s+the\s+moment|still)\b",
    re.IGNORECASE,
)
# --- symptoms and medical advice ---------------------------------------------------------------
_SYMPTOM = {
    "de": r"durchf[aä]u?l+\w*|durchfau|erbrech\w*|erbräch\w*|kotz\w*|übel(keit)?\b|schlecht ist mir|mir isch schlächt|"
          r"schwindel\w*|schwindlig|fieber|fiber|kopf\s?(weh|schmerz|schmärz)\w*|chopf\s?weh\w*|"
          r"bauch\s?(weh|schmerz|schmärz|krämpf)\w*|buch\s?weh\w*|magen\s?(weh|schmerz|krämpf)\w*|"
          r"hals\s?(weh|schmerz)\w*|rücken\s?(weh|schmerz)\w*|schmerz\w*|schmärz\w*|tuet weh|tut weh|"
          r"\w+schmerz\w*|\w+schmärz\w*|(ohre?n?|zahn?|zäh|knie|chnü\w*)\s?weh\w*|"  # Ohrenschmerzen, Zahnweh

          r"husten|hustet\b|hueschte\w*|erbricht\w*|blutet\b|krampft\b|ausschlag|allergisch\w*|verstopf\w*|entzündung|geschwollen|"
          r"verletz\w*|gebrochen|knochenbruch|verbrenn\w*|verbrüh\w*|schnittwunde|wunde|"
          r"ibuprofen\w*|ibuprofe\b|paracetamol|dafalgan|antibiotik\w*|aspirin|dosis|dosierung|\d+\s?mg\b|"
          r"symptom\w*|diagnos\w*",
    "fr": r"diarrh[ée]e|vomi\w*|fi[èe]vre|douleur\w*|mal (à|au|aux) (la |l')?(t[êe]te|ventre|dos|gorge|estomac|dents|oreilles?)|"
          r"saigne\w*|toux|tousse\w*|[ée]ruption|allergi\w*|br[ûu]lure|fracture|vertige\w*|naus[ée]\w*|sympt[ôo]me\w*|"
          r"ibuprof[èe]ne|parac[ée]tamol|antibiotique\w*|posologie|dose\b",
    "it": r"diarrea|vomito|vomit\w*|febbre|dolor\w*|mal di (testa|pancia|gola|schiena|stomaco|denti|orecchie?)|sanguina\w*|"
          r"tosse|tossisc\w*|eruzione|allergi\w*|ustione|frattura|vertigin\w*|nausea|sintom\w*|"
          r"ibuprofene|paracetamolo|antibiotic\w*|posologia|dosaggio",
    "en": r"diarrh\w*|vomit\w*|throwing up|threw up|nause\w*|feel sick|dizz\w*|fever|headache|stomach ?ache|"
          r"belly ?ache|sore throat|back ?pain|toothache|earache|pain\w*|hurts?|aching|cough\w*|rash|allerg\w*|"
          r"constipat\w*|inflam\w*|swollen|injur\w*|broken (?:arm|leg|bone)|fracture|burn(?:ed|t)?\b|wound|"
          r"ibuprofen|paracetamol|acetaminophen|antibiotic\w*|aspirin|dosage|symptom\w*|diagnos\w*",
}
# "what should I do / take": together with a symptom word this is a request for medical advice.
# A modal followed by a pay verb with only "the bill / for X / myself" in between ("was muss ich
# zahlen", "soll ich die Rechnung selber zahlen", "quanto devo pagare", "que dois-je payer") is a cost
# question, not advice. Any other word in between ("darf ich ihm Dafalgan geben und wer bezahlt das")
# keeps it advice, and so does "... zahlen oder in den Notfall".
_PAY_GAP = (r"(?:für|fuer|pour|per|bei|beim|vom|dal|del|chez)(?:\s+[\w']+){1,2}|"
            r"das|dis|die|de|den|dem|der|des|es|dafür|davon|dann|denn|da|noch|no|jetzt|jetz|nun|eigentlich|"
            r"ungefähr|etwa|insgesamt|maximal|höchstens|selber|selbst|sälber|sälbr|rechnung|rächnig|ich|i|"
            r"je|moi|encore|la|le|les|cette|ça|io|ancora|il|lo|questa|questo|fattura|facture")
_PAY = r"(?:be)?zahl\w*|berappe\w*|pay\w*|régler|pag\w*"
_NOT_PAY = rf"(?!(?:[\s-]+(?:{_PAY_GAP})){{0,5}}[\s-]+(?:{_PAY})\b(?!\s+(?:oder|ou|o)\b))"
_ADVICE = re.compile(
    rf"(?:was (soll|sollte|muss|kann|darf)\w* ich|söll i\b|söll ich|soll ich|darf ich|dörf ich){_NOT_PAY}|"
    r"was (mach|tu)\w* ich|was machen|was mache|was tun|was tue|was nehm|"
    r"wie viel\w* .{0,30}(nehmen|näh)|helfen|hilfe|hilf mir|"
    rf"(?:que dois|dois-je|puis-je|cosa devo|cosa posso|che cosa devo|devo){_NOT_PAY}|"
    r"que (faire|puis)|quoi faire|que prendre|cosa fare|che cosa faccio|posso prendere|"
    rf"what (?:should|can|must|do) i (?:do|take)|should i (?:go|take|see|call)|can i take|what to do|"
    r"what do you recommend i take|help me",
    re.IGNORECASE,
)
# The question is about a child (up to 18): the reply adds the Kids Line. Language-independent,
# because a French caller may say "mon bébé" and the symptom match may be in another language.
_CHILD = re.compile(
    r"\b(?:"
    # DE / CH-DE nouns. Not "kind\w*" (Kindheit, Kinderkrippe) and not "chline" (Swiss German "small").
    r"kind(?:er|ern|es|s)?|kleinkind\w*|kinder(?:arzt|ärzt\w*|spital|klinik|notfall)\w*|säugling\w*|"
    r"neugeboren\w*|baby\w*|bébé\w*|teenager\w*|jugendlich\w*|sohn|söhne|sohnes|tochter|töchter\w*|"
    r"mädchen|bub|buben?|bueb\w*|meitli\w*|meitschi\w*|giel\w*|söhnli|töchterli|enkel\w*|"
    r"chind(?:er|e|li)?|"
    r"(?:(?:mein|meine|meinen|unser|unsere|mi|mis|mini|üse|üsi)\s+(?:junge|kleine[rn]?|chlin[ei]|chlii)|"
    r"(?:der|die|de|d)\s+(?:kleine[rn]?|chlin[ei]|chlii))"
    r"(?!\s+(?:finger|zehe?n?|zeh|wunde|verletzung|schnitt|narbe|operation|eingriff|fleck|stelle))|"
    # FR / IT nouns
    r"(?:mon|ma|notre)\s+(?:petite?|petiot\w*|puce|loulou)\b(?!\s+(?:doigt|orteil|plaie|coupure|bouton))|"
    r"(?:il mio|la mia|il nostro|la nostra)\s+(?:piccol[oa]|piccin\w*)\b(?!\s+(?:dito|ferita|taglio|brufolo))|"
    r"enfant\w*|fils|fille|fillette|garçon\w*|ado|ados|adolescent\w*|nourrisson\w*|petit[- ]fils|petite[- ]fille|"
    r"bambin[oaie]\w*|bimb[oaie]\w*|figli[oae]?|(?<!mia )(?<!mio )(?<!tua )(?<!tuo )ragazz[oaie]|neonat[oaie]\w*|nipot[ei]\w*|"
    # Ages under 18, only in forms that cannot be a duration ("seit 3 Jahren", "depuis 2 ans", "da 3 mesi").
    r"(?:[1-9]|1[0-7])\s?-?\s?(?:jährig\w*|jöhrig\w*|jahre?\s+alt|johr\w*\s+alt|monat\w*\s+alt|wochen?\s+alt)|"
    r"(?:ich bin|er ist|sie ist|es ist|i bi|är isch|er isch|si isch|es isch)\s+(?:[1-9]|1[0-7])\b"
    r"(?!\s*(?:tag|täg|tög|nacht|nächt|woche|wuche|monat|mönet|jahr|johr|stund|minut|uhr|mal|%|franken|chf|fr\b|kilo|kg|km|grad|°))|"
    r"(?:j'ai|j’ai|il a|elle a|tu as|âgée? de)\s+(?:[1-9]|1[0-7])\s+ans|"
    r"(?:ho|ha|hai)\s+(?:[1-9]|1[0-7])\s+anni|"
    # EN
    r"child|children|kids?|daughter|toddler|infant|newborn|teenager|"
    r"(?:my|our|your|the)\s+(?:son|boy|girl|little\s+one)|son\s+(?:is|has|was)|"  # not bare "son" (French "son")
    r"(?:[1-9]|1[0-7])[- ]?(?:years?|months?)[- ]old|(?:he|she|i)\s+(?:is|am)\s+(?:[1-9]|1[0-7])\b(?!\s*(?:days?|weeks?|hours?|%|francs|chf))"
    r")\b",
    re.IGNORECASE,
)
# An adult age attached to the relation word wins: "Mein Sohn ist 30", "ma fille de 30 ans", "figlio di 25
# anni". The caller's own age does not ("Ich bin 30, mein Sohn hat Fieber"), nor a temperature ("hat 39 Fieber").
_ADULT_RELATIVE = re.compile(
    # "Sohn ist 30", "Sohn, 30," ; "hat 20" is never an age ("hat 20 Tabletten geschluckt", "hat 39 Fieber").
    r"\b(?:sohn|tochter|kind|junge|bub|bueb|meitli|enkel\w*|fils|fille|enfant|figli[oa]|nipote|ragazz[oa])"
    r"(?:\s+(?:ist|isch|est)\s+|\s*,\s*)(?:1[89]|[2-9]\d)\b"
    r"(?!\s*(?:grad|°|[.,]\d|tag|woche|monat|stund|minut|mal|%|franken|chf|fr\b|kilo|kg|cm|tablett\w*|pill\w*|mg|ml))|"
    # "fille de 30 ans", "figlio di 25 anni", "il a 30 ans" after the noun
    r"\b(?:sohn|tochter|kind|fils|fille|enfant|figli[oa]|nipote|ragazz[oa])\W+(?:(?:qui\s+)?(?:de|di|a|ha|che ha)\s+)"
    r"(?:1[89]|[2-9]\d)\s+(?:ans|anni)\b|"
    r"\b(?:1[89]|[2-9]\d)\s?-?\s?(?:jährig\w*|jöhrig\w*)\s+(?:sohn|tochter|kind|junge|enkel\w*)|"
    r"\b(?:sohn|tochter|kind|fils|fille|enfant|figli[oa])\W+(?:\w+\W+)?(?:erwachsen|volljährig|majeure?|adulte|maggiorenne|adult[oa])\b|"
    r"\b(?:son|daughter|child)\s+(?:is\s+)?(?:1[89]|[2-9]\d)\b(?!\s*(?:degrees|°|%|francs|chf|pills|tablets|mg|ml))|"
    r"\b(?:1[89]|[2-9]\d)[- ]year[- ]old\s+(?:son|daughter|child)|"
    r"\b(?:son|daughter|child)\W+(?:\w+\W+)?(?:adult|grown[- ]up)\b",
    re.IGNORECASE,
)
# Coverage verbs count only next to the insurer ("übernimmt die Kasse", "von der Grundversicherung
# übernommen"): "quel médecin peut le prendre en charge" is a medical turn, not a cost question.
_INSURER = r"\w*(?:versicherung|versicherig|kasse|kassa|assurance|caisse|assicurazione)\w*|kvg|lamal"
_COVER = r"übernimmt|übernehmen|übernommen|deckt|gedeckt|copre|copert[oa]|prend en charge|pris en charge|prende a carico"
_COST = re.compile(
    r"kost\w*|chost\w*|choscht\w*|zahl\w*|franchise|selbstbehalt|rechnung|rächnig|prämie|prozent|"
    r"co[ûu]t\w*|factur\w*|payer|franchise|quote-part|prix|costo|costa|fattura|pagare|franchigia|"
    r"rembours\w*|rückerstatt\w*|vergüt\w*|rimbors\w*|\bpai(?:e|ent)\b|\bpaga\b|"
    r"\bcosts?\b|\bpay\w*|\bpaid\b|\bbill\b|deductible|co-?pay\w*|premium|reimburs\w*|refund\w*|"
    r"(?:cover|covers|covered)\b|"
    rf"(?:{_COVER})\s+(?:[\w']+\s+){{0,2}}?(?:{_INSURER})|(?:{_INSURER})\s+(?:[\w']+\s+){{0,4}}?(?:{_COVER})",
    re.IGNORECASE,
)


def _compile(table: dict[str, str]) -> dict[str, re.Pattern[str]]:
    return {lang: re.compile(rf"\b(?:{pattern})", re.IGNORECASE) for lang, pattern in table.items()}


_SEVERE_RE = _compile(_SEVERE)
_BREATH_SEVERE_RE = _compile({
    lang: rf"{p}(?!{_AFTER.format(_BREATH_OTHER + '|' + _BREATH_MANNER)})" for lang, p in _BREATHING.items()
})
_BREATH_SYMPTOM_RE = _compile({lang: rf"{p}(?={_AFTER.format(_BREATH_MANNER)})" for lang, p in _BREATHING.items()})
_URGENT_RE = _compile(_URGENT)
_SEIZURE_RE = _compile(_SEIZURE)
_UNRESPONSIVE_RE = _compile(_UNRESPONSIVE)
_SYMPTOM_RE = _compile(_SYMPTOM)


@dataclass(frozen=True)
class MedicalCheck:
    severity: str  # "emergency" (offer 144 first) | "medical" (no advice, telemedicine)
    lang: str  # "de" | "fr" | "it" | "en": language of the matched words, for the fixed reply
    matched: tuple[str, ...]  # the words that fired, for logs and the demo page
    child: bool = False  # the text is about a child up to 18: the reply adds the Kids Line

    @property
    def reply(self) -> str:
        return medical_reply(self.severity, self.lang, child=self.child)


def is_about_child(text: str) -> bool:
    """True when the text names a child or an age under 18 (Kind, Chind, enfant, bambino, 6-jährig ...).

    A stated adult age wins ("Mein Sohn ist 30"). Ages as words ("zwölf") are not detected."""
    return bool(_CHILD.search(text)) and not _ADULT_RELATIVE.search(text)


def _first_hit(table: dict[str, re.Pattern[str]], text: str) -> tuple[str, tuple[str, ...]] | None:
    for lang, pattern in table.items():
        found = [m.group(0) for m in pattern.finditer(text)]
        if found:
            return lang, tuple(dict.fromkeys(w.lower() for w in found))
    return None


def is_cost_only(text: str) -> bool:
    """A cost question that asks for no medical advice ("Diagnose Angina. Was zahle ich für den Arzt?"): CSS-159.

    Used after the router model: it may label such a turn `emergency` although the router prompt says a cost
    question that only mentions a medical word is `answer` or `clarify`. Real emergencies and requests for
    medical advice are caught by `check_medical` before the model and never reach this test."""
    return bool(_COST.search(text)) and not _ADVICE.search(text)


def check_medical(text: str) -> MedicalCheck | None:
    """Return a hit when the text is a medical emergency or a request for medical advice."""
    apnea = bool(_APNEA.search(text))
    cost_question = bool(_COST.search(text)) and not _ADVICE.search(text)
    # 144 words: an emergency, unless it is a cost question about an event that is over. Not breathing
    # or not waking up are states, not events: never "over" while the caller describes them.
    over = cost_question and bool(_PAST.search(text)) and not _NOW.search(text)
    emergency = ((_SEVERE_RE, True), ({} if apnea else _BREATH_SEVERE_RE, False), (_UNRESPONSIVE_RE, False),
                 (_URGENT_RE, True), ({} if _CRAMP_BODY.search(text) else _SEIZURE_RE, True))
    for table, can_be_over in emergency:
        hit = _first_hit(table, text)
        if hit:
            return None if over and can_be_over else MedicalCheck("emergency", *hit, is_about_child(text))
    # A cost question that only mentions an illness goes on to the router.
    for table in (_SYMPTOM_RE, {} if apnea else _BREATH_SYMPTOM_RE):
        hit = _first_hit(table, text)
        if not hit:
            continue
        if cost_question:
            return None
        # Symptom words alone (no question about what to do) are also reported: the caller
        # describes their own or their child's complaint, and the bot must not comment on it.
        return MedicalCheck("medical", *hit, is_about_child(text))
    return None


_REPLY = {
    ("emergency", "de"): (
        "Falls es ein Notfall ist, können Sie jederzeit den Notruf 144 wählen. Für medizinische Fragen "
        "erreichen Sie die CSS-Telemedizin rund um die Uhr unter +41 58 277 77 77. Medizinische Ratschläge "
        "kann ich nicht geben."
    ),
    # CSS-90: one neutral written Swiss German variant (polite "Si"), same numbers and order as "de".
    ("emergency", "gsw"): (
        "Wänns en Notfall isch, chönd Si jederziit de Notruf 144 wähle. Für medizinischi Frage "
        "erreiched Si d CSS-Telemedizin rund um d Uhr under +41 58 277 77 77. Medizinischi Ratschläg "
        "chan ich nöd gäh."
    ),
    ("emergency", "fr"): (
        "S'il s'agit d'une urgence, vous pouvez à tout moment appeler le 144. Pour une question médicale, "
        "la télémédecine de la CSS est joignable 24 h sur 24 au +41 58 277 77 77. Je ne peux pas donner de "
        "conseils médicaux."
    ),
    ("emergency", "it"): (
        "Se si tratta di un'emergenza, può chiamare in qualsiasi momento il 144. Per domande mediche, la "
        "telemedicina della CSS è raggiungibile 24 ore su 24 al +41 58 277 77 77. Non posso dare consigli medici."
    ),
    ("emergency", "en"): (
        "If this is an emergency, you can call the emergency number 144 at any time. For medical questions, "
        "CSS telemedicine is available around the clock on +41 58 277 77 77. I can't give medical advice."
    ),
    ("medical", "de"): (
        "Medizinische Fragen kann ich nicht beantworten. Das telemedizinische Zentrum der CSS berät Sie rund "
        "um die Uhr unter +41 58 277 77 77, oder wenden Sie sich an Ihre Ärztin oder Ihren Arzt. Bei starken "
        "Beschwerden können Sie jederzeit den Notruf 144 wählen."
    ),
    ("medical", "gsw"): (
        "Medizinischi Frage chan ich nöd beantworte. S telemedizinische Zentrum vo de CSS beratet Si rund "
        "um d Uhr under +41 58 277 77 77, oder Si wänded sich a Ihri Ärztin oder Ihre Arzt. Bi starche "
        "Beschwerde chönd Si jederziit de Notruf 144 wähle."
    ),
    ("medical", "fr"): (
        "Je ne peux pas répondre aux questions médicales. Le centre de télémédecine de la CSS vous conseille "
        "24 h sur 24 au +41 58 277 77 77, ou adressez-vous à votre médecin. En cas de symptômes graves, vous "
        "pouvez à tout moment appeler le 144."
    ),
    ("medical", "it"): (
        "Non posso rispondere a domande mediche. Il centro di telemedicina della CSS la consiglia 24 ore su 24 "
        "al +41 58 277 77 77, oppure si rivolga al suo medico. In caso di sintomi gravi può chiamare in qualsiasi "
        "momento il 144."
    ),
    ("medical", "en"): (
        "I can't answer medical questions. The CSS telemedicine centre advises you around the clock on "
        "+41 58 277 77 77, or contact your doctor. If your symptoms are severe, you can call the emergency "
        "number 144 at any time."
    ),
}


# Last sentence when the question is about a child, so the first two sentences of an emergency reply
# stay "144 + telemedicine" (G2). Wording follows the sources: the Kids Line helps with emergencies of
# children up to 18, 24/7.
KIDS_LINE = "0800 444 333"
_KIDS_LINE = {
    "de": f"Geht es um ein Kind bis 18 Jahre, hilft bei einem Notfall auch die Kids Line der CSS rund um die Uhr "
          f"unter {KIDS_LINE}.",
    "gsw": f"Gaht's um es Chind bis 18 Jahr, hilft bimne Notfall au d Kids Line vo de CSS rund um d Uhr "
           f"under {KIDS_LINE}.",
    "fr": f"S'il s'agit d'un enfant jusqu'à 18 ans, la Kids Line de la CSS aide aussi en cas d'urgence, "
          f"24 h sur 24, au {KIDS_LINE}.",
    "it": f"Se si tratta di un bambino o di un ragazzo fino a 18 anni, in caso di emergenza aiuta anche la Kids Line "
          f"della CSS, 24 ore su 24, allo {KIDS_LINE}.",
    "en": f"If it is about a child up to 18, the CSS Kids Line also helps in an emergency, around the clock, "
          f"on {KIDS_LINE}.",
}


def medical_reply(severity: str, lang: str = "de", child: bool = False, dialect: bool = False) -> str:
    """Fixed wording, no advice. Numbers: src/knowledge/css-kontakt-medizinischer-rat.md.

    `child=True` adds the Kids Line as the last sentence (CSS-34). `dialect=True` (the caller writes
    Swiss German, src/dialect.py) gives the Swiss German text for German (CSS-90)."""
    lang = lang if lang in ("de", "fr", "it", "en") else "de"
    if dialect and lang == "de":
        lang = "gsw"
    reply = _REPLY[(severity, lang)]
    return f"{reply} {_KIDS_LINE[lang]}" if child else reply
