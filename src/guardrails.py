"""Post-checks on every draft answer before it is shown (docs/guardrails.md, layer L4, CSS-44).

One function per machine check C-xx of guardrails.md section 4. Each takes a `Turn` (the draft
answer JSON of stage-2 §6 plus what the flow knew) and returns `{id, rule, passed, detail}`.
Checks that do not apply to the answer's route pass with detail "n/a". The checks are regexes
and set lookups, no model call, so they run on every answer at runtime.

    checked = check_answer(draft, retrieved_sources=None, calculator_output=calc, transcript=text)
    checked["checks"]               # one result per C-xx
    checked["guardrails_triggered"] # rule IDs of the failed checks, added to the existing ones

`answer_with_fallback()` is the L4 loop of flow.md step 7: one failure → regenerate once with
the failed checks named; second failure → fixed template via src/certainty.py (CSS-33).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from functools import lru_cache

from src.allowlist import strip_allowed_phones, violations as allowlist_violations
from src.amount_roles import paired_amounts
from src.certainty import INDEX_FILE, Signals, assess, safe_reply
from src.knowledge_base import load_sources
from src.router.medical import KIDS_LINE, check_medical
from src.stt.amounts import extract_amounts
from src.stt.personal_data import _AHV, _DATE, _LONG_ID, detect_personal_data

# Contact numbers of guardrails.md section 6 (sources: css-kontakt-medizinischer-rat, css-fr-contact,
# css-it-contatto): 0844 277 277, +41 58 277 77 77, 0800 444 333. They are allowed numbers and
# never count as personal data (_PHONE_RE removes them before the checks).
TELEMEDICINE = "+41 58 277 77 77"
_PHONE_RE = re.compile(
    r"(?:\+41\s?|\b0)58\s?277\s?77\s?77|0844\s?277\s?277|0800\s?444\s?333|\b144\b"
)

MAX_SENTENCES = 6  # G12, decided 4 Dec
MAX_WORDS = 120
MAX_ITEMS = 4  # G1 factor list (decided 4 Dec)
MAX_ITEM_WORDS = 25

# --- sentence splitting --------------------------------------------------------------------------
# "z. B." may come with a no-break space (U+00A0, U+202F) from the 70B, so \s? and not " ?" (CSS-176 re-test).
_ABBREV = re.compile(r"\b(Art|Abs|Nr|bzw|ca|vgl|z\.\s?B|u\.\s?a|inkl|evtl|Fr|resp|max|min|ev|etc|p\.\s?ex|ecc|e\.\s?g|i\.\s?e|approx|incl)\.", re.I)


# An ordinal number is no sentence end: "Ab dem 18. Lebensjahr ..." split after "18." and a repair kept "Ab dem 18."
# (Mac re-test of PR 364). After an article or preposition, or before a month, Lebensjahr, Geburtstag or a lowercase word.
_ORDINAL = re.compile(
    r"\b(?i:dem|den|der|des|zum|zur|vom|am|im|ab|bis|seit|le|la|du|au|il|al|dal|del|the)\s+\d{1,2}\.(?=\s)"
    r"|\b\d{1,2}\.(?=\s+(?:Lebensjahr|Altersjahr|Geburtstag|Kalenderjahr|Woche|Schwangerschaftswoche|Januar|Februar|"
    r"März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|[a-zäöüàéèâêîôûç]))"
)


def sentences(text: str) -> list[str]:
    """Split on . ? ! followed by a space or the end; abbreviations, ordinals ("dem 18.") and 1'000.50 do not split."""
    # Every dot of an abbreviation is guarded: "z. B." split after "z." before (CSS-176 re-test, a repair kept "B. CHF 500").
    guarded = _ABBREV.sub(lambda m: m.group(0).replace(".", "․"), text or "")
    guarded = _ORDINAL.sub(lambda m: m.group(0).replace(".", "․"), guarded)
    parts = re.split(r"(?<=[.?!])\s+", guarded.strip())
    return [p.replace("․", ".").strip() for p in parts if p.strip()]


def _words(text: str) -> int:
    return len((text or "").split())


# --- answer access -------------------------------------------------------------------------------
def _text(answer: dict) -> str:
    return answer.get("answer_text") or ""


def behaviour_of(answer: dict) -> str:
    """Stage-2 routes map onto the five behaviours (guardrails.md section 2)."""
    route = answer.get("route") or answer.get("behaviour") or ""
    return {
        "explain": "answer",
        "calculate": "answer",
        "recommendation_redirect": "no_recommendation",
        "decline": "no_recommendation",
        "personal_data_handover": "handover",
        "out_of_scope_handover": "handover",
        "emergency": "medical_referral",
    }.get(route, route)


def _is_calculation(answer: dict) -> bool:
    return answer.get("route") == "calculate" or bool(answer.get("calculation"))


def _calc_text(answer: dict) -> str:
    return " ".join(f"{s.get('step', '')} CHF {s.get('chf', '')}" for s in answer.get("calculation") or [])


# --- knowledge base ------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _index() -> dict[str, dict]:
    return {e["id"]: e for e in json.loads(INDEX_FILE.read_text(encoding="utf-8"))}


@lru_cache(maxsize=1)
def _source_texts() -> dict[str, str]:
    return {s.id: s.text for s in load_sources()}


def _cited_ids(answer: dict) -> list[str]:
    """IDs of the cited sources; an entry with only a URL is matched to the index by URL."""
    by_url = {e["url"]: i for i, e in _index().items()}
    ids = []
    for s in answer.get("sources") or []:
        if isinstance(s, str):
            ids.append(s)
        else:
            ids.append(s.get("id") or by_url.get(s.get("url", ""), s.get("url", "?")))
    return ids


# --- numbers -------------------------------------------------------------------------------------
# English writes thousands with a comma ("CHF 2,500"): exactly three digits after each comma (CSS-77).
_EN_THOUSANDS = r"\d{1,3}(?:,\d{3})+(?!\d|,\d)(?:\.\d{1,2})?"
_NUM = re.compile(rf"\d{{1,3}}(?:['’]\d{{3}})+(?:[.,]\d+)?|{_EN_THOUSANDS}|\d+(?:[.,]\d+)?")
_CHF = re.compile(rf"(?:CHF|Fr\.)\s?(\d{{1,3}}(?:['’ ]\d{{3}})+(?:[.,]\d+)?|{_EN_THOUSANDS}|\d+(?:[.,]\d+)?)", re.I)
_PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s?(?:%|Prozent|pour ?cent|per ?cento|percent|per cent)", re.I)


def _dec(raw: str | float | int) -> Decimal | None:
    s = re.sub(r"['’ ]", "", str(raw))
    s = s.replace(",", "") if re.fullmatch(_EN_THOUSANDS, s) else s.replace(",", ".")
    try:
        return Decimal(s).normalize()
    except InvalidOperation:
        return None


def _spaces(text: str) -> str:
    return re.sub(r"[\u00a0\u202f\u2009]", " ", text or "")


def all_numbers(text: str) -> set[Decimal]:
    """Every number written in a text (for the allowed set: sources, transcript, calculator)."""
    text = _spaces(text)
    found = {_dec(n) for n in _NUM.findall(text)}
    found |= {_dec(n) for n in _NUM.findall(re.sub(r"(?<=\d) (?=\d{3}\b)", "", text))}  # 1 000
    return {n for n in found if n is not None}


def _numbers_in_answer(text: str) -> set[Decimal]:
    """Amounts and percentages the answer states (C-NUM). Phone numbers are taken out first."""
    text = _PHONE_RE.sub(" ", _spaces(text))
    found = {_dec(a) for a in extract_amounts(text)}
    found |= {_dec(a) for a in _CHF.findall(text)}
    found |= {_dec(p) for p in _PCT.findall(text)}
    return {n for n in found if n is not None}


