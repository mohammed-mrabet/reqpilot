"""Règles de qualité des exigences : déterministes, explicables, testables.

Chaque règle s'inspire des bonnes pratiques de rédaction reconnues en ingénierie système : une
exigence doit être non ambiguë, vérifiable, singulière et complète. La structure attendue est celle
d'EARS (Easy Approach to Requirements Syntax, Mavin et al., 2009), très utilisée dans l'automobile :

    Ubiquitaire   : The <système> shall <réponse>.
    Événement     : When <déclencheur>, the <système> shall <réponse>.
    État          : While <état>, the <système> shall <réponse>.
    Indésirable   : If <condition>, then the <système> shall <réponse>.
    Option        : Where <option>, the <système> shall <réponse>.

Ces règles donnent la base « sûre » de l'outil : elles ne se trompent pas d'une exécution à l'autre,
et chaque défaut signalé cite les mots exacts qui le justifient. Le LLM vient ensuite compléter
ce que des listes de mots ne peuvent pas voir.
"""

from __future__ import annotations

import re

from .models import Finding, Requirement, Severity

# --- vocabulaire -------------------------------------------------------------------------

VAGUE_TERMS = [
    "quickly", "promptly", "rapidly", "fast", "as soon as possible", "immediately", "timely",
    "appropriate", "appropriately", "adequate", "adequately", "sufficient", "sufficiently", "enough",
    "reasonable", "reasonably", "user-friendly", "user friendly", "easy", "easily", "intuitive",
    "comfortable", "smooth", "smoothly", "efficient", "efficiently", "robust", "reliable", "reliably",
    "relevant", "normal", "typical", "approximately", "roughly", "several", "minimal", "optimal",
    "significant", "good", "better", "best", "flexible", "seamless", "state-of-the-art",
    "all weather conditions", "all conditions", "any condition", "any situation", "in all cases",
]
ESCAPE_CLAUSES = [
    "if possible", "as far as possible", "where possible", "when possible", "if necessary",
    "where necessary", "if applicable", "where applicable", "when applicable", "as appropriate",
    "to the extent possible", "if practical", "if feasible",
]
OPEN_ENDED = ["etc", "and so on", "and so forth", "among others", "including but not limited to", "or similar"]
WEAK_MODALS = ["should", "will", "must", "may", "could", "can", "might", "would"]
PRONOUN_STARTS = ["it", "they", "this", "that", "these", "those", "he", "she"]

# Verbes de comportement continu : sans aucune valeur, l'exigence n'a pas de critère d'acceptation.
# Liste tirée de l'analyse des erreurs du jeu de validation (v0.2), pas du jeu de test.
CONTINUOUS_VERBS = ["brake", "keep", "maintain", "follow", "stop", "track"]
PERCEPTION_PHRASES = ["be visible", "be audible", "be perceptible"]

# Unités physiques reconnues après un nombre
UNITS = [
    "km/h", "m/s²", "m/s^2", "m/s2", "m/s", "rad/s", "deg/s", "°/s", "ms", "µs", "us", "min", "s", "h",
    "kHz", "MHz", "GHz", "Hz", "km", "cm", "mm", "m", "Nm", "N", "kN", "mV", "V", "mA", "A", "W", "kW",
    "dBm", "dB", "%", "°C", "°", "deg", "rad", "bar", "kPa", "Pa", "kg", "g", "fps", "px", "lux",
    "cycles", "cycle", "frames", "frame", "times", "objects", "targets", "ASIL",
]
# Grandeurs sans dimension : un nombre nu y est normal
DIMENSIONLESS_CONTEXT = ["confidence", "probability", "ratio", "factor", "score", "recall", "precision", "gain", "index"]

_NUM = r"-?\d+(?:[.,]\d+)?"
_UNIT_RE = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_QTY = re.compile(rf"(?<![\w.\-])({_NUM})\s*({_UNIT_RE})(?![\w/])")
_NUMBER = re.compile(rf"(?<![\w.\-]){_NUM}(?!\w|[.,]\d)")
# intervalles « 30 and 160 km/h », « 1.0 s and 2.5 s », « 30 to 160 km/h »
_RANGE = re.compile(
    rf"(?<![\w.\-])({_NUM})\s*(?:({_UNIT_RE})\s+)?(?:and|to|-|–|or)\s*(?:below\s+|above\s+)?({_NUM})\s*({_UNIT_RE})(?![\w/])"
)


def _find_phrase(text: str, phrases: list[str]) -> str | None:
    low = text.lower()
    for p in sorted(phrases, key=len, reverse=True):
        if re.search(rf"(?<![\w-]){re.escape(p)}(?![\w-])", low):
            return p
    return None


def quantities(text: str) -> list[tuple[float, str]]:
    """Grandeurs chiffrées d'une exigence : [(valeur, unité)], y compris les bornes des intervalles."""
    out = []
    covered = set()
    for m in _RANGE.finditer(text):
        if m.group(2) and m.group(2) != m.group(4):
            continue  # deux unités différentes : ce n'est pas un intervalle
        unit = m.group(4)
        out += [(float(m.group(1).replace(",", ".")), unit), (float(m.group(3).replace(",", ".")), unit)]
        covered.update(range(m.start(), m.end()))
    for m in _QTY.finditer(text):
        if m.start() not in covered:
            out.append((float(m.group(1).replace(",", ".")), m.group(2)))
    return out


