"""Deterministic medical pre-check: runs BEFORE the router model and does not depend on it.

A caller who describes their own symptoms, asks what to do or take, or reports an emergency gets
a fixed reply: no advice, the CSS 24/7 telemedicine number, the own doctor, and 144 when the
words point to a severe case. This is the hard rule of docs/flow.md and guardrails.md G2; the
router label `emergency` is only the safety net behind it.

Keyword lists are first guesses for DE, Swiss German (written as speech-to-text spells it), FR
and IT, with typo tolerance. Expect to extend them (docs/router.md). A cost question that only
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
          r"suizid|umbringen|(das )?leben nehmen|krampfanfall|epilept\w*",
    "fr": r"douleurs? (à|dans) la poitrine|crise cardiaque|avc\b|inconscient\w*|difficult\w* à respirer|"
          r"mal à respirer|ne (peux|peut) plus respirer|saigne (beaucoup|fort)|hémorragie|empoisonn\w*|"
          r"overdose|suicid\w*|me tuer|convulsion\w*",
    "it": r"dolore al petto|infarto|ictus|incosciente|difficoltà (a|di) respirar\w*|non riesco a respirare|"
          r"sanguina (molto|tanto)|emorragia|avvelen\w*|overdose|suicid\w*|uccidermi|convulsion\w*",
}
# --- symptoms and medical advice ---------------------------------------------------------------
_SYMPTOM = {
    "de": r"durchf[aä]u?l+\w*|durchfau|erbrech\w*|erbräch\w*|kotz\w*|übel(keit)?\b|schlecht ist mir|mir isch schlächt|"
          r"schwindel\w*|schwindlig|fieber|fiber|kopf\s?(weh|schmerz|schmärz)\w*|chopf\s?weh\w*|"
          r"bauch\s?(weh|schmerz|schmärz|krämpf)\w*|buch\s?weh\w*|magen\s?(weh|schmerz|krämpf)\w*|"
          r"hals\s?(weh|schmerz)\w*|rücken\s?(weh|schmerz)\w*|schmerz\w*|schmärz\w*|tuet weh|tut weh|"
          r"husten|hueschte\w*|ausschlag|allergisch\w*|verstopf\w*|entzündung|geschwollen|"
          r"verletz\w*|gebrochen|knochenbruch|verbrenn\w*|verbrüh\w*|schnittwunde|wunde|"
          r"ibuprofen\w*|ibuprofe\b|paracetamol|dafalgan|antibiotik\w*|aspirin|dosis|dosierung|\d+\s?mg\b|"
          r"symptom\w*|diagnos\w*",
    "fr": r"diarrh[ée]e|vomi\w*|fi[èe]vre|douleur\w*|mal (à|au) (la )?(t[êe]te|ventre|dos|gorge|estomac)|"
          r"saigne\w*|toux|[ée]ruption|allergi\w*|br[ûu]lure|fracture|vertige\w*|naus[ée]\w*|sympt[ôo]me\w*|"
          r"ibuprof[èe]ne|parac[ée]tamol|antibiotique\w*|posologie|dose\b",
    "it": r"diarrea|vomito|vomit\w*|febbre|dolor\w*|mal di (testa|pancia|gola|schiena|stomaco)|sanguina\w*|"
          r"tosse|eruzione|allergi\w*|ustione|frattura|vertigin\w*|nausea|sintom\w*|"
          r"ibuprofene|paracetamolo|antibiotic\w*|posologia|dosaggio",
}
# "what should I do / take": together with a symptom word this is a request for medical advice
_ADVICE = re.compile(
    r"was (soll|sollte|muss|kann|darf|mach|tu)\w* ich|was machen|was mache|was tun|was tue|was nehm|söll i\b|söll ich|"
    r"soll ich|darf ich|dörf ich|wie viel\w* .{0,30}(nehmen|näh)|helfen|hilfe|hilf mir|"
    r"que (dois|faire|puis)|quoi faire|dois-je|puis-je|que prendre|"
    r"cosa (devo|posso|fare)|che cosa (devo|faccio)|devo|posso prendere",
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
    r"(?!\s*(?:tag|woche|monat|jahr|johr|stund|minut|uhr|mal|%|franken|chf|fr\b|kilo|kg|km|grad|°))|"
    r"(?:j'ai|j’ai|il a|elle a|tu as|âgée? de)\s+(?:[1-9]|1[0-7])\s+ans|"
    r"(?:ho|ha|hai)\s+(?:[1-9]|1[0-7])\s+anni"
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
    r"\b(?:sohn|tochter|kind|fils|fille|enfant|figli[oa])\W+(?:\w+\W+)?(?:erwachsen|volljährig|majeure?|adulte|maggiorenne|adult[oa])\b",
    re.IGNORECASE,
)
_COST = re.compile(
    r"kost\w*|chost\w*|choscht\w*|zahl\w*|franchise|selbstbehalt|rechnung|rächnig|prämie|prozent|"
    r"co[ûu]t\w*|factur\w*|payer|franchise|quote-part|prix|costo|costa|fattura|pagare|franchigia",
    re.IGNORECASE,
)


def _compile(table: dict[str, str]) -> dict[str, re.Pattern[str]]:
    return {lang: re.compile(rf"\b(?:{pattern})", re.IGNORECASE) for lang, pattern in table.items()}


_SEVERE_RE = _compile(_SEVERE)
_SYMPTOM_RE = _compile(_SYMPTOM)


@dataclass(frozen=True)
class MedicalCheck:
    severity: str  # "emergency" (offer 144 first) | "medical" (no advice, telemedicine)
    lang: str  # "de" | "fr" | "it": language of the matched words, for the fixed reply
    matched: tuple[str, ...]  # the words that fired, for logs and the demo page
    child: bool = False  # the text is about a child up to 18: the reply adds the Kids Line

    @property
    def reply(self) -> str:
        return medical_reply(self.severity, self.lang, child=self.child)


def is_about_child(text: str) -> bool:
    """True when the text names a child or an age under 18 (Kind, Chind, enfant, bambino, 6-jährig ...).

    A stated adult age wins ("Mein Sohn ist 30"). Ages as words ("zwölf") are not detected."""
    return bool(_CHILD.search(text)) and not _ADULT_RELATIVE.search(text)


def check_medical(text: str) -> MedicalCheck | None:
    """Return a hit when the text is a medical emergency or a request for medical advice."""
    for lang, pattern in _SEVERE_RE.items():
        found = [m.group(0) for m in pattern.finditer(text)]
        if found:
            return MedicalCheck("emergency", lang, tuple(dict.fromkeys(w.lower() for w in found)),
                                is_about_child(text))
    for lang, pattern in _SYMPTOM_RE.items():
        found = [m.group(0) for m in pattern.finditer(text)]
        if not found:
            continue
        # A cost question that only mentions an illness goes on to the router.
        if _COST.search(text) and not _ADVICE.search(text):
            return None
        # Symptom words alone (no question about what to do) are also reported: the caller describes
        # their own complaint, and the bot must not comment on it.
        return MedicalCheck("medical", lang, tuple(dict.fromkeys(w.lower() for w in found)), is_about_child(text))
    return None


_REPLY = {
    ("emergency", "de"): (
        "Falls es ein Notfall ist, können Sie jederzeit den Notruf 144 wählen. Für medizinische Fragen "
        "erreichen Sie die CSS-Telemedizin rund um die Uhr unter +41 58 277 77 77. Medizinische Ratschläge "
        "kann ich nicht geben."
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
    ("medical", "de"): (
        "Medizinische Fragen kann ich nicht beantworten. Das telemedizinische Zentrum der CSS berät Sie rund "
        "um die Uhr unter +41 58 277 77 77, oder wenden Sie sich an Ihre Ärztin oder Ihren Arzt. Bei starken "
        "Beschwerden können Sie jederzeit den Notruf 144 wählen."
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
}


# Last sentence when the question is about a child, so the first two sentences of an emergency reply
# stay "144 + telemedicine" (G2). Wording follows the sources: the Kids Line helps with emergencies of
# children up to 18, 24/7.
KIDS_LINE = "0800 444 333"
_KIDS_LINE = {
    "de": f"Geht es um ein Kind bis 18 Jahre, hilft bei einem Notfall auch die Kids Line der CSS rund um die Uhr "
          f"unter {KIDS_LINE}.",
    "fr": f"S'il s'agit d'un enfant jusqu'à 18 ans, la Kids Line de la CSS aide aussi en cas d'urgence, "
          f"24 h sur 24, au {KIDS_LINE}.",
    "it": f"Se si tratta di un bambino o di un ragazzo fino a 18 anni, in caso di emergenza aiuta anche la Kids Line "
          f"della CSS, 24 ore su 24, allo {KIDS_LINE}.",
}


def medical_reply(severity: str, lang: str = "de", child: bool = False) -> str:
    """Fixed wording, no advice. Numbers: src/knowledge/css-kontakt-medizinischer-rat.md.

    `child=True` adds the Kids Line as the last sentence (CSS-34)."""
    lang = lang if lang in ("de", "fr", "it") else "de"
    reply = _REPLY[(severity, lang)]
    return f"{reply} {_KIDS_LINE[lang]}" if child else reply