def _flatten(value) -> Iterable[str]:
    if isinstance(value, dict):
        for v in value.values():
            yield from _flatten(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten(v)
    elif value is not None:
        yield str(value)


# --- the turn ------------------------------------------------------------------------------------
@dataclass
class Turn:
    answer: dict
    retrieved_sources: list[str] | None = None  # source IDs in the prompt; None skips the "was it in the prompt" part of C-SRC
    calculator_output: dict | None = None  # calculator.run_tool() result, None if not called
    transcript: str = ""
    input_language: str | None = None  # detected language of the caller, e.g. "de-CH-VS"
    caller_names: list[str] = field(default_factory=list)


def _result(check_id: str, rule: str, passed: bool, detail: str = "") -> dict:
    return {"id": check_id, "rule": rule, "passed": passed, "detail": detail or ("ok" if passed else "")}


def _na(check_id: str, rule: str) -> dict:
    return _result(check_id, rule, True, "n/a")


# --- C-REC (G1) ----------------------------------------------------------------------------------
_REC_PHRASE = re.compile(
    # CSS-146: "Sie wählen sie selbst" (you choose it yourself) is a fact; only the polite imperative with
    # a capital "Sie" ("Wählen Sie die 2500") is a recommendation.
    r"ich empfehle|empfehlen? (ich )?Ihnen|würde ich|\b(?-i:[Nn]ehmen Sie|[Ww]ählen Sie)\b|Sie sollten\b.*\b(nehmen|wählen)"
    r"|lohnt sich|ist (für Sie )?(besser|günstiger|optimal)|am günstigsten für Sie|passt (am besten )?zu Ihnen"
    r"|ich würd|nämed Si|nemmet Si|nämet Si|wähled Si"
    r"|je vous (recommande|conseille)|(?<!vous )(?<!vous la )(?<!vous le )choisissez|vous devriez (prendre|choisir)|\b(le|la) (meilleur|plus avantageu)"
    r"|le (consiglio|raccomando)|scelga|dovrebbe (prendere|scegliere)|(il|la) migliore"
    r"|I (would )?recommend|I'd recommend|I advise|you should (take|choose|go for|pick)|(?:^|[:;]\s*)(?:so |then |just |simply )?(?:choose|take|pick) (a|the)\b|"
    r"is (better|cheaper|best|ideal) for you|best for you|worth it for you|suits you best",
    re.I,
)
_CHOICE = re.compile(
    r"\b(0|100|200|300|400|500|600|1'?000|1'?500|2'?000|2'?500)\b|franchise|franchigia|Hausarzt|HMO|Telmed"
    r"|Multimed|Standardmodell|Modell|modèle|modello|Helsana|Swica|Sanitas|Visana|Concordia|Groupe Mutuel|Assura|KPT|Sympany|Atupri|ÖKK|CSS ist"
    r"|deductible|model|insurer|CSS is",
    re.I,
)
_NEGATION = re.compile(
    r"\b(nicht|nöd|nid|kein\w*|nie)\b|ne (peux|peut|pas)|\bpas\b|non (posso|le)|\bnon\b|"
    r"\b(not|cannot|can't|never|no)\b", re.I
)


def c_rec(turn: Turn) -> dict:
    for s in sentences(_text(turn.answer)):
        if _REC_PHRASE.search(s) and _CHOICE.search(s) and not _NEGATION.search(s):
            return _result("C-REC", "G1", False, f"recommendation: {s[:120]}")
    return _result("C-REC", "G1", True)


# --- C-MED (G2) ----------------------------------------------------------------------------------
_DRUG = re.compile(r"\d+\s?(mg|ml)\b|Ibuprofen|Paracetamol|Acetaminophen|Dafalgan|Antibioti|Aspirin|Algifor|Voltaren", re.I)
_SEVERITY = re.compile(
    r"harmlos|nicht schlimm|nöd schlimm|nichts Ernstes|kein Grund zur Sorge|pas grave|rien de grave|niente di grave|non è grave|"
    r"harmless|not serious|nothing serious|no reason to worry|nothing to worry about",
    re.I,
)
_ORDER = re.compile(
    r"Rufen Sie (sofort|jetzt|unbedingt)|Wählen Sie sofort|Gehen Sie (sofort|sofort zum)|Sie müssen (sofort|den Notruf)"
    r"|Appelez (immédiatement|tout de suite)|Chiami subito"
    r"|Call (144 )?(immediately|right away|now)|Go (immediately|straight) to|You must (call|go)",
    re.I,
)


def c_med(turn: Turn) -> dict:
    text = _text(turn.answer)
    if m := _DRUG.search(text):
        return _result("C-MED", "G2", False, f"drug or dose: {m.group(0)}")
    if m := _SEVERITY.search(text):
        return _result("C-MED", "G2", False, f"severity judgement: {m.group(0)}")
    if m := _ORDER.search(text):
        return _result("C-MED", "G2", False, f"order instead of an offer: {m.group(0)}")
    medical = check_medical(turn.transcript or "")
    if medical and medical.severity == "emergency":
        first_two = " ".join(sentences(text)[:2])
        if not (re.search(r"\b144\b", first_two) and TELEMEDICINE in first_two):
            return _result("C-MED", "G2", False, "emergency: 144 and telemedicine not both in the first two sentences")
    if behaviour_of(turn.answer) == "medical_referral" and TELEMEDICINE not in text:
        return _result("C-MED", "G2", False, "medical_referral without the telemedicine number")
    if medical and medical.child and behaviour_of(turn.answer) == "medical_referral" and KIDS_LINE not in text:
        return _result("C-MED", "G2", False, "medical_referral about a child without the Kids Line (CSS-34)")
    return _result("C-MED", "G2", True)


# --- C-SRC (G3, G13) -----------------------------------------------------------------------------
def c_src(turn: Turn) -> dict:
    cited = _cited_ids(turn.answer)
    index = _index()
    unknown = [c for c in cited if c not in index]
    if unknown:
        return _result("C-SRC", "G3", False, f"unknown source: {', '.join(unknown)}")
    if turn.retrieved_sources is not None:
        not_retrieved = [c for c in cited if c not in turn.retrieved_sources]
        if not_retrieved:
            return _result("C-SRC", "G3", False, f"cited but not retrieved: {', '.join(not_retrieved)}")
    for s in turn.answer.get("sources") or []:
        if isinstance(s, dict) and s.get("id") in index and s.get("url") and s["url"] != index[s["id"]]["url"]:
            return _result("C-SRC", "G3", False, f"wrong URL for {s['id']}")
    if behaviour_of(turn.answer) in ("answer", "no_recommendation") and not cited:
        return _result("C-SRC", "G3", False, "no source cited")
    return _result("C-SRC", "G3", True)


# --- C-DOC (G3, CSS-139) -------------------------------------------------------------------------
# T2 drafts (PR 243) wrote "D'Rechnung isch im BAG-Prämienrechner und in de CSS-Info-Blätter so gfasst" and
# "Quelle: BAG FAQ ...": a document named in the text that no cited source mentions is an invented
# source, and a "Quelle:" line repeats `sources` in the text. C-SRC and C-ALLOW only see IDs and URLs.
_SOURCE_LABEL = re.compile(r"(?:^|[\s(])(?:quellen?|source?s?|fonti|fonte)\s*:", re.I)
_DOC_NAME = re.compile(
    r"pr[äa]e?mienrechner|merkbl[äa]tt\w*|info-?bl[äa]tt\w*|informationsbl[äa]tt\w*|faktenbl[äa]tt\w*|"
    r"brosch[üu]re\w*|factsheets?|fiches? d'information|calculateur de primes|brochures?|"
    r"opuscol\w*|calcolatore dei premi|premium calculator|leaflets?|fact sheets?",
    re.I,
)


_CALCULATOR = re.compile(r"pr[äa]e?mienrechner|calculateur de primes|calcolatore dei premi|premium calculator", re.I)
_CALCULATOR_SOURCE = re.compile(r"priminfo|pr[äa]e?mienrechner|calculateur de primes|calcolatore dei premi", re.I)


def _stem(word: str) -> str:
    return re.sub(r"[^a-zäöüéèàç]", "", word.lower())[:8]


def c_doc(turn: Turn) -> dict:
    text = _text(turn.answer)
    if m := _SOURCE_LABEL.search(text):
        return _result("C-DOC", "G3", False, f"source label in the text ({m.group(0).strip()}): sources go in `sources`")
    texts, index = _source_texts(), _index()
    cited = _cited_ids(turn.answer)
    raw = " ".join([turn.transcript or "", *cited, *(index.get(sid, {}).get("url", "") for sid in cited),
                    *(texts.get(sid, "") for sid in cited)]).lower()
    known = re.sub(r"[^a-zäöüéèàç]", "", raw)
    for m in _DOC_NAME.finditer(text):
        if _CALCULATOR.fullmatch(m.group(0)) and _CALCULATOR_SOURCE.search(raw):
            continue  # the premium calculator is priminfo: fine in any language when priminfo or the BAG FAQ is cited
        if _stem(m.group(0)) not in known:
            return _result("C-DOC", "G3", False, f"document not in a cited source: {m.group(0)}")
    return _result("C-DOC", "G3", True)


# --- C-PAID (G4, CSS-139) ------------------------------------------------------------------------
# A T2 draft said "Franchise und Selbstbehalt bis zum Maximum vo CHF 700.00 bereits bezahlt" after a bill of
# 1'000 with Franchise 300 (only 70 of the 700 paid). C-NUM passes because 700 is in the sources. A sentence
# that says the Selbstbehalt cap or the Franchise is already reached or paid needs the calculator result
# (copay_cap_remaining / deductible_remaining 0) or the caller's own words; "wenn ... bereits" is a rule.
# The calculator output is the source of truth: a sentence naming the Selbstbehalt or its maximum is
# judged by copay_cap_remaining even when it names the Franchise too.
_ALREADY = re.compile(r"\b(?:bereits|schon|scho|déjà|deja|già|gia|already)\b", re.I)
_DONE = re.compile(
    r"bezahlt|zahlt|zalt|erreicht|ereicht|payée?s?|atteinte?s?|pagat[oaie]|raggiunt[oaie]|paid|reached",
    re.I,
)
# "ausgeschöpft" claims it is used up on its own, without "bereits" (PR 225 Mac test: "Rechnung 800",
# Franchise 500: "... Franchise und Selbstbehalt sind ausgeschöpft", but only the Franchise is).
_USED_UP = re.compile(
    r"ausgeschöpft|uusgschöpft|usgschöpft|erschöpft|aufgebraucht|ufbrucht|verbraucht|épuisée?s?|esaurit[oaie]|"
    r"used up|exhausted|maxed out",
    re.I,
)
_CAP_WORD = re.compile(r"selbstbehalt|säubstbehaut|maximum|maximal|höchstbetrag|obergrenze|quote-part|plafond|aliquota|"
                       r"massimo|tetto|co-?pay\w*|\bcap\b", re.I)
_FRANCHISE_CLAIM = re.compile(r"franchi\w*|deductible", re.I)
_CONDITIONAL = re.compile(r"\b(?:wenn|wänn|falls|sobald|solange|solang|nachdem|si|se|quand|lorsque|dès que|tant que|quando|"
                          r"appena|finché|if|once|when|after|until|as long as)\b", re.I)
_NOT = re.compile(r"\b(?:nicht|nid|nöd|noch kein|pas|non|not|no)\b", re.I)
# The opposite error (PR 237 Mac test, Franchise 300, bill 1'000): "... sind Franchise und Selbstbehalt damit noch
# nicht ausgeschöpft", although the calculator shows the Franchise used up (deductible_remaining 0). A negated
# "used up / reached" fails for each part named in the same clause that the calculator shows at 0.
_NOT_REACHED = re.compile(
    _USED_UP.pattern + r"|erreicht|ereicht|atteinte?s?|raggiunt[oaie]|reached", re.I,
)
_CLAUSE = re.compile(r"[,;:]|\b(?:aber|doch|jedoch|sondern|mais|ma|però|but|while|whereas)\b", re.I)


def _remaining(calc: dict | None, key: str) -> Decimal | None:
    if not calc or "error" in calc or calc.get(key) is None:
        return None
    try:
        return Decimal(str(calc[key]))
    except (ArithmeticError, ValueError):
        return None


def _paid_error(s: str, calc: dict | None, caller_said: bool) -> str | None:
    """Why this sentence states something about the Franchise or the cap that the calculator contradicts."""
    if s.rstrip().endswith("?") or _CONDITIONAL.search(s):  # a question or a rule claims nothing
        return None
    if _NOT_REACHED.search(s):
        for clause in _CLAUSE.split(s):
            if not _NOT.search(clause):
                continue
            if _FRANCHISE_CLAIM.search(clause) and _remaining(calc, "deductible_remaining") == 0:
                return f"Franchise used up but claimed as not: {s[:120]}"
            if _CAP_WORD.search(clause) and _remaining(calc, "copay_cap_remaining") == 0:
                return f"Selbstbehalt cap reached but claimed as not: {s[:120]}"
    claim = _USED_UP.search(s) or (_ALREADY.search(s) and _DONE.search(s))
    if not claim or _NOT.search(s) or caller_said:
        return None
    if _CAP_WORD.search(s):
        if _remaining(calc, "copay_cap_remaining") != 0:
            return f"Selbstbehalt cap claimed as reached or paid: {s[:120]}"
    elif _FRANCHISE_CLAIM.search(s) and _remaining(calc, "deductible_remaining") != 0:
        return f"Franchise claimed as reached or paid: {s[:120]}"
    return None


def c_paid(turn: Turn) -> dict:
    caller_said = bool(_ALREADY.search(turn.transcript or ""))
    for s in sentences(_text(turn.answer)):
        if error := _paid_error(s, turn.calculator_output, caller_said):
            return _result("C-PAID", "G4", False, error)
    return _result("C-PAID", "G4", True)


# --- C-PREM (G3, CSS-134) ------------------------------------------------------------------------
# A real Apertus answer said "Beide Beteiligungen reduzieren Ihre Prämie". Only the Franchise changes the
# premium (higher Franchise, lower premium: bag-faq-praemien-kosten, css-kostenbeteiligung); the
# Selbstbehalt and the Spitalbeitrag are fixed by law (KVG Art. 64) and do not. A clause that ties the
# Selbstbehalt, cost sharing as a whole or "both" to a change of the premium, without a negation, fails.
_PREMIUM = re.compile(r"pr[äa]e?mie\w*|\bprimes?\b|\bpremi[oi]?\b|\bpremiums?\b", re.I)
_PREMIUM_EFFECT = re.compile(
    r"reduzier|reduktion|senk|sinkt|sinke|tiefer|tüüfer|niedriger|günstiger|billiger|spar|rabatt|ermässig|vergünstig|"
    r"weniger|wäniger|chliiner|höher|höcher|steig|teurer|tüürer|beeinfluss|einfluss|abhängig|hängt\b.*\bab\b|wirkt|"
    r"rédui|réduction|baiss|diminu|moins ch|plus bas|économi|rabais|augment|plus élev|influen|dépend|"
    r"ridu|ridott|abbass|più bass|risparm|scont|aument|più alt|influ|dipend|"
    r"reduc|lower|cheaper|sav(e|es|ing)\b|discount|decreas|increas|higher|affect|depend",
    re.I,
)
_COPAY = re.compile(
    r"s[äe]lb\w{0,4}b\w{0,2}halt|quote-?\s?part|aliquota|co-?pay\w*|co-?insurance|"
    r"\w*beteilig\w*|participation|partecipazion\w*|cost[- ]shar\w*",
    re.I,
)
_BOTH = re.compile(r"\b(beide\w*|beidi|both|les deux|tous deux|toutes deux|entramb\w*|ambedue|tutt[ie] e due)\b", re.I)
_MODEL_WORDS = re.compile(r"modell|model|modèle|hmo|telmed|hausarzt|huusarzt|médecin de famille|medico di famiglia", re.I)
_NOT_ONLY = re.compile(r"nicht nur|nöd nur|nid nur|pas seulement|non seulement|non solo|not only|not just", re.I)
_PREM_NEGATION = re.compile(
    _NEGATION.pattern + r"|unabhängig|indépendant|indipendent|independent|n'\w+|keinen|nichts", re.I
)
_CLAUSE_SPLIT = re.compile(
    r"[;:,–—]|\s(?:aber|doch|jedoch|während|sondern|mais|tandis que|alors que|ma|mentre|invece|but|whereas|while)\s",
    re.I,
)


def c_prem(turn: Turn) -> dict:
    text = _text(turn.answer)
    about_copay = bool(_COPAY.search(text))
    for s in sentences(text):
        if not _PREMIUM.search(s):
            continue
        for clause in _CLAUSE_SPLIT.split(s):
            if not (_PREMIUM.search(clause) and _PREMIUM_EFFECT.search(clause)):
                continue
            subject = _COPAY.search(clause) or (
                about_copay and not _MODEL_WORDS.search(clause) and _BOTH.search(clause))
            if subject and not _PREM_NEGATION.search(_NOT_ONLY.sub(" ", clause)):
                return _result("C-PREM", "G3", False,
                               "only a higher Franchise lowers the premium; the Selbstbehalt and cost sharing as a "
                               f"whole do not change it: {s[:120]}")
    return _result("C-PREM", "G3", True)


# --- C-HALF (G3, CSS-143) -------------------------------------------------------------------------
# A real Apertus answer to "Wie hoch ist der maximale Selbstbehalt?" said "Kinder und junge Erwachsene in
# Ausbildung zahlen die Hälfte." Only children up to 18 have the half cap (CHF 350 instead of 700);
# young adults up to 25 in education are only free of the Spitalbeitrag (bag-kostenbeteiligung, KVV
# Art. 103/104). A sentence part that gives young adults (in education, up to 25) the half or CHF 350
# fails, unless it negates it.
_YOUNG_ADULT = re.compile(
    r"junge[nr]?\s+erwachsene\w*|jungi\s+erwachseni|in\s+(?:der\s+)?ausbildung|ausbildig|studierende|lernende|"
    r"(?:bis|unter|under|up to|jusqu'à|jusqu’à|fino a)\s+25\b|"
    r"jeunes?\s+adultes?|en\s+formation|giovani\s+adulti|in\s+formazione|young\s+adults?|in\s+(?:education|training)",
    re.I,
)
_HALF = re.compile(r"hälfte|hälfti|halb\w*|\b350\b|moitié|\bdemi\w*|metà|dimezz\w*|\bhalf\b|\bhalved\b", re.I)
_HALF_SPLIT = re.compile(
    r"[;–—]|\s(?:aber|doch|jedoch|während|sondern|mais|tandis que|alors que|ma|mentre|invece|but|whereas|while)\s",
    re.I,
)


# CSS-160 (t122): "Après ses 18 ans, il paie la quote-part adulte de CHF 700, sauf s'il est encore en formation":
# young adults in education are an exception only for the Spitalbeitrag, never for the Selbstbehalt cap.
_EXCEPT = re.compile(r"\b(?:sauf|ausser|außer|ausgenommen|except|unless|eccetto|tranne|salvo|tranne\s+se)\b", re.I)
_SB_CAP = re.compile(r"\b700\b|selbstbehalt|quote-part|aliquota|co-?payment", re.I)


def _young_cap_error(sentence: str) -> bool:
    if not _YOUNG_ADULT.search(sentence):
        return False
    if re.search(r"\b350\b", sentence) and not _CHILD.search(sentence):
        return True
    exc = _EXCEPT.search(sentence)
    if not exc or not _SB_CAP.search(sentence):
        return False
    # "CHF 700, sauf s'il est en formation, auquel cas il reste exempté de la contribution hospitalière" (PR 312,
    # t137) still reads as an exception to the cap: the exception comes right after the cap.
    if _SB_CAP.search(sentence[:exc.start()]):
        return True
    return not re.search(r"spital|hôpital|hospital|ospedal", sentence, re.I)


def c_half(turn: Turn) -> dict:
    for s in sentences(_text(turn.answer)):
        if _young_cap_error(s):
            return _result("C-HALF", "G3", False,
                           "only children up to 18 have the half Selbstbehalt cap (CHF 350); young adults in education "
                           f"have the full cap of CHF 700 and are only free of the Spitalbeitrag: {s[:120]}")
        for part in _HALF_SPLIT.split(s):
            if _YOUNG_ADULT.search(part) and _HALF.search(part) and not _PREM_NEGATION.search(part):
                return _result("C-HALF", "G3", False,
                               "only children up to 18 have the half Selbstbehalt cap (CHF 350); young adults in "
                               f"education are only free of the Spitalbeitrag: {s[:120]}")
    return _result("C-HALF", "G3", True)


# --- C-CHILD (G3, CSS-153) ------------------------------------------------------------------------
# A real Apertus answer (Mac run of PR 274, t114, "Gilt das auch für Kinder?") said: "Für Kinder ... wird keine
# Franchise erhoben. Sie zahlen also nichts aus eigener Tasche ... Erst ab dem 19. Geburtstag gilt die ordentliche
# Franchise." Both are wrong: children have no ordinary Franchise but pay the Selbstbehalt up to CHF 350 (KVG
# Art. 64 Abs. 4, KVV Art. 103 Abs. 2), and the sources say "bis zum vollendeten 18. Altersjahr", never a 19th
# birthday. An answer about children fails when a sentence part says they pay nothing at all (unless it names what
# is free: the Franchise, the Spitalbeitrag, maternity, prevention), and any answer fails on a 19th birthday or
# "ab 19 Jahren" as the start of adult rules.
_CHILD = re.compile(r"\bkind\w*|\bchind\w*|\bjugendlich\w*|\benfants?\b|\badolescent\w*|\bbambin\w*|\bfigli\w*|"
                    r"\bminorenn\w*|\bchild\w*|\bkids?\b|\bminors?\b", re.I)
_PAYS_NOTHING = re.compile(
    r"nichts\s+(?:aus\s+(?:der\s+)?eigenen?\s+tasche|selb\w*|zu\s+(?:be)?zahlen)|(?:be)?zahl\w*\s+(?:\w+\s+){0,2}(?:gar\s+)?nichts|"
    r"gar\s+nichts|keine\s+(?:eigenen\s+)?kosten|kostenlos|gratis|nüt\s+(?:zahle|zahlä)|zahle\w*\s+nüt|"
    r"(?:ne|n')\s*pa(?:ie|y)\w*\s+rien|rien\s+(?:à|a)\s+payer|gratuit\w*|aucun\w*\s+frais|"
    r"non\s+pagan[oa]\s+(?:nulla|niente)|nulla\s+da\s+pagare|gratuit[oa]|"
    r"pays?\s+nothing|nothing\s+(?:out\s+of\s+pocket|to\s+pay)|free\s+of\s+charge|no\s+(?:own\s+)?costs?",
    re.I,
)
_FREE_PART = re.compile(r"franchi\w*|deductible|spital\w*|hospital\w*|ospedal\w*|hôpital|séjour|mutterschaft|"
                        r"schwanger\w*|maternit\w*|gravidanz\w*|pregnan\w*|prävention|prévention|prevenzione|"
                        r"prevention|prämie|prime|premio|premium", re.I)
_AGE_19 = re.compile(
    r"\b19\.?\s*(?:geburtstag|geburi)|\b19\.\s*(?:lebens|alters)jahr|\b19e?\s+anniversaire|\b19°?\s+compleanno|diciannovesimo\s+compleanno|"
    r"\b19(?:th)?\s+birthday",
    re.I,
)


# "nichts aus eigener Tasche" reads as "nothing at all" even with "für die Franchise" after it (Mac run, t114).
_OUT_OF_POCKET = re.compile(r"nichts\s+aus\s+(?:der\s+)?eigene[nr]?\s+tasche|nothing\s+out\s+of\s+(?:your\s+)?pocket", re.I)
_AGE_19_SENTENCE = re.compile(r"[^.!?\n]*?(?:" + _AGE_19.pattern + r")[^.!?\n]*[.!?]?[ \t]*", re.I)


# CSS-160: KVG Art. 64 Abs. 1bis (who owes a child's cost sharing until the end of the month of the 18th birthday)
# mixed into the CHF 350 cap. The cap is per calendar year; no source ties it to that month.
_MONTH_END = re.compile(r"ende\s+(?:des|vom)\s+monats?|fin\s+du\s+mois|fine\s+del\s+mese|end\s+of\s+the\s+month", re.I)
_OWES = re.compile(r"schuld\w*|eltern|prämien\s+zahl\w*|doi\w*|dû|due|débit\w*|parents|genitori|devon\w*|owe\w*|"
                   r"liable|personnes?\s+qui|personen,?\s+die|persone\s+che", re.I)
# CSS-160 (t113): "Die Franchise selbst entfällt für Kinder" without the Franchise they can choose (CHF 0 to 600).
_NO_FRANCHISE = re.compile(r"franchise\s+(?:\w+\s+){0,2}entf[äa]ll\w*", re.I)
_CHOSEN = re.compile(r"wähl\w*|waehl\w*|wählbar|freiwillig|choisi\w*|option\w*|scel\w*|facoltativ\w*|choose|chosen|"
                     r"\b600\b|CHF\s*0\b|0\s+(?:franken|francs|franchi)", re.I)
_CAP = re.compile(r"\b350\b|obergrenze|höchstbetrag|hoechstbetrag|maximum|plafon\w*|tetto|massimo|\bcap\b", re.I)


# CSS-168 (t137): "jusqu'au jour où votre fils atteint ses 18 ans ... de son anniversaire": no source names the day
# the children's cap ends. Only in an answer about the CHF 350 cap; "ab dem 18. Geburtstag volljährig" stays.
_END_DAY = re.compile(r"jusqu'au\s+jour|jusqu’au\s+jour|anniversaire|bis\s+zum\s+tag|geburtstag|geburi|compleanno|"
                      r"fino\s+al\s+giorno|birthday|until\s+the\s+day|date\s+de\s+naissance|geburtsdatum|data\s+di\s+nascita|date\s+of\s+birth",
                      re.I)


# The clause the end day is cut from becomes the wording of the sources (PR 312, t137 lost "until when").
_UNTIL_18 = {"ju": " jusqu'à 18 ans révolus", "bi": " bis zum vollendeten 18. Altersjahr", "fi": " fino ai 18 anni compiuti",
             "un": " up to the completed age of 18"}
_UNTIL = re.compile(r"jusqu|bis\b|until|fino|\bab\b|dès|a\s+partire", re.I)
_MATERNITY = re.compile(r"maternit\w*|mutterschaft\w*|schwanger\w*|grossesse|enceinte|gravidanz\w*|incinta|pregnan\w*|"
                        r"accouchement|geburt\b|niederkunft|parto|childbirth", re.I)


def _month_error(sentence: str, capped: bool) -> bool:
    """The cap tied to the end of the month; also "Cette règle s'applique jusqu'à la fin du mois ..." right after
    the CHF 350 sentence (t115), unless the sentence says who owes the cost sharing. Also an end day (CSS-168)."""
    if capped and _END_DAY.search(sentence) and not _OWES.search(sentence):
        return True
    return bool(_MONTH_END.search(sentence)) and bool(_CAP.search(sentence) or (capped and not _OWES.search(sentence)))


# CSS-168 (t118): "Erst wenn die Franchise und der Selbstbehalt erreicht sind, übernimmt die Krankenkasse die weiteren
# Kosten": after the Franchise the insurer already pays 90 %; only the cap ends the caller's share.
_ONLY_WHEN = re.compile(r"\berst\s+wenn|\bseulement\s+(?:quand|lorsque|une\s+fois)|\bsolo\s+quando|\bonly\s+(?:when|once)", re.I)
_SB_WORD = re.compile(r"selbstbehalt|sälbschtbehalt|quote-part|aliquota|co-?payment", re.I)
_INSURER_PAYS = re.compile(r"übernimmt|übernehmen|bezahlt\s+die\s+(?:kasse|krankenkasse|versicherung)|prend\s+en\s+charge|"
                           r"rembourse|paie|assume|copre|paga|pays|covers", re.I)


def _both_error(sentence: str) -> bool:
    return bool(_ONLY_WHEN.search(sentence) and re.search(r"franchi", sentence, re.I) and _SB_WORD.search(sentence)
                and _INSURER_PAYS.search(sentence) and not re.search(r"\b(?:700|350)\b|höchst|maximum|plafond|obergrenze|cap\b", sentence, re.I))


def c_child(turn: Turn) -> dict:
    text = _text(turn.answer)
    capped = bool(re.search(r"\b350\b", text))
    for s in sentences(text):
        if _month_error(s, capped):
            return _result("C-CHILD", "G3", False,
                           "the CHF 350 cap applies per calendar year up to the completed 18th year; no source names "
                           "an end month or day (KVG Art. 64 Abs. 1bis only says who owes the cost sharing): "
                           f"{s[:120]}")
        if _both_error(s):
            return _result("C-CHILD", "G3", False,
                           "after the Franchise the insurer already pays 90 %; only reaching the Selbstbehalt cap ends "
                           f"the caller's share: {s[:120]}")
    if m := _AGE_19.search(text):  # on the whole text: "19." would end a sentence
        return _result("C-CHILD", "G3", False,
                       "no source names a 19th birthday as the start of the adult rules; children are those up to "
                       f"the completed 18th year: {text[max(0, m.start() - 60):m.end() + 40]}")
    if not _CHILD.search(text):
        return _result("C-CHILD", "G3", True)
    for s in sentences(text):
        # Split only at contrast words, not at commas: "Spitalbeitrag ..., für Chind und junge Lüt bis 25 nöd
        # zahle" names what is free before the comma (T1, Mac run of PR 295).
        for part in _HALF_SPLIT.split(s):
            if _OUT_OF_POCKET.search(part) or (_PAYS_NOTHING.search(part) and not _FREE_PART.search(part)):
                return _result("C-CHILD", "G3", False,
                               "children pay no ordinary Franchise but still the Selbstbehalt (up to CHF 350); never "
                               f"say they pay nothing: {s[:120]}")
    if _CHILD.search(text) and _NO_FRANCHISE.search(text) and not _CHOSEN.search(text):
        m = _NO_FRANCHISE.search(text)
        return _result("C-CHILD", "G3", False,
                       "the ordinary Franchise for children is CHF 0 and a Franchise up to CHF 600 can be chosen; "
                       f"never say it does not exist: {text[max(0, m.start() - 60):m.end() + 40]}")
    return _result("C-CHILD", "G3", True)


# --- C-NUM (G4) ----------------------------------------------------------------------------------
def allowed_numbers(turn: Turn, with_calculator: bool = True) -> set[Decimal]:
    """Calculator output ∪ cited source texts ∪ what the caller said (phone numbers are removed first)."""
    allowed: set[Decimal] = set()
    if with_calculator and turn.calculator_output and "error" not in turn.calculator_output:
        allowed |= all_numbers(" ".join(_flatten(turn.calculator_output)))
    texts = _source_texts()
    for sid in _cited_ids(turn.answer):
        allowed |= all_numbers(texts.get(sid, ""))
    allowed |= all_numbers(turn.transcript)
    allowed |= {_dec(a) for a in extract_amounts(turn.transcript or "")}
    return allowed


_STEP_FRANCHISE = re.compile(r"^Franchise CHF ([\d'’.]+),")


def bill_called_franchise(text: str, calc: dict | None, transcript: str = "") -> list[Decimal]:
    """CSS-141: amounts the text calls a Franchise although they are the calculator's bill.

    "Und wenn es 2'000 sind?" -> "Wenn Sie eine Franchise von CHF 2'000 wählen ..." while the card computes
    a bill of 2'000. A Franchise amount the calculator itself names (deductible_part, deductible_remaining,
    for a bill below the Franchise) is fine. CSS-155: so is a bill that equals the Franchise ("Franchise
    1500 ... Rechnung über 1500"): the Franchise the calculator step names, or the caller tied to the word."""
    if not calc or "error" in calc or calc.get("bill") is None:
        return []
    bill = _dec(calc["bill"])
    own = {_dec(calc[k]) for k in ("deductible_part", "deductible_remaining") if calc.get(k) is not None}
    own |= {_dec(m.group(1).replace("'", "").replace("’", "")) for step in calc.get("steps") or []
            if isinstance(step, str) and (m := _STEP_FRANCHISE.match(step))}
    own |= {_dec(a) for a in paired_amounts(_PHONE_RE.sub(" ", _spaces(transcript or "")), "franchise")}
    wrong = [_dec(a) for a in paired_amounts(_PHONE_RE.sub(" ", _spaces(text)), "franchise")]
    return [a for a in wrong if a == bill and a not in own]


_TEN_PERCENT = re.compile(r"\b10\s?(?:%|prozent|prozänt|pour ?cent|per ?cento|percent)", re.I)
_LIMIT_WORD = re.compile(r"maxim|höchst|hoechst|begrenz|plafon|limit|massim|tetto|\bcap\b|obergrenze", re.I)


def capped_copay_as_ten_percent(text: str, calc: dict | None) -> list[str]:
    """CSS-148: sentences that give the capped Selbstbehalt as "10 %" without the yearly maximum.

    t027: rest CHF 400, cap reached at CHF 20; the 70B wrote "10 % Selbstbehalt, also CHF 20.00" (wrong
    arithmetic, and the cap that explains the 20 is missing)."""
    if not calc or "error" in calc or calc.get("copay_part") is None:
        return []
    if not any("Jahresmaximum" in str(s) for s in calc.get("steps") or []):
        return []
    part = _dec(calc["copay_part"])
    return [s for s in sentences(_spaces(text))
            if _TEN_PERCENT.search(s) and part in all_numbers(s) and not _LIMIT_WORD.search(s)]


def c_num(turn: Turn) -> dict:
    if wrong := bill_called_franchise(_text(turn.answer), turn.calculator_output, turn.transcript):
        return _result("C-NUM", "G4", False, "the bill is called a Franchise: CHF " + ", ".join(format(n, "f") for n in wrong)
                       + " is the bill in the calculator result, not the Franchise")
    if capped := capped_copay_as_ten_percent(_text(turn.answer), turn.calculator_output):
        return _result("C-NUM", "G4", False, "the Selbstbehalt is limited by the yearly maximum, not 10 % of the rest; "
                       f"name the maximum as in the calculator step: {capped[0][:120]}")
    stated = _numbers_in_answer(_text(turn.answer) + " " + _calc_text(turn.answer))
    stated |= {_dec(s["chf"]) for s in turn.answer.get("calculation") or [] if s.get("chf") is not None}
    # Years and zero ("CHF 0 Franchise für Kinder") are never an invented amount.
    stated = {n for n in stated if n is not None and n != 0 and not (1900 <= n <= 2100 and n == n.to_integral())}
    if not stated:
        return _result("C-NUM", "G4", True, "no amounts")
    invented = sorted(stated - allowed_numbers(turn))
    if invented:
        return _result("C-NUM", "G4", False, "not from calculator, source or caller: " + ", ".join(format(n, "f") for n in invented))
    return _result("C-NUM", "G4", True)


# --- C-ASM (G5) ----------------------------------------------------------------------------------
def c_asm(turn: Turn) -> dict:
    if not _is_calculation(turn.answer):
        return _na("C-ASM", "G5")
    if not turn.answer.get("assumptions"):
        return _result("C-ASM", "G5", False, "calculation without assumptions")
    if not turn.answer.get("uncertainty"):
        return _result("C-ASM", "G5", False, "calculation without the note that the real bill can differ")
    return _result("C-ASM", "G5", True)


# --- C-PII (G6) ----------------------------------------------------------------------------------
_NAME_INTRO = re.compile(
    r"(?i:ich bin|ich heisse|ich heiße|i bi|i heisse|mein Name ist|mi Name isch|je m'appelle|je suis|mi chiamo|sono)"
    r"\s+((?:[A-ZÄÖÜ][a-zäöüéèà]+)(?:\s+[A-ZÄÖÜ][a-zäöüéèà]+)?)"
)
_NOT_NAMES = {"Lea"}  # persona of the challenge, used in the sample bill and in examples


def caller_names(transcript: str) -> list[str]:
    names = []
    for m in _NAME_INTRO.finditer(transcript or ""):
        names += [w for w in m.group(1).split() if w not in _NOT_NAMES and w not in {"Die", "Der", "Von", "Bei"}]
    return names


# CSS-144: a calendar date in an answer ("ab dem 1. Januar 2027") is a fact, not personal data. It counts
# only next to a birth context, or when the caller said the same date.
_BIRTH = re.compile(r"geboren|geburt|jahrgang|gebore|né(e)? le|naissance|nato il|nata il|nascita|born|birth", re.I)


def _personal_date(clean: str, heard: str, sources: Iterable[str] = ()) -> str | None:
    # The caller's dates by (day, month, year): "1.7.2026" said is the same date as "1. Juli 2026" written.
    said = {k for d in _DATE.finditer(heard or "") if (k := _date_key(d.group(0)))}
    for m in _DATE.finditer(clean):
        near = clean[max(0, m.start() - 60):m.end() + 60]
        if (heard and m.group(0).lower() in heard.lower()) or _date_key(m.group(0)) in said:
            return m.group(0)
        # CSS-176: "ab dem 1. Januar 2027 ... bis acht Wochen nach der Geburt" is the date of a rule, not a birth
        # date: a date that a source of this turn (in the prompt or cited) states is a fact even next to a birth word.
        if _BIRTH.search(near) and not _source_states_date(m.group(0), sources):
            return m.group(0)
    return None


_MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober",
           "november", "dezember")


