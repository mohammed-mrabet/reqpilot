"""Ligne de commande.

    reqpilot check "The AEB system shall brake quickly."     # une exigence
    reqpilot analyze data/novadrive_dev.json --json out.json  # un projet (JSON ou ReqIF)
    reqpilot export data/novadrive_dev.json out.reqif         # ReqIF avec les défauts trouvés
"""

from __future__ import annotations

import argparse
import json
import sys

from .agents import review_requirement
from .llm import get_llm
from .models import Requirement, Severity
from .pipeline import analyze, load_project
from .reqif import write_reqif


def _print_review(review) -> None:
    print(f"Structure EARS : {review.ears_pattern}  (mode {review.mode})")
    bad = [f for f in review.findings if f.severity != Severity.INFO]
    if not bad:
        print("Aucun défaut.")
    for f in review.findings:
        print(f"  [{f.rule}] {f.message}")
    if review.rewrite:
        print(f"Reformulation : {review.rewrite}")
    for q in review.missing_information:
        print(f"  ? {q}")
    for t in review.test_cases:
        print(f"  test : {t}")
    for n in review.critic_notes:
        print(f"  critique : {n}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="reqpilot", description="Revue d'exigences ADAS et tri d'anomalies")
    p.add_argument("--mode", choices=["auto", "offline", "llm", "replay"], default="auto")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="analyser une exigence")
    c.add_argument("text")
    c.add_argument("--feature", default="")
    c.add_argument("--asil", default="QM")
    a = sub.add_parser("analyze", help="analyser un projet JSON, ReqIF ou CSV")
    a.add_argument("project")
    a.add_argument("--issues", help="anomalies en CSV (export Jira…)")
    a.add_argument("--json", help="écrire le résultat complet en JSON")
    e = sub.add_parser("export", help="exporter le projet en ReqIF avec les défauts trouvés")
    e.add_argument("project")
    e.add_argument("out")
    e.add_argument("--issues", help="anomalies en CSV (export Jira…)")
    args = p.parse_args(argv)

    if args.cmd == "check":
        req = Requirement(id="REQ", text=args.text, feature=args.feature, asil=args.asil)
        _print_review(review_requirement(req, get_llm(args.mode)))
        return 0
    analysis = analyze(load_project(args.project, args.issues), mode=args.mode)
    if args.cmd == "analyze":
        print(json.dumps(analysis.summary(), indent=2, ensure_ascii=False))
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(analysis.to_json(), f, indent=2, ensure_ascii=False)
        return 0
    findings = {r.id: [f.rule for f in analysis.findings_for(r.id) if f.severity != Severity.INFO]
                for r in analysis.project.requirements}
    print(write_reqif(analysis.project, args.out, findings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
