"""python -m risk problem.json solution1.py solution2.py ...

problem.json: {"entry": "function_name", "tests": [{"args": [1, 2], "expected": 3}]}
Exits with 1 if a solution fails a test or its risk is above --limit (default: never for risk).
"""
import argparse, json, sys
from pathlib import Path
from .score import check


def main():
    a = argparse.ArgumentParser(description="Estimate which solutions are wrong although they pass their tests.")
    a.add_argument("problem")
    a.add_argument("solutions", nargs="+")
    a.add_argument("--limit", type=float, default=1.1)
    a = a.parse_args()
    problem = json.loads(Path(a.problem).read_text(encoding="utf-8"))
    results = check([Path(s).read_text(encoding="utf-8") for s in a.solutions], problem["entry"], problem["tests"])
    for name, r in sorted(zip(a.solutions, results), key=lambda x: -x[1].get("risk", 2)):
        if r["status"] != "passes":
            print(f"{name}: {r['status']} ({r['detail']})")
            continue
        print(f"{name}: risk {r['risk']:.0%}, behaves like {r['behaves_like']} of {r['peers']} others")
        if r["look_at"]:
            print(f"    check by hand: {r['look_at']}  ({r['look_at_disagreeing']} others give a different answer)")
        if r["lines_never_tested"]:
            print("    lines your tests never run:", ", ".join(map(str, r["lines_never_tested"])))
    sys.exit(any(r["status"] != "passes" or r["risk"] > a.limit for r in results))


main()