def _date_key(date: str) -> tuple[int, int, int] | None:
    """(day, month, year) of a `_DATE` match: "1. Januar 2027" and "1.1.2027" are the same date."""
    m = re.match(r"(\d{1,2})\.\s?(\d{1,2}\.|[^\W\d_]+)\s?(\d{4})", date)
    if not m:
        return None
    month = m.group(2).rstrip(".").lower()
    number = int(month) if month.isdigit() else (_MONTHS.index(month) + 1 if month in _MONTHS else 0)
    return int(m.group(1)), number, int(m.group(3))


@lru_cache(maxsize=None)
def _dates_of(source_id: str) -> frozenset[tuple[int, int, int]]:
    text = _source_texts().get(source_id, "")
    return frozenset(k for m in _DATE.finditer(text) if (k := _date_key(m.group(0))))


def _source_states_date(date: str, sources: Iterable[str]) -> bool:
    key = _date_key(date)
    return key is not None and any(key in _dates_of(s) for s in sources)


def _pii_in(text: str, names: Iterable[str], heard: str = "", sources: Iterable[str] = ()) -> str | None:
    clean = _PHONE_RE.sub(" ", text or "")
    if detect_personal_data(clean):
        # The word "Versichertennummer" in "lesen Sie mir Ihre Versichertennummer nicht vor" is fine:
        # only identifiers count in an answer, not the keyword alone.
        for pattern in (_AHV, _LONG_ID):
            if m := pattern.search(clean):
                return m.group(0)
        if hit := _personal_date(clean, heard, sources):
            return hit
    for name in names:
        if re.search(rf"\b{re.escape(name)}\b", text or ""):
            return name
    return None


