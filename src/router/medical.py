"""Deterministic medical pre-check: runs BEFORE the router model and does not depend on it.

A caller who describes their own symptoms, asks what to do or take, or reports an emergency gets
a fixed reply: no advice, the CSS 24/7 telemedicine number, the own doctor, and 144 when the
words point to a severe case. This is the hard rule of docs/flow.md and guardrails.md G2; the
router label `emergency` is only the safety net behind it.

Keyword lists are first guesses for DE, Swiss German (written as speech-to-text spells it), FR
and IT, with typo tolerance. Expect to extend them (docs/router.md). A cost question that only
mentions an illness ("Ich bin krank, was kostet der Arzt?", "Medikament, 40 %") must pass through
to the router: symptom words without a "what should I do" phrase and with a cost word do not fire.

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

    @property
    def reply(self) -> str:
        return medical_reply(self.severity, self.lang)


def check_medical(text: str) -> MedicalCheck | None:
    """Return a hit when the text is a medical emergency or a request for medical advice."""
    for lang, pattern in _SEVERE_RE.items():
        found = [m.group(0) for m in pattern.finditer(text)]
        if found:
            return MedicalCheck("emergency", lang, tuple(dict.fromkeys(w.lower() for w in found)))
    for lang, pattern in _SYMPTOM_RE.items():
        found = [m.group(0) for m in pattern.finditer(text)]
        if not found:
            continue
        # A cost question that only mentions an illness goes on to the router.
        if _COST.search(text) and not _ADVICE.search(text):
            return None
        # Symptom words alone (no question about what to do) are also reported: the caller describes
        # their own complaint, and the bot must not comment on it.
        return MedicalCheck("medical", lang, tuple(dict.fromkeys(w.lower() for w in found)))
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


def medical_reply(severity: str, lang: str = "de") -> str:
    """Fixed wording, no advice. Numbers: src/knowledge/css-kontakt-medizinischer-rat.md."""
    return _REPLY[(severity, lang if lang in ("de", "fr", "it") else "de")]
