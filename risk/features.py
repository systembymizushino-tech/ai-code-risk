"""Turns a program into numbers. Nothing here uses the strict tests or the reference solution."""
import ast, collections
from .sandbox import same

CODE = ["code_lines", "branches", "loops", "depth", "calls", "constants", "returns", "comparisons", "indexing", "imports", "has_try"]
TESTS = ["public_tests", "unrun_lines", "unrun_share"]
PROBES = ["probe_errors", "probe_timeouts"]
PEERS = ["peers", "differ_mean", "differ_any", "differ_max", "group_share", "groups"]
SETS = {"code": CODE, "code + tests": CODE + TESTS, "disagreement": PEERS, "everything": CODE + TESTS + PROBES + PEERS}


def code_features(code):
    tree = ast.parse(code)
    count = collections.Counter(type(n).__name__ for n in ast.walk(tree))

    def depth(node, d=0):
        inside = d + isinstance(node, (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.ListComp, ast.GeneratorExp))
        return max([inside] + [depth(c, inside) for c in ast.iter_child_nodes(node)])

    return {
        "branches": count["If"] + count["IfExp"] + count["BoolOp"], "loops": count["For"] + count["While"] + count["comprehension"],
        "depth": depth(tree), "calls": count["Call"], "constants": count["Constant"], "returns": count["Return"],
        "comparisons": count["Compare"], "indexing": count["Subscript"],
        "imports": count["Import"] + count["ImportFrom"], "has_try": count["Try"],
    }


def peer_features(mine, others):
    """How often other solutions to the same problem behave differently on the probe inputs."""
    if not others or not mine:
        return dict.fromkeys(PEERS, 0) | {"peers": len(others)}
    rates = [sum(not same(a, b) for a, b in zip(mine, o)) / len(mine) for o in others]
    by_input = [sum(not same(a, o[i]) for o in others) / len(others) for i, a in enumerate(mine)]
    kinds = {tuple(x if isinstance(x, str) else x[0] for x in o) for o in others + [mine]}
    return {"peers": len(others), "differ_mean": sum(rates) / len(rates), "differ_any": sum(r > 0 for r in rates) / len(rates),
            "differ_max": max(by_input), "group_share": sum(r == 0 for r in rates) / len(rates), "groups": len(kinds)}


def features(program, others, public_tests):
    """program and others hold "probes", and program also "code", "lines" and "unrun"."""
    p = program["probes"]
    return code_features(program["code"]) | {
        "code_lines": program["lines"], "public_tests": public_tests, "unrun_lines": program["unrun"],
        "unrun_share": program["unrun"] / max(program["lines"], 1),
        "probe_errors": p.count("error") / max(len(p), 1), "probe_timeouts": p.count("timeout") / max(len(p), 1),
    } | peer_features(p, others)