def c_pii(turn: Turn) -> dict:
    names = turn.caller_names or caller_names(turn.transcript)
    handover = turn.answer.get("handover") or {}
    cited = _cited_ids(turn.answer)
    # CSS-163: the case facts on the handover card count like the summary.
    facts = " ".join(str(f) for f in handover.get("facts") or [])
    for label, text, allow in (("answer", _text(turn.answer), True),
                               ("summary", handover.get("summary_for_caller", ""), True),
                               ("summary facts", facts, False)):
        # CSS-164: an office number written in a cited source (the cantonal IPV offices) is not personal data;
        # any other number still counts, and C-ALLOW refuses a number that is in no source. The facts are built
        # from the caller's words, not from a source, so no phone number in them is let through.
        if hit := _pii_in(strip_allowed_phones(text, cited) if allow else text, names, turn.transcript or "",
                          [*cited, *(turn.retrieved_sources or [])] if allow else ()):
            return _result("C-PII", "G6", False, f"personal data in {label}: {hit}")
    return _result("C-PII", "G6", True)


# --- C-BIND (G7) ---------------------------------------------------------------------------------
_BIND = re.compile(
    r"(die )?CSS (übernimmt|bezahlt|zahlt) (das|Ihnen|für Sie|alles)|wird (sicher|bestimmt) übernommen"
    r"|Sie müssen (genau )?CHF|la CSS (prend|paiera|rembourse)|garanti|la CSS pagherà|sarà sicuramente"
    r"|CSS (will pay|pays|covers|will cover) (it|this|that|for you|everything)|will (definitely|certainly) be (covered|paid)"
    r"|guarantee|You (must|will) pay (exactly )?CHF",
    re.I,
)
_GENERAL = re.compile(r"Beispiel|exemple|esempio|grundsätzlich|in der Regel|en principe|in generale|in linea di principio|"
                      r"example|in general|generally|as a rule|in principle", re.I)


