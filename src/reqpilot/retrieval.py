"""Recherche des exigences concernées par une anomalie (BM25 + glossaire métier).

Les rapports d'anomalie emploient le vocabulaire du terrain (« phantom braking », « overpass »,
« mirror LED ») alors que les exigences emploient celui de la spécification (« false braking »,
« bridge », « warning light »). Un petit glossaire ADAS fait le pont entre les deux, comme le
ferait un ingénieur qui connaît le projet. La fonction concernée (AEB, ACC…) est aussi devinée
à partir de mots-clés pour favoriser les exigences de la bonne fonction.
"""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from .models import Issue, Requirement

STOPWORDS = set("""a an the of to in on at for with by from and or not no is are was were be been it its this that
these those as when while if then than shall should will after before during into over under our we
system vehicle ego""".split())

# glossaire terrain -> vocabulaire de spécification, écrit à partir du jeu de développement SEULEMENT
# (les jeux validation et test mesurent donc aussi ce que ce glossaire ne couvre pas)
GLOSSARY = {
    "phantom": ["false"], "ghost": ["false"], "unexpected": ["false"], "sudden": ["false"],
    "overpass": ["bridge"], "led": ["light"], "blink": ["flash"], "blinking": ["flash"],
    "dummy": ["pedestrian"], "child": ["pedestrian"],
    "engaged": ["active"], "stays": ["active"], "jerky": ["acceleration"], "harsh": ["acceleration"],
    "mud": ["blocked", "blockage"], "covered": ["blocked"],
    "unplugged": ["failure"], "disconnected": ["failure"], "cluster": ["instrument", "warning"],
    "switched": ["deactivate"], "off": ["deactivate"], "late": ["within"], "slow": ["within"],
    "ack": ["acknowledge"], "acknowledgement": ["acknowledge"],
    "boot": ["ready"], "start": ["ready", "operate"],
}

FEATURE_KEYWORDS = {
    "AEB": ["aeb", "braking", "brake", "pedestrian", "ttc", "collision", "deceleration", "fusion", "perception"],
    "ACC": ["acc", "time gap", "set speed", "preceding", "cruise", "activation"],
    "LKA": ["lka", "lane", "steering", "torque", "lateral"],
    "BSD": ["blind spot", "mirror", "bsd", "rear radar", "motorcycle"],
    "HMI": ["hmi", "message", "display", "speed limit"],
    "DIAG": ["dtc", "diagnostic", "ecu", "voltage", "power-up"],
}


def _stem(w: str) -> str:
    for suf in ("ings", "ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokenize(text: str, expand: bool = False) -> list[str]:
    words = re.findall(r"[a-z][a-z\-]*", text.lower())
    out = []
    for w in words:
        if w in STOPWORDS:
            continue
        out.append(_stem(w))
        if expand:
            out += [_stem(x) for x in GLOSSARY.get(w, [])]
    return out


def guess_features(text: str) -> list[str]:
    low = text.lower()
    scores = {f: sum(low.count(k) for k in kws) for f, kws in FEATURE_KEYWORDS.items()}
    best = max(scores.values())
    return [f for f, s in scores.items() if s == best and s > 0]


class RequirementIndex:
    def __init__(self, reqs: list[Requirement]):
        self.reqs = reqs
        self.bm25 = BM25Okapi([tokenize(f"{r.feature} {r.text}") for r in reqs])

    def search(self, query: str, k: int = 5, feature_boost: float = 1.5) -> list[tuple[str, float]]:
        scores = self.bm25.get_scores(tokenize(query, expand=True))
        feats = set(guess_features(query))
        ranked = []
        for r, s in zip(self.reqs, scores, strict=True):
            ranked.append((r.id, float(s) * (feature_boost if r.feature in feats else 1.0)))
        ranked.sort(key=lambda x: -x[1])
        return ranked[:k]

    def search_issue(self, issue: Issue, k: int = 5) -> list[tuple[str, float]]:
        return self.search(f"{issue.title}. {issue.title}. {issue.description}", k)
