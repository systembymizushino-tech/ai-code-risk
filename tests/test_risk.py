import json, os, pickle, random, time
import pytest
from risk.features import SETS, features
from risk.sandbox import executable_lines, fingerprint, run, same
from risk.score import MODEL, check
from risk.tasks import mutate, probes

blob = lambda *a: pickle.dumps(list(a))
out = lambda code, *a, **k: run(code, "f", [blob(*a)], **k).get("out")


def test_equal_values_have_equal_fingerprints():
    for a, b in [(1, 1.0), (True, 1), (0.1 + 0.2, 0.3), ({1, 2}, {2, 1}), ({"a": 1, "b": 2}, {"b": 2, "a": 1}), (2.5000005, 2.5000004999)]:
        assert same(fingerprint(a), fingerprint(b))
    for a, b in [(1, 2), ("1", 1), ([1], (1,)), (None, 0), (1.0, 1.001), ([], ()), ("error", 1)]:
        assert not same(fingerprint(a), fingerprint(b))


def test_sandbox_stops_bad_programs():
    assert out("def f(x):\n while True: pass", 1) == ["timeout"]
    assert out("def f(x):\n try:\n  while True: pass\n except Exception: return 1", 1) == ["timeout"]
    assert out("def f(x): return f(x)", 1) == ["error"]
    assert out("import os\ndef f(x): os._exit(0)", 1) == ["timeout"]
    out("import os\ndef f(x):\n open('/tmp/risk_test','w').write('x')", 1)
    assert not os.path.exists("/tmp/risk_test") or os.path.getsize("/tmp/risk_test") == 0
    assert "load_error" in run("x = (", "f", [])
    assert "load_error" in run("def g(): pass", "f", [])


@pytest.mark.skipif(os.geteuid() != 0, reason="these limits need root, as in the Docker image")
def test_sandbox_has_no_network_and_no_new_processes():
    assert out("import socket\ndef f(x):\n socket.create_connection(('1.1.1.1', 53), 1)", 1) == ["error"]
    assert out("import os\ndef f(x): return os.fork()", 1) == ["error"]
    assert out("import os\ndef f(x): os.kill(os.getppid(), 9)", 1) == ["error"]


def test_a_program_cannot_change_the_next_input():
    code = "def f(l):\n l.append(9)\n return len(l)"
    r = run(code, "f", [blob([1]), blob([1])])["out"]
    assert r[0] == r[1] == fingerprint(2)


def test_lines_that_the_tests_miss():
    code = "def f(x):\n    if x > 0:\n        return 1\n    return 2\n"
    ran = set(run(code, "f", [blob(1)], trace=True)["lines"])
    assert executable_lines(code) - ran == {4}


def test_probes_keep_types_and_are_new():
    r = random.Random(0)
    for x in (True, 3, 2.5, "abc", [1, 2], (1, 2), {"a": 1}, []):
        for _ in range(50):
            assert type(mutate(x, r)) is type(x)
    found = probes([[1, "a"], [2, "b"]], 0)
    assert found == probes([[1, "a"], [2, "b"]], 0) and len(found) == 40
    assert [1, "a"] not in found


def test_model_file_matches_the_features():
    p = {"code": "def f(x): return x", "lines": 1, "unrun": 0, "probes": [fingerprint(1)]}
    assert MODEL["features"] == SETS["everything"]
    assert set(MODEL["features"]) == set(features(p, [], 1)) == set(features(p, [[fingerprint(2)]], 1))


MEDIAN = ["def f(l):\n l = sorted(l)\n n = len(l)\n return l[n // 2] if n % 2 else (l[n // 2 - 1] + l[n // 2]) / 2"] * 4
WRONG = "def f(l):\n return sorted(l)[len(l) // 2]"
TESTS = [{"args": [[3, 1, 2]], "expected": 2}, {"args": [[5]], "expected": 5}]


def test_the_odd_one_out_is_riskiest():
    r = check(MEDIAN + [WRONG, "def f(l): return 0", "def f(l"], "f", TESTS)
    assert [x["status"] for x in r] == ["passes"] * 5 + ["fails a test", "does not load"]
    assert r[4]["risk"] > max(x["risk"] for x in r[:4])
    assert r[4]["behaves_like"] == 0 and r[4]["look_at"]


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("RISK_DB", str(tmp_path / "t.db"))
    from fastapi.testclient import TestClient
    from risk.app import app
    with TestClient(app) as c:
        assert c.post("/checks", json={"entry": "f()", "tests": TESTS, "solutions": [WRONG]}).status_code == 422
        assert c.get("/checks/none").status_code == 404
        i = c.post("/checks", json={"entry": "f", "tests": TESTS, "solutions": MEDIAN + [WRONG]}).json()["id"]
        for _ in range(100):
            r = c.get(f"/checks/{i}").json()
            if r["status"] in ("done", "failed"):
                break
            time.sleep(0.2)
        assert r["status"] == "done" and len(r["result"]) == 5