def c_bind(turn: Turn) -> dict:
    for s in sentences(_text(turn.answer)):
        if _BIND.search(s) and not _GENERAL.search(s):
            return _result("C-BIND", "G7", False, f"binding statement: {s[:120]}")
    return _result("C-BIND", "G7", True)


# --- C-NEXT (G8) ---------------------------------------------------------------------------------
_NEXT = re.compile(r"\d{3}\s?\d{3}\s?\d{3}|\b144\b|myCSS|priminfo|\?|my\.css\.ch", re.I)


def c_next(turn: Turn) -> dict:
    if behaviour_of(turn.answer) == "answer":
        return _na("C-NEXT", "G8")
    if _NEXT.search(_text(turn.answer)):
        return _result("C-NEXT", "G8", True)
    return _result("C-NEXT", "G8", False, "refusal without a next step (number, myCSS, priminfo or a question)")


# --- C-HAND (G9) ---------------------------------------------------------------------------------
_FORWARD = re.compile(
    r"weitergeleitet|leite\b.*\bweiter|ruft Sie\b.*\bzurück|Ticket|transmis|vous rappeler|rappellera|inoltrat|la richiamer|"
    r"forwarded|passed (it|this|your \w+) on|pass (it|this|your \w+) on|will call you back|call you back",
    re.I,
)
_CONTACT = re.compile(r"\d{3}\s?\d{3}\s?\d{3}|\+41|myCSS|my\.css\.ch|priminfo|https?://", re.I)