def unitless_numbers(text: str) -> list[str]:
    """Nombres sans unité, hors identifiants, bornes d'intervalle et grandeurs sans dimension."""
    ok_spans = [range(m.start(), m.end()) for m in _QTY.finditer(text)]
    ok_spans += [range(m.start(), m.end()) for m in _RANGE.finditer(text)]
    bad = []
    for m in _NUMBER.finditer(text):
        if any(m.start() in s for s in ok_spans):
            continue
        before = text[max(0, m.start() - 30) : m.start()].lower()
        if any(w in before.split()[-3:] for w in DIMENSIONLESS_CONTEXT) or any(c in before for c in DIMENSIONLESS_CONTEXT):
            continue
        bad.append(m.group(0))
    return bad


def ears_pattern(text: str) -> str:
    t = text.strip().lower()
    has_shall = " shall " in f" {t} "
    if t.startswith("while ") and " when " in t:
        return "complexe (état + événement)"
    if t.startswith("when "):
        return "événement" if has_shall else "non conforme"
    if t.startswith("while "):
        return "état" if has_shall else "non conforme"
    if t.startswith("if "):
        return "indésirable" if ", then " in t else "indésirable incomplet (sans « then »)"
    if t.startswith("where "):
        return "option"
    if t.startswith("the ") and has_shall:
        trailing = re.search(r"\b(when|if|while|after|before)\b", t.split(" shall ", 1)[1])
        return "ubiquitaire (condition en fin de phrase)" if trailing else "ubiquitaire"
    return "non conforme"


def _response_part(text: str) -> str:
    parts = re.split(r"\bshall\b", text, maxsplit=1, flags=re.I)
    return parts[1] if len(parts) > 1 else text


def check_requirement(req: Requirement) -> list[Finding]:
    text = req.text
    low = text.lower()
    found: list[Finding] = []

    def add(rule, sev, msg, evidence=""):
        found.append(Finding(requirement_id=req.id, rule=rule, severity=sev, message=msg, evidence=evidence))

    if (p := _find_phrase(text, VAGUE_TERMS)):
        add("VAGUE", Severity.ERROR, f"Terme vague « {p} » : remplacer par une valeur mesurable.", p)
    if (p := _find_phrase(text, ESCAPE_CLAUSES)):
        add("ESCAPE", Severity.ERROR, f"Clause d'échappement « {p} » : l'exigence devient impossible à vérifier.", p)
    if (p := _find_phrase(text, OPEN_ENDED)):
        add("OPEN_ENDED", Severity.ERROR, f"Liste ouverte « {p} » : énumérer tous les cas couverts.", p)

    if not re.search(r"\bshall\b", low):
        modal = next((m for m in WEAK_MODALS if re.search(rf"\b{m}\b", low)), None)
        add("WEAK_MODAL", Severity.ERROR,
            f"Verbe « {modal or 'absent'} » au lieu de « shall » : l'obligation n'est pas explicite.", modal or "")

    first = re.match(r"\s*(\w+)", low)
    if first and first.group(1) in PRONOUN_STARTS:
        add("PRONOUN", Severity.ERROR, f"Sujet « {first.group(1)} » : nommer explicitement le système concerné.",
            first.group(1))

    if not any(f.rule == "VAGUE" for f in found) and not re.search(r"\d", text):
        # seul le verbe principal compte (« shall brake… », pas « …when the brake pedal is pressed »)
        m = re.search(r"\bshall\s+(?:not\s+)?(?:\w+ly\s+)?(\w+(?:\s+\w+)?)", text, re.I)
        head = m.group(1).lower() if m else ""
        response = head
        verb = next((v for v in CONTINUOUS_VERBS if re.match(rf"{v}\b", head)), None)
        phrase = next((p for p in PERCEPTION_PHRASES if p in response), None)
        if verb or phrase:
            add("VAGUE", Severity.ERROR,
                f"Aucun critère mesurable pour « {verb or phrase} » : préciser une valeur (distance, délai, écart…).",
                verb or phrase)

    if (nums := unitless_numbers(text)):
        add("MISSING_UNIT", Severity.ERROR, f"Valeur sans unité : {', '.join(nums)}.", nums[0])

    n_shall = len(re.findall(r"\bshall\b", low))
    response = _RANGE.sub("<range>", _response_part(text))
    if n_shall >= 2:
        add("COMPOUND", Severity.ERROR, "Plusieurs « shall » : séparer en exigences unitaires, testables une par une.",
            "shall … shall")
    elif re.search(r"\band\b", response, re.I) and len(_QTY.findall(response)) >= 2:
        add("COMPOUND", Severity.ERROR, "Deux contraintes chiffrées dans une seule exigence : la séparer.", "and")
    elif (m := re.search(r"\bshall\s+(?:not\s+)?([a-z]+)\s+and\s+([a-z]+)\s+[a-z]", low)) \
            and not m.group(1).endswith("ly"):
        # deux actions sur un même objet (« shall log and transmit faults ») : deux vérifications distinctes
        add("COMPOUND", Severity.ERROR, f"Deux actions « {m.group(1)} » et « {m.group(2)} » : une exigence par action.",
            f"{m.group(1)} and {m.group(2)}")

    pattern = ears_pattern(text)
    if pattern in ("non conforme", "indésirable incomplet (sans « then »)") or "fin de phrase" in pattern:
        add("EARS_STRUCTURE", Severity.INFO, f"Structure EARS : {pattern}.")
    if re.search(r"\bshall not\b", low):
        add("NEGATIVE", Severity.INFO, "Exigence négative : vérifier qu'elle est testable (scénarios à couvrir).")
    return found


DEFECT_RULES = ["VAGUE", "ESCAPE", "OPEN_ENDED", "MISSING_UNIT", "COMPOUND", "WEAK_MODAL", "PRONOUN"]
