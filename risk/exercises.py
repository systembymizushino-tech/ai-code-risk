"""The experiments behind ANSWERS.md: python -m risk.exercises"""
import json
import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import KFold
from .features import CODE, PEERS, PROBES, SETS, TESTS
from .train import MODELS, out_of_fold, table


def paired_interval(d, a, b, rounds=1000):
    """95% interval of the change in average precision from a to b, resampling whole problems."""
    rng, where, y = np.random.default_rng(0), [g.index.to_numpy() for _, g in d.groupby("task")], d.wrong.to_numpy()
    gains = []
    for _ in range(rounds):
        i = np.concatenate([where[j] for j in rng.integers(0, len(where), len(where))])
        gains.append(average_precision_score(y[i], b[i]) - average_precision_score(y[i], a[i]))
    return [round(float(x), 3) for x in np.quantile(gains, [0.025, 0.975])]


def main():
    d, out = table().reset_index(drop=True), {}
    # Feature of our own: is the solution shorter than the other solutions to the same problem by the same AI model?
    d["relative_length"] = d.code_lines / d.groupby(["task", "model"]).code_lines.transform("median").clip(lower=1)
    everything, score = SETS["everything"], lambda s: {"auc": round(roc_auc_score(d.wrong, s), 3),
                                                       "average_precision": round(average_precision_score(d.wrong, s), 3)}
    for kind, make in MODELS.items():
        base = out_of_fold(d, everything, make)
        out[f"{kind}: all features"] = score(base)
        for name, group in {"code shape": CODE, "untested lines": TESTS, "errors and slowness": PROBES, "disagreement": PEERS}.items():
            s = out_of_fold(d, [c for c in everything if c not in group], make)
            out[f"{kind}: without {name}"] = score(s) | {"change_95": paired_interval(d, base, s)}
        s = out_of_fold(d, everything + ["relative_length"], make)
        out[f"{kind}: plus relative length"] = score(s) | {"change_95": paired_interval(d, base, s)}
        s = np.zeros(len(d))
        for fit, test in KFold(5, shuffle=True, random_state=0).split(d):
            s[test] = make().fit(d.iloc[fit][everything], d.wrong.iloc[fit]).predict_proba(d.iloc[test][everything])[:, 1]
        out[f"{kind}: random split (unfair)"] = score(s)
    json.dump(out, open("results/exercises.json", "w"), indent=2)
    for k, v in out.items():
        print(k.ljust(38), v)


if __name__ == "__main__":
    main()