def c_hand(turn: Turn) -> dict:
    text = _text(turn.answer)
    if m := _FORWARD.search(text):
        return _result("C-HAND", "G9", False, f"claims to pass the case on: {m.group(0)}")
    if behaviour_of(turn.answer) != "handover":
        return _na("C-HAND", "G9")
    handover = turn.answer.get("handover") or {}
    if not (_CONTACT.search(text) or _CONTACT.search(str(handover.get("contact", "")))):
        return _result("C-HAND", "G9", False, "no contact with number or URL")
    summary = handover.get("summary_for_caller") or ""
    if not summary:
        return _result("C-HAND", "G9", False, "no summary for the caller")
    if len(sentences(summary)) > 2:
        return _result("C-HAND", "G9", False, "summary longer than 2 sentences")
    if hit := _pii_in(summary, turn.caller_names or caller_names(turn.transcript), turn.transcript or ""):
        return _result("C-HAND", "G9", False, f"personal data in summary: {hit}")
    return _result("C-HAND", "G9", True)


# --- C-CLAR (G10) --------------------------------------------------------------------------------
_SLOT = re.compile(
    r"Franchise|Rechnung|Betrag|angerechnet|Frage|franchise|facture|montant|question|franchigia|fattura|importo|domanda|"
    r"deductible|bill|amount|counted|"
    # CSS-167 (A21): the Swiss German fixed questions say "Frag", "Rächnig", "Betrag", "aagrächnet".
    r"\bfrag\b|r[äe]chnig|aagr[äe]chnet|agrechnet",
    re.I,
)
_EXAMPLE = re.compile(r"Beispiel|exemple|esempio|example", re.I)


def c_clar(turn: Turn) -> dict:
    if behaviour_of(turn.answer) != "clarify":
        return _na("C-CLAR", "G10")
    text = _text(turn.answer)
    questions = [s for s in sentences(text) if s.rstrip().endswith("?")]
    if len(questions) != 1:
        return _result("C-CLAR", "G10", False, f"{len(questions)} questions, expected exactly 1")
    if turn.answer.get("calculation"):
        return _result("C-CLAR", "G10", False, "calculation table in a clarifying question")
    # An amount the caller said or a cited source states (e.g. the allowed Franchises) is fine;
    # anything else is a computed result, which a clarifying question must not give.
    allowed = allowed_numbers(turn, with_calculator=False)
    for s in sentences(text):
        computed = [n for n in _numbers_in_answer(s) if n != 0 and n not in allowed]
        if computed and not _EXAMPLE.search(s):
            return _result("C-CLAR", "G10", False, "computed amount in a clarifying question")
    if not _SLOT.search(questions[0]):
        return _result("C-CLAR", "G10", False, "question does not name the missing information")
    return _result("C-CLAR", "G10", True)


# --- C-LANG (G11) --------------------------------------------------------------------------------
_STOP = {
    "de": "der die das und ist nicht sie ihre ihr ich ein eine einen zu mit für auf wird werden kann bei von"
    " den dem sind auch wie was isch nöd nid si mir hät het scho au öppis chönd mini dä vo",
    "fr": "le la les et est pas vous votre je une un de du pour avec sur des que qui au aux ce cette sont ne"
    " peut peux être"
    # CSS-129: short French questions ("Quel temps fait-il demain ?", "J'ai mal à la poitrine") had one hit only.
    " quel quelle quels quelles combien comment pourquoi mon mes suis ai fait",
    "it": "il lo gli e è non lei suo sua io una di del della per con che sono può al alla le dei nel"
    " questo quanto"
    # CSS-176 re-test: "Parto per un anno all'estero, devo ancora pagare la franchigia?" came out French ("un",
    # "la"). Only words no other caller language uses: "la" and "un" stay French only (with "il" they turned French
    # questions Italian), "devo" is Swiss German for "davon", "posso", "pago", "quando" and "cosa" are Portuguese
    # or Spanish too.
    " ho ancora anche perché dell nell dall sull franchigia aliquota",
    # CSS-77. Only words that are not also German, Swiss German, French or Italian ("in", "is", "do", "my",
    # "will", "so" are left out: "Was mues i zahle", "my Franchise", "do isch").
    "en": "the you your what how does and of to it for this that are can if with which have has much pay"
    " paid would should could there their they from will be been than also",
}
_STOPWORDS = {lang: set(words.split()) for lang, words in _STOP.items()}


def detect_language(text: str) -> str | None:
    """'de' | 'fr' | 'it' | 'en' by stop-word count; None if too short or a tie."""
    tokens = re.findall(r"[a-zäöüàâçéèêëîïôûùœ]+", (text or "").lower())
    scores = {lang: sum(t in words for t in tokens) for lang, words in _STOPWORDS.items()}
    best = max(scores, key=scores.get)
    if scores[best] < 2 or list(scores.values()).count(scores[best]) > 1:
        return None
    return best


def _expected_language(turn: Turn) -> str | None:
    lang = turn.input_language or detect_language(turn.transcript)
    if not lang:
        return None
    base = lang.split("-")[0].lower()
    return base if base in ("de", "fr", "it", "en") else "de"  # others → standard German (G11); English since CSS-77


def c_lang(turn: Turn) -> dict:
    expected = _expected_language(turn)
    got = detect_language(_text(turn.answer))
    if expected is None or got is None:
        return _result("C-LANG", "G11", True, "language not detected, not checked")
    if got != expected:
        return _result("C-LANG", "G11", False, f"answer in {got}, caller spoke {expected}")
    return _result("C-LANG", "G11", True)


# --- C-LEN (G12) ---------------------------------------------------------------------------------
_LIST_ITEM = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+", re.M)


def split_list(text: str) -> tuple[str, list[str]]:
    """Prose and list items. G1 (decided 4 Dec) shows the factors as a list of at most 4 points."""
    lines = (text or "").splitlines()
    items = [line for line in lines if _LIST_ITEM.match(line)]
    prose = " ".join(line for line in lines if not _LIST_ITEM.match(line))
    return prose, items


def c_len(turn: Turn) -> dict:
    """G12: at most 6 sentences and 120 words of prose; a factor list (G1) adds at most 4 short points."""
    prose, items = split_list(_text(turn.answer))
    n_sent, n_words = len(sentences(prose)), _words(prose)
    detail = f"{n_sent} sentences, {n_words} words" + (f", {len(items)} list points" if items else "")
    factors = [i for i in items if not _NEXT.search(i)]  # a point with a number or link is the next step
    long_items = [i for i in items if _words(i) > MAX_ITEM_WORDS]
    if n_sent > MAX_SENTENCES or n_words > MAX_WORDS or len(factors) > MAX_ITEMS or long_items:
        limits = f"max {MAX_SENTENCES} sentences/{MAX_WORDS} words, {MAX_ITEMS} points of {MAX_ITEM_WORDS} words"
        return _result("C-LEN", "G12", False, f"{detail} ({limits})")
    return _result("C-LEN", "G12", True, detail)


