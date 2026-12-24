"""Runs published AI-written solutions and keeps those that pass the public tests.

  python -m risk.dataset [solutions per model and problem]
"""
import collections, gzip, json, sys, time, zipfile
from multiprocessing import get_context
from pathlib import Path
from .sandbox import executable_lines, run, same
from .tasks import load

DATA = Path("data")
MODELS = ["chatgpt", "starcoder", "codegen-16b", "codegen-6b", "vicuna-13b", "santacoder", "codegen2-7b", "incoder-6b"]


def check(task, code):
    """None if the code fails a public test, otherwise everything the later steps need."""
    r = run(code, task["entry"], task["public"], seconds=6, expected=task["public_expected"])
    if len(r.get("out", ())) < len(task["public"]) or not all(same(a, b) for a, b in zip(r["out"], task["public_expected"])):
        return None
    try:
        possible = executable_lines(code)
    except (SyntaxError, ValueError, RecursionError):
        return None
    ran = set(run(code, task["entry"], task["public"], trace=True, seconds=15)["lines"])
    strict = run(code, task["entry"], task["strict"], seconds=25)["out"]
    return {
        "failed": [i for i, (a, b) in enumerate(zip(strict, task["strict_expected"])) if not same(a, b)],
        "timeouts": strict.count("timeout"),
        "strict": [s if isinstance(s, str) else s[0] for s in strict],
        "probes": run(code, task["entry"], task["probes"], seconds=15)["out"],
        "lines": len(possible), "unrun": len(possible - ran),
    }


def work(job):
    task, programs = job
    cache, rows = {}, []
    for model, sample, code in programs:
        if code not in cache:
            cache[code] = check(task, code)
        if cache[code] is not None:
            rows.append({"task": task["id"], "model": model, "sample": sample, "code": code, **cache[code]})
    return rows


def main(per_task=40):
    tasks = load(DATA / "HumanEvalPlus.jsonl.gz")
    tasks = [t for t in tasks if len(t["strict"]) >= 20]
    programs, tried, seen = collections.defaultdict(list), collections.Counter(), set()
    wanted = {t["id"] for t in tasks}
    for model in MODELS:
        with zipfile.ZipFile(DATA / f"{model}_temp_0.8.zip") as z:
            for name in z.namelist():
                if name.endswith(".py"):
                    folder, file = name.split("/")[-2:]
                    key = model, folder, file  # one archive holds the same solutions twice
                    if int(file[:-3]) < per_task and key not in seen and folder.replace("_", "/") in wanted:
                        seen.add(key)
                        programs[folder.replace("_", "/")].append((model, int(file[:-3]), z.read(name).decode("utf-8", "replace")))
                        tried[model] += 1
    start, kept, wrong = time.time(), collections.Counter(), collections.Counter()
    with get_context("fork").Pool() as pool, gzip.open(DATA / "runs.jsonl.gz", "wt") as out:
        jobs = [(t, sorted(programs[t["id"]])) for t in tasks]
        for done, rows in enumerate(pool.imap_unordered(work, jobs), 1):
            for r in rows:
                out.write(json.dumps(r) + "\n")
                kept[r["model"]] += 1
                wrong[r["model"]] += bool(r["failed"])
            if done % 20 == 0:
                print(done, "problems,", sum(kept.values()), "programs,", round(time.time() - start), "s", flush=True)
    for m in MODELS:
        print(f"{m:12} tried {tried[m]:5} passed public {kept[m]:5} of which wrong {wrong[m] / max(kept[m], 1):.1%}")
    Path("results").mkdir(exist_ok=True)
    json.dump({"tried": tried, "passed_public": kept, "wrong": wrong}, open("results/dataset.json", "w"), indent=2)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
