"""Trains the risk model and tests it on problems it has never seen.

  python -m risk.train
Every prediction in the report is for a problem that the model was not trained on (5 folds, split by problem).
Uncertainty comes from resampling whole problems, because solutions to one problem are alike.
"""
import collections, gzip, json
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .features import SETS, features
from .sandbox import same
from .tasks import load

MODELS = {
    "logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)),
    "boosting": lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=40,
                                                       l2_regularization=1.0, random_state=0),
}


def table():
    tests = {t["id"]: len(t["public"]) for t in load("data/HumanEvalPlus.jsonl.gz", strict_limit=1)}
    groups = collections.defaultdict(list)
    with gzip.open("data/runs.jsonl.gz", "rt") as f:
        for line in f:
            r = json.loads(line)
            groups[r["task"], r["model"]].append(r)
    rows = []
    for (task, model), programs in sorted(groups.items()):
        programs.sort(key=lambda r: r["sample"])
        seen = set()
        for i, p in enumerate(programs):
            if p["code"] in seen:  # an exact copy counts as an agreeing peer, but is not scored twice
                continue
            seen.add(p["code"])
            others = [o["probes"] for j, o in enumerate(programs) if j != i]
            rows.append({"task": task, "model": model, "sample": p["sample"], "wrong": bool(p["failed"]),
                         "strict": tuple(p["strict"]), "only_slow": bool(p["failed"]) and len(p["failed"]) == p["timeouts"], **features(p, others, tests[task])})
    return pd.DataFrame(rows)


def out_of_fold(d, columns, make, only_new_models=False):
    score = np.zeros(len(d))
    for fit, test in GroupKFold(5, shuffle=True, random_state=0).split(d, groups=d.task):
        if not only_new_models:
            score[test] = make().fit(d.iloc[fit][columns], d.wrong.iloc[fit]).predict_proba(d.iloc[test][columns])[:, 1]
            continue
        for m in d.model.unique():  # neither the problem nor the AI model was seen in training
            a, b = fit[d.model.iloc[fit] != m], test[d.model.iloc[test] == m]
            if len(b):
                score[b] = make().fit(d.iloc[a][columns], d.wrong.iloc[a]).predict_proba(d.iloc[b][columns])[:, 1]
    return score


def within_problem(d, score):
    """Average AUC inside problems that have both right and wrong solutions."""
    values = [roc_auc_score(g.wrong, score[g.index]) for _, g in d.groupby("task") if g.wrong.nunique() == 2]
    return float(np.mean(values)), len(values)


def measure(d, score, probability=True):
    y = d.wrong.to_numpy()
    keep = score <= np.quantile(score, 0.8)
    out = {"auc": roc_auc_score(y, score), "average_precision": average_precision_score(y, score),
           "within_problem_auc": within_problem(d, score)[0], "wrong_after_dropping_riskiest_fifth": y[keep].mean()}
    if probability:
        out["brier"] = brier_score_loss(y, score)
    return out


def intervals(d, scores, rounds=1000):
    """95% intervals of AUC and average precision, and of their difference from the disagreement score."""
    rng, where = np.random.default_rng(0), [g.index.to_numpy() for _, g in d.groupby("task")]
    kinds = {"auc": roc_auc_score, "average_precision": average_precision_score}
    y, values = d.wrong.to_numpy(), {(k, m): [] for k in scores for m in kinds}
    for _ in range(rounds):
        i = np.concatenate([where[j] for j in rng.integers(0, len(where), len(where))])
        for k, s in scores.items():
            for m, f in kinds.items():
                values[k, m].append(f(y[i], s[i]))
    q = lambda v: [round(float(x), 3) for x in np.quantile(v, [0.025, 0.975])]
    out = collections.defaultdict(dict)
    for (k, m), v in values.items():
        out[k][m + "_95"] = q(v)
        out[k][m + "_gain_95"] = q(np.array(v) - np.array(values["disagreement alone", m]))
    return out


def shared_mistakes(d):
    """How often do wrong solutions look safe because their peers make the same mistake?"""
    wrong = d[d.wrong & (d.peers >= 5)]
    same_answer = different = 0
    for _, g in d[d.wrong].groupby("task"):
        by_model = [list(x.strict)[:20] for _, x in g.groupby("model")]
        for i in range(len(by_model)):
            for j in range(i):
                for a in by_model[i]:
                    for b in by_model[j]:
                        bad = a == b
                        same_answer += bad
                        different += not bad
    return {"wrong_solutions_with_5_peers": len(wrong), "no_peer_disagrees": float((wrong.differ_any == 0).mean()),
            "most_peers_agree": float((wrong.group_share >= 0.5).mean()),
            "wrong_pairs_from_different_models_with_identical_behaviour": same_answer / max(same_answer + different, 1)}


def main():
    d = table().reset_index(drop=True)
    scores = {"disagreement alone": d.differ_mean.to_numpy()}
    report = {"solutions": len(d), "problems": int(d.task.nunique()), "wrong_share": float(d.wrong.mean()), "results": {}}
    report["results"]["disagreement alone"] = measure(d, scores["disagreement alone"], probability=False)
    for kind, make in MODELS.items():
        for name, columns in SETS.items():
            key = f"{kind}: {name}"
            scores[key] = out_of_fold(d, columns, make)
            report["results"][key] = measure(d, scores[key])
    for kind, make in MODELS.items():
        key = f"{kind}: everything, new AI model"
        scores[key] = out_of_fold(d, SETS["everything"], make, only_new_models=True)
        report["results"][key] = measure(d, scores[key])
    for k, v in intervals(d, scores).items():
        report["results"][k].update(v)
    report["always_the_average_brier"] = float(d.wrong.mean() * (1 - d.wrong.mean()))
    report["problems_with_right_and_wrong"] = within_problem(d, scores["disagreement alone"])[1]
    report["wrong_only_because_too_slow"] = float(d.only_slow[d.wrong].mean())
    report["shared_mistakes"] = shared_mistakes(d)
    fast = d[~(d.only_slow & d.wrong)].reset_index(drop=True)
    report["without_the_too_slow"] = {
        "disagreement alone": measure(fast, fast.differ_mean.to_numpy(), probability=False),
        "logistic: everything": measure(fast, out_of_fold(fast, SETS["everything"], MODELS["logistic"]))}
    s = scores["logistic: everything"]
    bins = np.digitize(s, [0.05, 0.1, 0.2, 0.4])
    report["calibration"] = [{"predicted": float(s[bins == b].mean()), "actual": float(d.wrong[bins == b].mean()),
                              "solutions": int((bins == b).sum())} for b in range(5) if (bins == b).any()]
    Path("results").mkdir(exist_ok=True)
    json.dump(report, open("results/report.json", "w"), indent=2)
    # The app uses the logistic model, saved as plain numbers instead of a pickle, which could run code.
    columns = SETS["everything"]
    scaler, model = (step for _, step in MODELS["logistic"]().fit(d[columns], d.wrong).steps)
    json.dump({"features": columns, "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
               "weights": model.coef_[0].tolist(), "bias": float(model.intercept_[0])}, open("risk/model.json", "w"), indent=1)
    show = pd.DataFrame(report["results"]).T
    print(show.to_string(float_format=lambda x: f"{x:.3f}"))
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=1))


if __name__ == "__main__":
    main()