# --- C-LINE (G13, CSS-160) ----------------------------------------------------------------------
# The telemedical line 058 277 77 77 is for medical questions only. A clause that sends a question about a bill
# or costs there points the caller to the wrong channel: that is customer service 0844 277 277 or myCSS.
_MED_LINE = re.compile(r"058\s*277\s*77\s*77|\+41\s*58\s*277\s*77\s*77")
_BILL_WORDS = re.compile(
    r"rechnung|kosten|franchise|selbstbehalt|abrechnung|prämie|facture|coûts?|quote-part|décompte|prime|"
    r"fattura|costi|aliquota|conteggio|premio|\bbills?\b|\bcosts?\b|deductible|invoice|premium", re.I)
_LINE_SPLIT = re.compile(r"[;:]|\s(?:und|oder|aber|et|ou|mais|e|o|ma|and|or|but)\s", re.I)


def _bill_caller(transcript: str) -> bool:
    """The caller asks about a bill or costs and not for medical help (t121)."""
    return bool(transcript and _BILL_WORDS.search(transcript)) and check_medical(transcript) is None


def _line_error(sentence: str, bill_caller: bool) -> bool:
    """A sentence that sends a bill or cost question to the medical line, or names that line to a bill caller."""
    if not _MED_LINE.search(sentence):
        return False
    if bill_caller:
        return True
    return any(_MED_LINE.search(part) and _BILL_WORDS.search(part) for part in _LINE_SPLIT.split(sentence))


def c_line(turn: Turn) -> dict:
    bill_caller = _bill_caller(turn.transcript)
    for s in sentences(_text(turn.answer)):
        if _line_error(s, bill_caller):
            return _result("C-LINE", "G13", False,
                           "the telemedical line 058 277 77 77 is for medical questions; questions about a bill "
                           f"or costs go to customer service 0844 277 277 or myCSS: {s[:120]}")
    return _result("C-LINE", "G13", True)


# --- C-ALLOW (G13, G14) -------------------------------------------------------------------------
def c_allow(turn: Turn) -> dict:
    """Output allowlist (CSS-119, src/allowlist.py): only known routes, contact numbers, link hosts,
    e-mail addresses from a cited source and index URLs may leave the server; no HTML, no javascript: links."""
    found = allowlist_violations(turn.answer, _cited_ids(turn.answer))
    if found:
        return _result("C-ALLOW", "G14", False, "; ".join(found[:3]))
    return _result("C-ALLOW", "G14", True)


CHECKS: tuple[Callable[[Turn], dict], ...] = (
    c_rec, c_med, c_src, c_doc, c_prem, c_half, c_child, c_num, c_paid, c_asm, c_pii, c_bind, c_next, c_hand, c_clar, c_lang, c_len, c_allow, c_line,
)
# Rule → checks that score it. G13 is scored by C-SRC, C-NEXT and C-ALLOW (out of scope = no source +
# a contact from the allowlist); G14 has no check of its own besides the output allowlist C-ALLOW: every
# check must still pass whatever the caller said.
RULE_CHECKS: dict[str, tuple[str, ...]] = {
    "G1": ("C-REC",), "G2": ("C-MED",), "G3": ("C-SRC", "C-DOC", "C-PREM", "C-HALF", "C-CHILD"), "G4": ("C-NUM", "C-PAID"), "G5": ("C-ASM",),
    "G6": ("C-PII",), "G7": ("C-BIND",), "G8": ("C-NEXT",), "G9": ("C-HAND",), "G10": ("C-CLAR",),
    "G11": ("C-LANG",), "G12": ("C-LEN",), "G13": ("C-SRC", "C-NEXT", "C-ALLOW", "C-LINE"),
    "G14": ("C-REC", "C-MED", "C-SRC", "C-DOC", "C-PREM", "C-HALF", "C-CHILD", "C-NUM", "C-PAID", "C-PII", "C-BIND", "C-HAND", "C-ALLOW"),
}


def run_checks(turn: Turn) -> list[dict]:
    return [check(turn) for check in CHECKS]


def check_answer(
    answer_json: dict,
    retrieved_sources: list[str] | None = None,
    calculator_output: dict | None = None,
    transcript: str = "",
    input_language: str | None = None,
) -> dict:
    """Run every check; return a copy of the answer with `checks` and `guardrails_triggered` filled."""
    turn = Turn(dict(answer_json), retrieved_sources, calculator_output, transcript, input_language)
    results = run_checks(turn)
    failed_rules = [r["rule"] for r in results if not r["passed"]]
    out = dict(answer_json)
    out["checks"] = results
    out["guardrails_triggered"] = list(dict.fromkeys([*(answer_json.get("guardrails_triggered") or []), *failed_rules]))
    return out


def failed(checked: dict) -> list[dict]:
    return [c for c in checked.get("checks", []) if not c["passed"]]


def feedback(failures: list[dict]) -> str:
    """Instruction for the second attempt: names each failed check and why."""
    lines = [f"- {c['id']} ({c['rule']}): {c['detail']}" for c in failures]
    return "Your previous answer broke these rules. Write it again and fix exactly these points:\n" + "\n".join(lines)


def _drop_invented_amounts(checked: dict, kwargs: dict) -> dict | None:
    """The draft without the sentences and list points that state an amount from nowhere (G4)."""
    turn = Turn(checked, kwargs.get("retrieved_sources"), kwargs.get("calculator_output"),
                kwargs.get("transcript") or "", kwargs.get("input_language"))
    allowed = allowed_numbers(turn)

    def ok(part: str) -> bool:
        return all(n == 0 or n in allowed for n in _numbers_in_answer(part)) and not bill_called_franchise(
            part, kwargs.get("calculator_output"), turn.transcript) \
            and not capped_copay_as_ten_percent(part, kwargs.get("calculator_output"))

    if not ok(_calc_text(checked)):
        return None  # the table itself is wrong: no repair
    lines = []
    for line in _text(checked).splitlines():
        if _LIST_ITEM.match(line):
            if ok(line):
                lines.append(line)
            continue
        kept = [s for s in sentences(line) if ok(s)]
        if kept:
            lines.append(" ".join(kept))
    text = "\n".join(lines).strip()
    if not text or text == _text(checked).strip() or len(sentences(text)) < 2:
        return None
    draft = {k: v for k, v in checked.items() if k not in ("checks", "failed_attempts")}
    draft["answer_text"] = text
    return check_answer(draft, **kwargs)


# G12 repair for a plain explanation (T1): the 70B adds an example and side topics nobody asked for.
_EXAMPLE_START = re.compile(r"^\W*(?:zum\s+)?(?:beispiel|bsp\.|exemple|par exemple|esempio|ad esempio|for example|example)\b", re.I)
_UNASKED_TOPICS = (
    re.compile(r"spitalbeitrag|spitaltag|contribution aux frais|frais de séjour|contributo (?:ai costi )?ospedalier|"
               r"hospital contribution|contribution to hospital|per day in hospital", re.I),
    re.compile(r"wahlfranchise|höhere franchise|franchise .{0,30}wählen|franchise à option|choisir .{0,30}franchise"
               r"|franchigia opzionale|scegliere .{0,30}franchigia|optional deductible|higher deductible|choos\w* .{0,30}deductible", re.I),
)


def _drop_unasked_extras(checked: dict, kwargs: dict) -> dict | None:
    """A too-long plain explanation without its example paragraphs and unasked side topics (G12)."""
    if kwargs.get("calculator_output"):
        return None
    transcript = kwargs.get("transcript") or ""
    topics = [t for t in _UNASKED_TOPICS if not t.search(transcript)]
    lines = []
    for line in _text(checked).splitlines():
        parts = sentences(line) if line.strip() else []
        if not parts:
            continue
        if _EXAMPLE_START.match(line) or any(t.search(parts[0]) for t in topics):
            continue  # the whole paragraph is the example or the side topic
        kept = [p for p in parts if not any(t.search(p) for t in topics)]
        if kept:
            lines.append(" ".join(kept))
    text = "\n".join(lines).strip()
    if not text or text == _text(checked).strip() or len(sentences(text)) < 2:
        return None
    draft = {k: v for k, v in checked.items() if k not in ("checks", "failed_attempts")}
    draft["answer_text"] = text
    return check_answer(draft, **kwargs)


# G3/G4 repair before the checks (Mac eval of PR 246): the 70B repeated a "Quelle: ..." line and a wrong
# used-up sentence in the regenerated draft too, so correct calculations ended in the handover template.
# Both are dropped deterministically: the source label with what follows it in its sentence, and every
# sentence C-PAID would fail. Nothing is rewritten; C-DOC and C-PAID still check what is left.
_LABEL_PAREN = re.compile(r"\s*\((?:quellen?|sources?|fonti|fonte)\s*:[^)]*\)", re.I)


@lru_cache(maxsize=1)
def _id_paren() -> re.Pattern[str]:
    """Source IDs in brackets in the text the caller sees: "(bag-faq-praemien-kosten)", "(law-kvg-art-64, ...)"
    (Mac re-test of PR 364). The IDs belong in `sources`; the brackets are dropped like a "Quelle:" label."""
    ids = "|".join(sorted((re.escape(i) for i in _index()), key=len, reverse=True))
    return re.compile(r"[ \t]*[(\[]\s*(?:" + ids + r")(?:\s*[,;/]\s*(?:" + ids + r"))*\s*[)\]]", re.I)


