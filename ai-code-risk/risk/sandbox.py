"""Runs untrusted Python functions in a throwaway process with no network, little memory and strict time limits.

Good enough for code written by a model that is trying to help. It is not a defence against a determined attacker;
for that, run the whole tool in a virtual machine.
"""
import ast, hashlib, json, os, pickle, resource, select, signal, sys, time

INPUT_SECONDS = 0.5
MEMORY_BYTES = 1 << 30


class _Timeout(BaseException):
    """Not an Exception, so "except Exception" in the program cannot swallow it."""


def _text(x, nudge=0.0, depth=0):
    """A stable text for a value. 1, 1.0 and True are equal in Python, so they get the same text."""
    if depth > 50:
        return "deep"
    if isinstance(x, (bool, int)):
        return str(int(x)) if abs(int(x)) < 10**15 else hex(int(x))
    if isinstance(x, float):
        if x != x or x in (float("inf"), float("-inf")):
            return repr(x)
        if x == int(x) and abs(x) < 10**15:
            return str(int(x))
        y = float("%.6g" % (x * (1 + nudge)))
        return str(int(y)) if y == int(y) and abs(y) < 10**15 else repr(y)
    if isinstance(x, complex):
        return f"c({_text(x.real, nudge)},{_text(x.imag, nudge)})"
    if isinstance(x, (list, tuple)):
        body = ",".join(_text(i, nudge, depth + 1) for i in x)
        return f"[{body}]" if isinstance(x, list) else f"({body})"
    if isinstance(x, (set, frozenset)):
        return "{" + ",".join(sorted(_text(i, nudge, depth + 1) for i in x)) + "}"
    if isinstance(x, dict):
        return "d{" + ",".join(sorted(_text(k, nudge, depth + 1) + ":" + _text(v, nudge, depth + 1) for k, v in x.items())) + "}"
    if x is None or isinstance(x, (str, bytes)):
        return repr(x)
    return "object:" + type(x).__name__


def fingerprint(x):
    """Two short hashes, rounded slightly differently, so a tiny floating-point difference cannot change both."""
    return [hashlib.md5(_text(x, n).encode("utf-8", "replace")).hexdigest()[:8] for n in (0.0, 3e-7)]


def same(a, b):
    """Compares two outcomes. An error or timeout only equals the same kind of outcome."""
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return a[0] == b[0] or a[1] == b[1]


def _child(code, entry, inputs, trace, expected, pipe):
    os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    os.chdir("/tmp")
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    root = os.geteuid() == 0
    try:  # a new, empty network; some systems do not allow this
        os.unshare(os.CLONE_NEWNET if root else os.CLONE_NEWNET | os.CLONE_NEWUSER)
    except (AttributeError, OSError):
        pass
    if root:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))

    def alarm(*_):
        raise _Timeout()

    signal.signal(signal.SIGALRM, alarm)
    out, lines, slow = [], set(), 0
    try:
        signal.setitimer(signal.ITIMER_REAL, 1.5)
        compiled = compile(code, "<program>", "exec")
        space = {"__name__": "program"}
        exec(compiled, space)
        function = space[entry]
        signal.setitimer(signal.ITIMER_REAL, 0)
    except BaseException as e:
        signal.setitimer(signal.ITIMER_REAL, 0)
        os.write(pipe, json.dumps({"load_error": type(e).__name__}).encode())
        os._exit(0)

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != "<program>":
            return None
        if event == "line":
            lines.add(frame.f_lineno)
        return tracer

    times = []
    for i, blob in enumerate(inputs):
        if slow >= 2:
            out.append("timeout")
            times.append(INPUT_SECONDS)
            continue
        args = pickle.loads(blob)
        start = time.perf_counter()
        try:
            signal.setitimer(signal.ITIMER_REAL, INPUT_SECONDS)
            if trace:
                sys.settrace(tracer)
            value = function(*args)
            sys.settrace(None)
            result = fingerprint(value)
            signal.setitimer(signal.ITIMER_REAL, 0)
        except _Timeout:
            sys.settrace(None)
            result, slow = "timeout", slow + 1
        except BaseException as e:
            sys.settrace(None)
            signal.setitimer(signal.ITIMER_REAL, 0)
            result = "error"
        out.append(result)
        times.append(time.perf_counter() - start)
        if expected is not None and not same(result, expected[i]):
            break
    data = json.dumps({"out": out, "lines": sorted(lines), "times": times}).encode()
    while data:
        data = data[os.write(pipe, data):]
    os._exit(0)


def run(code, entry, inputs, trace=False, seconds=20, expected=None):
    """Calls entry on each pickled argument list. Returns {"out": [...]} or {"load_error": name}.

    With expected outcomes it stops at the first difference, which saves time when any failure is enough.
    """
    read, write = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read)
            _child(code, entry, inputs, trace, expected, write)
        finally:
            os._exit(1)
    os.close(write)
    chunks, deadline = [], time.monotonic() + seconds
    while True:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([read], [], [], left)[0]:
            break
        block = os.read(read, 1 << 16)
        if not block:
            break
        chunks.append(block)
    os.close(read)
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    os.waitpid(pid, 0)
    try:
        return json.loads(b"".join(chunks))
    except ValueError:
        return {"out": ["timeout"] * len(inputs), "lines": [], "times": [INPUT_SECONDS] * len(inputs)}


def executable_lines(code):
    """Line numbers that can run inside functions, without docstrings and "def" lines."""
    found, stack = set(), [compile(code, "<program>", "exec")]
    while stack:
        c = stack.pop()
        if c.co_name != "<module>":
            found |= {line for *_, line in c.co_lines() if line and line != c.co_firstlineno}
        stack += [k for k in c.co_consts if hasattr(k, "co_code")]
    return found
