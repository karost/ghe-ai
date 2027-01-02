"""Do accepted patches really fix things? GHE versus a plain retry loop.
WARNING: runs model-written Python. A subprocess is NOT a sandbox, so use a
throwaway container or VM with no secrets and no network access to clients.
  python3 recover.py --model <name> --allow-code [--trials 20]
  python3 recover.py --selftest"""
import argparse, json, re, subprocess, sys, tempfile
from llm_planner import SCENARIOS, attempt, parse, call_llm
from ghe_patch import apply_patch, ready, Plan, DONE
from executor import SKILLS
from dataclasses import replace

CASES = [  # (name, buggy code, visible test, hidden test)
    ("discount", "def f(price, pct):\n    return price - pct\n",
     "assert f(200, 10) == 180", "assert f(50, 50) == 25"),
    ("page count", "def f(items, size):\n    return items // size\n",
     "assert f(11, 5) == 3", "assert f(10, 5) == 2\nassert f(0, 5) == 0"),
]


def check(code, test):
    """Return None on success, else the last part of the error."""
    with tempfile.TemporaryDirectory() as d:
        try:
            r = subprocess.run([sys.executable, "-I", "-c", code + "\n" + test],
                               cwd=d, env={}, capture_output=True, text=True,
                               timeout=5)
        except subprocess.TimeoutExpired:
            return "timeout"
    return None if r.returncode == 0 else f"Test:\n{test}\n{r.stderr[-500:]}"


def write_code(ask, code, error):
    reply = ask([{"role": "user", "content":
                  f"Fix this Python function. Return only code.\n{code}\n"
                  f"Test error:\n{error}"}])
    block = re.search(r"```(?:python)?\s*\n(.*?)```", reply, re.S)
    return (block.group(1) if block else reply).strip()


def ghe(ask, code, visible):
    plan, cause = SCENARIOS["test failed"]
    error, replies = check(code, visible), []
    def recording(messages):
        replies.append(ask(messages))
        return replies[-1]
    graph = [{"id": t.id, "skill": t.skill, "status": t.status,
              "deps": sorted(t.deps)} for t in plan.tasks.values()]
    user = f"Failed task: {cause}\nError: {error}\nGraph: {json.dumps(graph)}"
    if attempt(recording, user, plan, cause)[1] != "accepted":
        return code, False, 0
    plan = apply_patch(plan, parse(replies[-1], plan.version, cause), SKILLS,
                       risky={"deploy"})
    edits = 0
    while batch := ready(plan):
        task = plan.tasks[batch[0]]
        if task.skill == "edit":
            if edits == 2:
                return code, False, edits
            code, edits = write_code(ask, code, error), edits + 1
        elif task.skill == "test" and check(code, visible):
            return code, False, edits
        plan = Plan(plan.version, {**plan.tasks,
                                   task.id: replace(task, status=DONE)})
    deploy = plan.tasks["deploy"].status == DONE  # simulated, nothing is deployed
    return code, deploy, edits


def plain_loop(ask, code, visible, budget):
    error = check(code, visible)
    for _ in range(budget):
        code = write_code(ask, code, error)
        error = check(code, visible)
        if error is None:
            return code, True
    return code, False


def evaluate(ask, trials):
    totals = {m: [0, 0, 0] for m in ("ghe", "plain")}  # passed, hidden, calls
    calls = [0]
    def counted(messages):
        calls[0] += 1
        return ask(messages)
    for _ in range(trials):
        for _, buggy, visible, hidden in CASES:
            start = calls[0]
            code, ok, edits = ghe(counted, buggy, visible)
            totals["ghe"][2] += calls[0] - start
            start = calls[0]
            base, base_ok = plain_loop(counted, buggy, visible, max(edits, 1))
            totals["plain"][2] += calls[0] - start
            for m, c, passed in (("ghe", code, ok), ("plain", base, base_ok)):
                totals[m][0] += passed
                totals[m][1] += passed and check(c, hidden) is None
    n = trials * len(CASES)
    for m, (passed, real, used) in totals.items():
        print(f"{m:6} visible {passed}/{n}  hidden {real}/{n}  model calls {used}")


def fake(answers):
    patch = json.dumps({"add": [
        {"id": "fix2", "skill": "edit", "deps": ["fix"]},
        {"id": "test2", "skill": "test", "deps": ["fix2"]}],
        "rewire": {"deploy": ["test2"]}})
    def ask(messages):
        text = messages[-1]["content"]
        if not text.startswith("Fix this"):
            return patch
        return answers["discount" if "price" in text else "pages"]
    return ask


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--model")
    a.add_argument("--url", default="http://localhost:11434/v1/chat/completions")
    a.add_argument("--trials", type=int, default=20)
    a.add_argument("--allow-code", action="store_true")
    a.add_argument("--selftest", action="store_true")
    args = a.parse_args()
    if args.selftest:
        print("correct fixes:")
        evaluate(fake({"discount": "def f(p, c):\n    return p - p * c // 100",
                       "pages": "def f(i, s):\n    return (i + s - 1) // s"}), 1)
        print("fixes that game the visible test:")
        evaluate(fake({"discount": "def f(p, c):\n    return 180",
                       "pages": "def f(i, s):\n    return 3"}), 1)
    elif args.model and args.allow_code:
        evaluate(lambda m: call_llm(args.url, args.model, m), args.trials)
    else:
        a.error("use --selftest, or --model with --allow-code")