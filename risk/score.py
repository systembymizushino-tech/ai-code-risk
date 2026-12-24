"""Checks a group of solutions to one problem and estimates the risk that each is wrong."""
import json, math, pickle
from pathlib import Path
from .features import features
from .sandbox import executable_lines, fingerprint, run, same
from .tasks import probes

MODEL = json.loads(Path(__file__).with_name("model.json").read_text())


def probability(row):
    z = MODEL["bias"] + sum(w * (row[f] - m) / s for f, w, m, s in
                            zip(MODEL["features"], MODEL["weights"], MODEL["mean"], MODEL["scale"]))
    return 1 / (1 + math.exp(-max(min(z, 50), -50)))


def check(solutions, entry, tests):
    """solutions: list of source codes. tests: list of {"args": [...], "expected": value}.

    Returns one dict per solution, in the same order."""
    if not tests:
        raise ValueError("Give at least one test")
    public = [t["args"] for t in tests]
    if not all(isinstance(a, list) for a in public):
        raise ValueError('"args" must be a list of arguments')
    expected = [fingerprint(t["expected"]) for t in tests]
    blobs, new = [pickle.dumps(a) for a in public], probes(public, 0)
    new_blobs = [pickle.dumps(a) for a in new]
    results, passed = [], {}
    for i, code in enumerate(solutions):
        r = run(code, entry, blobs, seconds=8)
        if "load_error" in r:
            results.append({"status": "does not load", "detail": r["load_error"]})
            continue
        bad = [n for n, (a, b) in enumerate(zip(r["out"], expected)) if not same(a, b)]
        if bad:
            results.append({"status": "fails a test", "detail": f"{entry}({', '.join(map(repr, public[bad[0]]))})"[:300]})
            continue
        possible = executable_lines(code)
        ran = set(run(code, entry, blobs, trace=True, seconds=15)["lines"])
        passed[i] = {"code": code, "lines": len(possible), "unrun": len(possible - ran),
                     "probes": run(code, entry, new_blobs, seconds=15)["out"], "never_ran": sorted(possible - ran)}
        results.append({"status": "passes"})
    for i, p in passed.items():
        others = [q["probes"] for j, q in passed.items() if j != i]
        row = features(p, others, len(tests))
        differ = [(sum(not same(a, o[n]) for o in others), n) for n, a in enumerate(p["probes"])]
        worst = max(differ, key=lambda x: (x[0], -x[1]), default=(0, 0))
        results[i] |= {
            "risk": round(probability(row), 3), "peers": len(others),
            "behaves_like": sum(all(same(a, b) for a, b in zip(p["probes"], o)) for o in others),
            "lines_never_tested": p["never_ran"],
            "slow_inputs": p["probes"].count("timeout"),
            "look_at": f"{entry}({', '.join(map(repr, new[worst[1]]))})"[:300] if worst[0] else None,
            "look_at_disagreeing": worst[0],
        }
    return results
