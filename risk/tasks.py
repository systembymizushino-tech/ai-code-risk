"""The HumanEval+ problems, with their few public tests, their many strict tests, and our own probe inputs."""
import copy, gzip, json, pickle, random
from .sandbox import run

SKIP = {"HumanEval/32"}  # many answers are correct, so comparing outputs does not work
PROBES = 40


def mutate(x, rng):
    """A small random change that keeps the type."""
    if isinstance(x, bool):
        return not x
    if isinstance(x, int):
        return rng.choice([x + 1, x - 1, -x, 0, 1, x * 2, x + rng.randint(-10, 10)])
    if isinstance(x, float):
        return rng.choice([x + 1.0, -x, 0.0, x * 2, x / 3, x + rng.uniform(-5, 5)])
    if isinstance(x, str):
        i = rng.randint(0, len(x))
        letters = x + "aZ 0,."
        return rng.choice([x[:i] + rng.choice(letters) + x[i:], x[:i] + x[i + 1:], "", x + x, x[::-1], x.swapcase(), x[:i]])
    if isinstance(x, (list, tuple)):
        items = list(copy.deepcopy(x))
        kind = rng.randint(0, 5)
        if not items or kind == 0:
            items = []
        elif kind == 1:
            items.append(copy.deepcopy(rng.choice(items)))
        elif kind == 2:
            items.pop(rng.randrange(len(items)))
        elif kind == 3:
            rng.shuffle(items)
        else:
            i = rng.randrange(len(items))
            items[i] = mutate(items[i], rng)
        return type(x)(items)
    if isinstance(x, dict) and x:
        x = copy.deepcopy(x)
        k = rng.choice(list(x))
        if rng.random() < 0.3:
            del x[k]
        else:
            x[k] = mutate(x[k], rng)
        return x
    return x


def probes(inputs, seed, count=PROBES):
    """New inputs made only from the public ones. No knowledge of the right answers is used."""
    rng, seen, out = random.Random(seed), {repr(i) for i in inputs}, []
    for _ in range(count * 20):
        if len(out) == count:
            break
        args = list(copy.deepcopy(rng.choice(inputs)))
        for _ in range(rng.randint(1, 3)):
            if args:
                i = rng.randrange(len(args))
                args[i] = mutate(args[i], rng)
        if repr(args) not in seen and len(repr(args)) < 5000:
            seen.add(repr(args))
            out.append(args)
    return out


def load(path, strict_limit=500):
    """Each problem gets the outputs of its reference solution. Inputs the reference is slow on are dropped."""
    tasks = []
    with gzip.open(path, "rt") as f:
        for number, line in enumerate(f):
            t = json.loads(line)
            if t["task_id"] in SKIP:
                continue
            reference = t["prompt"] + t["canonical_solution"]
            strict = t["plus_input"]
            if len(strict) > strict_limit:
                strict = random.Random(number).sample(strict, strict_limit)
            task = {"id": t["task_id"], "entry": t["entry_point"], "prompt": t["prompt"], "reference": reference}
            for name, inputs in (("public", t["base_input"]), ("strict", strict)):
                blobs = [pickle.dumps(i) for i in inputs]
                r = run(reference, t["entry_point"], blobs, seconds=120)
                keep = [i for i, o in enumerate(r["out"]) if not isinstance(o, str) and r["times"][i] < 0.2]
                task[name] = [blobs[i] for i in keep]
                task[name + "_expected"] = [r["out"][i] for i in keep]
            task["probes"] = [pickle.dumps(i) for i in probes(t["base_input"], number)]
            tasks.append(task)
    return tasks
