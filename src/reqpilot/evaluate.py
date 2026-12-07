"""Évaluation chiffrée sur les jeux annotés (dev, validation, test), en mode hors ligne ou LLM.

    python -m reqpilot.evaluate --mode offline
    python -m reqpilot.evaluate --mode llm        # demande GROQ_API_KEY, remplit llm_cache/
    python -m reqpilot.evaluate --mode replay     # rejoue llm_cache/ sans clé

Mesures :
- défauts d'exigence : précision, rappel et F1 par type et au total (micro) ;
- conflits et doublons : précision et rappel sur les paires annotées ;
- anomalies : bonne exigence en 1re position, précision et rappel des liens, doublons, et surtout
  le rappel « sécurité » : une anomalie dangereuse non signalée est l'erreur la plus grave.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .consistency import pairs_from_findings
from .pipeline import analyze, load_project
from .rules import DEFECT_RULES

ROOT = Path(__file__).resolve().parents[2]


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": p, "recall": r, "f1": f, "tp": tp, "fp": fp, "fn": fn}


def evaluate_split(split: str, mode: str, data_dir: Path) -> dict:
    project = load_project(data_dir / f"novadrive_{split}.json")
    gold = json.loads((data_dir / f"annotations_{split}.json").read_text(encoding="utf-8"))
    t0 = time.time()
    analysis = analyze(project, mode=mode)
    elapsed = time.time() - t0

    per_type = {t: [0, 0, 0] for t in DEFECT_RULES}
    errors = []
    for review in analysis.reviews:
        got = {f.rule for f in review.findings if f.rule in DEFECT_RULES}
        exp = set(gold["requirements"][review.requirement_id])
        for t in DEFECT_RULES:
            per_type[t][0] += (t in got and t in exp)
            per_type[t][1] += (t in got and t not in exp)
            per_type[t][2] += (t not in got and t in exp)
        if got != exp:
            errors.append({"id": review.requirement_id, "missed": sorted(exp - got), "extra": sorted(got - exp)})
    total = [sum(v[i] for v in per_type.values()) for i in range(3)]

    pair_scores = {}
    for rule, key in (("CONFLICT", "conflicts"), ("DUPLICATE", "duplicates")):
        pred = pairs_from_findings(analysis.consistency, rule)
        g = {tuple(p) for p in gold[key]}
        pair_scores[key] = _prf(len(pred & g), len(pred - g), len(g - pred))

    gi = gold["issues"]
    top1 = link_tp = link_fp = link_fn = 0
    dup_tp = dup_fp = dup_fn = 0
    s_tp = s_fp = s_fn = 0
    issue_errors = []
    for t in analysis.triage:
        g = gi[t.issue_id]
        gl, pl = set(g["linked"]), set(t.linked_requirements)
        ranked = [r for r, _ in t.candidates]
        first = t.linked_requirements[0] if t.linked_requirements else (ranked[0] if ranked else None)
        top1 += first in gl
        link_tp += len(gl & pl)
        link_fp += len(pl - gl)
        link_fn += len(gl - pl)
        if g["duplicate_of"] or t.duplicate_of:
            if t.duplicate_of == g["duplicate_of"]:
                dup_tp += 1
            else:
                dup_fp += bool(t.duplicate_of)
                dup_fn += bool(g["duplicate_of"])
        s_tp += t.safety_relevant and g["safety_relevant"]
        s_fp += t.safety_relevant and not g["safety_relevant"]
        s_fn += (not t.safety_relevant) and g["safety_relevant"]
        if first not in gl or (not t.safety_relevant and g["safety_relevant"]):
            issue_errors.append({"id": t.issue_id, "predicted": t.linked_requirements, "expected": sorted(gl),
                                 "safety_missed": (not t.safety_relevant) and g["safety_relevant"]})
    n = len(analysis.triage)
    return {
        "split": split, "mode": analysis.mode, "seconds": round(elapsed, 1), "llm_calls": analysis.llm_calls,
        "requirements": len(analysis.reviews), "issues": n,
        "defects": {"micro": _prf(*total), "per_type": {t: _prf(*v) for t, v in per_type.items()}},
        "pairs": pair_scores,
        "triage": {"top1_accuracy": top1 / n if n else 0.0, "links": _prf(link_tp, link_fp, link_fn),
                   "duplicates": _prf(dup_tp, dup_fp, dup_fn), "safety": _prf(s_tp, s_fp, s_fn),
                   "human_review": sum(t.human_review_required for t in analysis.triage)},
        "errors": {"requirements": errors, "issues": issue_errors},
    }


def to_markdown(results: list[dict]) -> str:
    def pct(x):
        return f"{100 * x:.0f} %"

    def recall(d: dict) -> str:  # « – » quand il n'y a rien à trouver dans ce jeu
        return pct(d["recall"]) if d["tp"] + d["fn"] else "–"

    lines = [f"# Évaluation ReqPilot – mode {results[0]['mode']}", "",
             "| Mesure | " + " | ".join(r["split"] for r in results) + " |",
             "|---|" + "---|" * len(results)]
    rows = [
        ("Exigences / anomalies", lambda r: f"{r['requirements']} / {r['issues']}"),
        ("Défauts : précision", lambda r: pct(r["defects"]["micro"]["precision"])),
        ("Défauts : rappel", lambda r: pct(r["defects"]["micro"]["recall"])),
        ("Défauts : F1", lambda r: pct(r["defects"]["micro"]["f1"])),
        ("Conflits : rappel", lambda r: recall(r["pairs"]["conflicts"])),
        ("Conflits : fausses alertes", lambda r: str(r["pairs"]["conflicts"]["fp"])),
        ("Doublons d'exigences : rappel", lambda r: recall(r["pairs"]["duplicates"])),
        ("Anomalie → bonne exigence en tête", lambda r: pct(r["triage"]["top1_accuracy"])),
        ("Liens anomalie-exigence : F1", lambda r: pct(r["triage"]["links"]["f1"])),
        ("Doublons d'anomalies : rappel", lambda r: pct(r["triage"]["duplicates"]["recall"])),
        ("Doublons d'anomalies : fausses alertes", lambda r: str(r["triage"]["duplicates"]["fp"])),
        ("**Sécurité : rappel**", lambda r: f"**{pct(r['triage']['safety']['recall'])}**"),
        ("Sécurité : précision", lambda r: pct(r["triage"]["safety"]["precision"])),
        ("Anomalies envoyées en revue humaine", lambda r: f"{r['triage']['human_review']} / {r['issues']}"),
        ("Appels LLM / durée", lambda r: f"{r['llm_calls']} / {r['seconds']} s"),
    ]
    for label, fn in rows:
        lines.append(f"| {label} | " + " | ".join(fn(r) for r in results) + " |")
    lines += ["", "## Détail par type de défaut", "", "| Type | " + " | ".join(f"{r['split']} (P / R)" for r in results) + " |",
              "|---|" + "---|" * len(results)]
    for t in DEFECT_RULES:
        cells = []
        for r in results:
            d = r["defects"]["per_type"][t]
            n = d["tp"] + d["fn"]
            cells.append("–" if n + d["fp"] == 0 else f"{pct(d['precision'])} / {pct(d['recall'])} ({n} annotés)")
        lines.append(f"| {t} | " + " | ".join(cells) + " |")
    for r in results:
        lines += ["", f"## Erreurs – {r['split']}", ""]
        for e in r["errors"]["requirements"]:
            lines.append(f"- {e['id']} : manqué {e['missed'] or '–'}, en trop {e['extra'] or '–'}")
        for e in r["errors"]["issues"]:
            warn = " **(sécurité non signalée)**" if e["safety_missed"] else ""
            lines.append(f"- {e['id']} : prédit {e['predicted']}, attendu {e['expected']}{warn}")
        if not r["errors"]["requirements"] and not r["errors"]["issues"]:
            lines.append("- aucune")
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="Évaluer ReqPilot sur les jeux annotés")
    p.add_argument("--mode", choices=["offline", "llm", "replay"], default="offline")
    p.add_argument("--data", default=str(ROOT / "data"))
    p.add_argument("--out", default=str(ROOT / "eval" / "results"))
    a = p.parse_args(argv)
    results = [evaluate_split(s, a.mode, Path(a.data)) for s in ("dev", "validation", "test")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"results_{a.mode}.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    md = to_markdown(results)
    (out / f"report_{a.mode}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