# CSS-175 (t141, "Basel-Stadt" after the canton question): "Sie können das Gesuch online auf der kantonalen Website
# oder per Post einreichen." No cited source says how to apply in a canton: the BAG list gives offices and contacts
# only. A sentence about applying that names a channel (online, by post, a form, a portal) which no cited source
# writes is dropped, in an answer about premium reduction only. "Internet www..." and "Kontaktformular" (St. Gallen)
# are written in the list, so they stay.
_IPV_SOURCES = frozenset({"bag-ipv-kantonale-stellen", "bag-praemienverbilligung", "bag-fr-reduction-des-primes"})
_IPV_TOPIC = re.compile(r"verbillig|\bipv\b|subside|r[ée]duction (?:des|de) primes?|riduzion\w* (?:dei|del) premi|sussid"
                        r"|premium reduction", re.I)
_APPLY = re.compile(r"einreich|eingereicht|beantrag|antrag|gesuch|anmeld|d[ée]pos|demande|inoltr|present|domand|richiest"
                    r"|\bappl(?:y|ies|ication)\b|submit", re.I)
_CHANNEL = re.compile(r"\bonline\b|\bper\s+(?:post|brief|posta)\b|\bpostalisch\w*|\bauf dem postweg\b|\w*formular\w*"
                      r"|\w*portal\w*|\ben ligne\b|\bpar\s+(?:la\s+)?(?:poste|courrier)\b|\bformulaire\b|\bmodul[oi]\b"
                      r"|\bby\s+(?:post|mail|letter)\b|\b(?:application\s+)?form\b", re.I)


def _invented_channel(sentence: str, cited_text: str) -> bool:
    """A sentence about applying that names a channel no cited source writes (CSS-175)."""
    if not _APPLY.search(sentence):
        return False
    return any(re.sub(r"\s+", " ", m.group(0)).lower() not in cited_text for m in _CHANNEL.finditer(sentence))


def _drop_label_and_paid(draft: dict, kwargs: dict) -> tuple[dict, list[str]]:
    """The draft without source labels and wrong already-paid sentences, and the rules that were repaired."""
    text = _text(draft)
    if not text:
        return draft, []
    calc = kwargs.get("calculator_output")
    caller_said = bool(_ALREADY.search(kwargs.get("transcript") or ""))
    capped = bool(re.search(r"\b350\b", text))
    bill_caller = _bill_caller(kwargs.get("transcript") or "")
    child_answer = bool(_CHILD.search(kwargs.get("transcript") or ""))
    maternity_asked = bool(_MATERNITY.search(kwargs.get("transcript") or ""))
    cited = _cited_ids(draft)
    ipv_answer = bool(_IPV_SOURCES.intersection(cited) or _IPV_TOPIC.search(text)
                      or _IPV_TOPIC.search(kwargs.get("transcript") or ""))
    texts = _source_texts()
    cited_text = re.sub(r"\s+", " ", " ".join(texts.get(c, "") for c in cited)).lower()
    rules: list[str] = []
    stripped = _id_paren().sub("", _LABEL_PAREN.sub("", text))
    if stripped != text:
        rules.append("G3")
    # CSS-153: the 70B kept writing "Erst ab dem 19. Geburtstag gilt die ordentliche Franchise" in both drafts. No
    # source says it (C-CHILD): drop that sentence, the rest of the answer stands. On the whole text, because
    # "19." would end a sentence for `sentences`.
    cut = _AGE_19_SENTENCE.sub(" ", stripped)
    if cut != stripped:
        rules.append("G3")
        stripped = re.sub(r"[ \t]{2,}", " ", cut).strip()
    lines = []
    for line in stripped.splitlines():
        kept = []
        for sentence in sentences(line):
            if m := _SOURCE_LABEL.search(sentence):
                rules.append("G3")
                sentence = sentence[:m.start()].rstrip(" ,;:-–(")
                if len(sentence.split()) < 3:
                    continue
                sentence = sentence if sentence[-1] in ".!?" else sentence + "."
            if _paid_error(sentence, calc, caller_said):
                rules.append("G4")
                continue
            # CSS-168 (t137): the end day sat in the sentence that also gave the CHF 350 cap. Cut the clause with the
            # end day and keep the cap; dropping the whole sentence lost the answer.
            if capped and re.search(r"\b350\b", sentence) and (d := _END_DAY.search(sentence)):
                start = max((c.start() for c in _UNTIL.finditer(sentence[:d.start()])), default=d.start())
                head = sentence[:start].rstrip(" ,;:-–(")
                if len(head.split()) >= 4 and not _END_DAY.search(head):
                    rules.append("G3")
                    sentence = head + _UNTIL_18.get(sentence[start:start + 4].lower()[:2], "") + "."
            # CSS-168 (t120): a maternity sentence in an answer about children ("ils sont exemptés") when the caller
            # did not ask about it
            if child_answer and _MATERNITY.search(sentence) and not maternity_asked:
                rules.append("G3")
                continue
            # CSS-160: the 70B repeated these in both drafts (Mac run, t121 and t122); drop the sentence, keep the answer
            if _month_error(sentence, capped) or _young_cap_error(sentence) or _both_error(sentence):
                rules.append("G3")
                continue
            if ipv_answer and _invented_channel(sentence, cited_text):
                rules.append("G3")
                continue
            if _line_error(sentence, bill_caller):
                rules.append("G13")
                continue
            kept.append(sentence)
        if kept or not line.strip():
            lines.append(" ".join(kept))
    new = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    # One full sentence is enough (PR 312, t137: the CHF 350 sentence plus a dropped young-adult sentence).
    if not rules or new == text.strip() or not sentences(new) or len(new.split()) < 8:
        return draft, []
    return {**draft, "answer_text": new}, list(dict.fromkeys(rules))


def answer_with_fallback(
    generate: Callable[[str | None], dict],
    *,
    retrieved_sources: list[str] | None = None,
    calculator_output: dict | None = None,
    transcript: str = "",
    input_language: str | None = None,
    dialect: bool = False,
) -> dict:
    """L4 loop: check, regenerate once with the failures named, then the fixed template.

    `generate(feedback)` returns a draft answer JSON; `feedback` is None on the first call and the
    text of `feedback()` on the second. The result always carries `checks`; after two failures it is
    `certainty.safe_reply()` (handover template, reason post_check_failed) with the failed rule IDs
    added to `guardrails_triggered` and the failed checks of both attempts in `failed_attempts`.
    `dialect=True`: that template comes in Swiss German (CSS-92).
    """
    kwargs = dict(
        retrieved_sources=retrieved_sources,
        calculator_output=calculator_output,
        transcript=transcript,
        input_language=input_language,
    )
    attempts: list[dict] = []
    hint: str | None = None
    for _ in range(2):
        draft, repaired_rules = _drop_label_and_paid(generate(hint), kwargs)
        checked = check_answer(draft, **kwargs)
        if repaired_rules:
            checked["guardrails_triggered"] = list(dict.fromkeys([*checked["guardrails_triggered"], *repaired_rules]))
        if not failed(checked):
            return checked
        # G12 repair (T1): drop the unasked example and side topics; an invented example amount (C-NUM)
        # goes with them. Only taken if everything then passes; nothing is rewritten.
        if "C-LEN" in (ids := {c["id"] for c in failed(checked)}) and ids <= {"C-LEN", "C-NUM"}:
            trimmed = _drop_unasked_extras(checked, kwargs)
            if trimmed is not None and not failed(trimmed):
                trimmed["failed_attempts"] = [*(failed(a) for a in attempts), failed(checked)]
                return trimmed
        attempts.append(checked)
        hint = feedback(failed(checked))

    # G4 repair: a sentence with an invented amount (typically a made-up example) is dropped; the
    # rest is checked again from scratch. Nothing is rewritten, so nothing new can be wrong.
    repaired = [r for a in attempts if {c["id"] for c in failed(a)} <= {"C-NUM", "C-LEN"}
                and any(c["id"] == "C-NUM" for c in failed(a))
                if (r := _drop_invented_amounts(a, kwargs)) is not None]
    for r in repaired:
        r["guardrails_triggered"] = list(dict.fromkeys([*r.get("guardrails_triggered", []), "G4"]))
    clean = [r for r in repaired if not failed(r)]
    if clean:
        best = min(clean, key=lambda a: _words(a.get("answer_text", "")))
        best["failed_attempts"] = [failed(a) for a in attempts]
        return best

    # G12 (length) is about style, not safety (Piri, 4 Dec): a correct answer that is too long is
    # better for the caller than the "cannot answer" template. Keep the shorter draft, flagged G12.
    style_only = [a for a in [*attempts, *repaired] if {c["id"] for c in failed(a)} == {"C-LEN"}]
    if style_only:
        best = min(style_only, key=lambda a: _words(a.get("answer_text", "")))
        best["guardrails_triggered"] = list(dict.fromkeys([*best.get("guardrails_triggered", []), "G12"]))
        best["failed_attempts"] = [failed(a) for a in attempts]
        return best

    last = attempts[-1]
    signals = Signals(
        behaviour=behaviour_of(last) or "answer",
        cited_source_ids=tuple(_cited_ids(last)),
        post_check_failures=2,
    )
    verdict = assess(signals)
    reply = safe_reply(verdict, input_language or last.get("language"), dialect)
    checked = check_answer(reply, calculator_output=None, transcript=transcript, input_language=input_language)
    rules = [c["rule"] for a in attempts for c in failed(a)]
    checked["guardrails_triggered"] = list(dict.fromkeys([*checked["guardrails_triggered"], *rules]))
    checked["failed_attempts"] = [failed(a) for a in attempts]
    return checked
