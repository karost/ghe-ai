"""Ask a local LLM for graph patches and count how often they are accepted.
Uses an OpenAI-compatible endpoint (default: Ollama on this machine).
  python3 llm_planner.py --model <name> [--trials 20]
  python3 llm_planner.py --selftest        (canned replies, no model)"""
import argparse, json, re, urllib.request
from collections import Counter
from ghe_patch import (Task, Patch, Plan, PatchRejected, apply_patch,
                       PENDING, DONE, FAILED)
from executor import SKILLS

SYSTEM = """You repair a task graph after a failure. Reply with ONE JSON object only:
{"reason": str,
 "add": [{"id": str, "skill": str, "deps": [str]}],
 "cancel": [str],
 "rewire": {"existing_pending_task_id": [str]}}
Rules: skills are read, edit, test, deploy. New ids must be unused. Never change
done tasks. No pending task may depend on a failed or cancelled task. Every edit
before deploy must be followed by a test before deploy. Do not cancel deploy.
rewire is only for tasks already in the graph."""


def strings(x):
    if not isinstance(x, list) or not all(isinstance(i, str) for i in x):
        raise ValueError("expected a list of strings")
    return x


def parse(text, version, cause):
    """The harness, not the model, sets base_version and caused_by."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text).strip()
    d = json.loads(text)
    if not isinstance(d, dict) or set(d) - {"reason", "add", "cancel", "rewire"}:
        raise ValueError("wrong top-level shape")
    add = []
    for t in d.get("add", []):
        if not (isinstance(t, dict) and isinstance(t.get("id"), str)
                and isinstance(t.get("skill"), str)):
            raise ValueError("bad task")
        add.append(Task(t["id"], t["skill"], frozenset(strings(t.get("deps", [])))))
    rewire = d.get("rewire", {})
    if not isinstance(rewire, dict):
        raise ValueError("rewire must be an object")
    return Patch(version, cause, str(d.get("reason", "")), add=tuple(add),
                 cancel=tuple(strings(d.get("cancel", []))),
                 rewire={k: set(strings(v)) for k, v in rewire.items()})


def scenario(fix_status, test_status):
    return Plan(1, {t.id: t for t in (
        Task("read", "read", status=DONE),
        Task("fix", "edit", frozenset({"read"}), fix_status),
        Task("test", "test", frozenset({"fix"}), test_status),
        Task("deploy", "deploy", frozenset({"test"})),
    )})


SCENARIOS = {"fix failed": (scenario(FAILED, PENDING), "fix"),
             "test failed": (scenario(DONE, FAILED), "test")}


def call_llm(url, model, messages):
    body = {"model": model, "temperature": 0.2, "messages": messages}
    req = urllib.request.Request(url, json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def judge(reply, plan, cause):
    try:
        patch = parse(reply, plan.version, cause)
    except (ValueError, TypeError):
        return "invalid JSON or shape"
    try:
        apply_patch(plan, patch, SKILLS, risky={"deploy"})
    except PatchRejected as e:
        return f"rejected: {e}"
    return "accepted"


def attempt(ask, user, plan, cause):
    """Return (first result, final result) with at most one retry."""
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": user}]
    reply = ask(list(messages))
    first = judge(reply, plan, cause)
    if first == "accepted":
        return first, first
    messages += [{"role": "assistant", "content": reply},
                 {"role": "user", "content": f"Your patch failed: {first}. "
                  "The graph is unchanged. Send a complete corrected JSON object."}]
    return first, judge(ask(messages), plan, cause)


def measure(ask, trials):
    for name, (plan, cause) in SCENARIOS.items():
        graph = [{"id": t.id, "skill": t.skill, "status": t.status,
                  "deps": sorted(t.deps)} for t in plan.tasks.values()]
        user = f"Failed task: {cause}\nGraph: {json.dumps(graph)}"
        runs = [attempt(ask, user, plan, cause) for _ in range(trials)]
        before = sum(f == "accepted" for f, _ in runs)
        after = sum(f == "accepted" for _, f in runs)
        print(f"{name}: first try {before}/{trials}, after one retry {after}/{trials}")
        for label, i in (("first", 0), ("final", 1)):
            for result, n in Counter(r[i] for r in runs).most_common():
                if result != "accepted":
                    print(f"    {label} {n:3}  {result}")


def selftest():
    plan, cause = SCENARIOS["fix failed"]
    good = {"add": [{"id": "fix2", "skill": "edit", "deps": ["read"]}],
            "rewire": {"test": ["fix2"]}}
    cases = [("good", json.dumps(good)),
             ("fenced", "```json\n" + json.dumps(good) + "\n```"),
             ("prose", "Sure! I will retry."),
             ("bad type", '{"cancel": "test"}'),
             ("drop deploy", '{"cancel": ["test", "deploy"]}'),
             ("no rewire", json.dumps({"add": good["add"]}))]
    for name, reply in cases:
        print(f"{name:12} {judge(reply, plan, cause)}")

    # Retry path: a bad first reply, then a good one.
    replies = iter(["not json", json.dumps(good)])
    print("retry", attempt(lambda m: next(replies), "graph", plan, cause))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--model")
    a.add_argument("--url", default="http://localhost:11434/v1/chat/completions")
    a.add_argument("--trials", type=int, default=20)
    a.add_argument("--selftest", action="store_true")
    args = a.parse_args()
    if args.selftest:
        selftest()
    elif args.model:
        measure(lambda m: call_llm(args.url, args.model, m), args.trials)
    else:
        a.error("give --model or --selftest")