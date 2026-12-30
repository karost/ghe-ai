"""Dependent bugs: one graph node per function versus fixing the whole module.
Runs model-written code (see recover.py): use a throwaway container.
  python3 multistep.py --model <name> --allow-code [--trials 20]
  python3 multistep.py --selftest
This tests task decomposition with a fixed graph, NOT mid-run rewiring."""
import argparse
from dataclasses import replace
from ghe_patch import Task, Plan, ready, ancestors, DONE
from llm_planner import call_llm
from recover import check, write_code

# function name -> (buggy code, fixed code, dependencies, unit test)
CASES = {
 "invoice": ({
  "line": ("def line(p, q):\n    return p + q", "def line(p, q):\n    return p * q",
           [], "assert line(5, 3) == 15"),
  "subtotal": ("def subtotal(rows):\n    return sum(line(*r) for r in rows[1:])",
               "def subtotal(rows):\n    return sum(line(*r) for r in rows)",
               ["line"], "assert subtotal([(5, 3), (2, 2)]) == 19"),
  "total": ("def total(rows, tax):\n    return subtotal(rows) + tax",
            "def total(rows, tax):\n    return subtotal(rows) * (100 + tax) // 100",
            ["subtotal"], "assert total([(100, 2)], 7) == 214"),
 }, "assert total([(10, 10), (25, 4)], 10) == 220\nassert total([], 7) == 0"),
 "report": ({
  "clean": ("def clean(x):\n    return x", "def clean(x):\n    return x.strip().lower()",
            [], "assert clean(' A ') == 'a'"),
  "count": ("def count(xs):\n    return {clean(x): 1 for x in xs}",
            "def count(xs):\n    d = {}\n    for x in xs:\n        k = clean(x)\n"
            "        d[k] = d.get(k, 0) + 1\n    return d",
            ["clean"], "assert count(['a', 'A ']) == {'a': 2}"),
  "top": ("def top(xs):\n    return min(count(xs), key=count(xs).get)",
          "def top(xs):\n    d = count(xs)\n    return max(d, key=d.get)",
          ["count"], "assert top(['b', 'a', 'a']) == 'a'"),
 }, "assert top(['x', ' Y', 'y ', 'y', 'x']) == 'y'"),
}


def join(parts):
    return "\n\n".join(parts) + "\n"


def graph_fix(ask, funcs):
    """Fix one node at a time in dependency order, two attempts per node."""
    code = {n: f[0] for n, f in funcs.items()}
    plan = Plan(1, {n: Task(n, "edit", frozenset(f[2])) for n, f in funcs.items()})
    while batch := ready(plan):
        name = batch[0]
        test = funcs[name][3]
        deps = ancestors(plan.tasks, name)
        context = join(code[d] for d in funcs if d in deps)  # all dependencies
        error = check(context + code[name], test)
        for _ in range(2):
            if error is None:
                break
            prompt = (f"# Fix only {name}. Already correct:\n{context}"
                      f"# To fix:\n{code[name]}")
            code[name] = write_code(ask, prompt, error)
            error = check(context + code[name], test)
        if error:
            break
        plan = Plan(1, {**plan.tasks, name: replace(plan.tasks[name], status=DONE)})
    return join(code.values())


def plain_fix(ask, funcs):
    """Fix the whole module, with the same tests and the same maximum calls."""
    module = join(f[0] for f in funcs.values())
    tests = join(f[3] for f in funcs.values())
    error = check(module, tests)
    for _ in range(2 * len(funcs)):
        module = write_code(ask, module, error)
        error = check(module, tests)
        if error is None:
            break
    return module


def evaluate(ask, trials):
    for method, fix in (("graph", graph_fix), ("plain", plain_fix)):
        stats = {"calls": 0, "chars": 0, "passed": 0}
        def counted(messages):
            stats["calls"] += 1
            stats["chars"] += len(messages[-1]["content"])
            return ask(messages)
        for _ in range(trials):
            for funcs, hidden in CASES.values():
                stats["passed"] += check(fix(counted, funcs), hidden) is None
        print(f"{method}: hidden {stats['passed']}/{trials * len(CASES)}  "
              f"calls {stats['calls']}  prompt chars {stats['chars']}")


def perfect_model(messages):
    """Fake model: returns the fixed code for whatever it was asked to fix."""
    text = messages[-1]["content"].split("Test error:")[0]
    target = text.split("# To fix:")[-1]
    return join(f[1] for funcs, _ in CASES.values()
                for f in funcs.values() if f[0] in target)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--model")
    a.add_argument("--url", default="http://localhost:11434/v1/chat/completions")
    a.add_argument("--trials", type=int, default=20)
    a.add_argument("--allow-code", action="store_true")
    a.add_argument("--selftest", action="store_true")
    args = a.parse_args()
    if args.selftest:
        # Every unit test must fail on the buggy function and pass on the fix.
        for funcs, _ in CASES.values():
            for name, (bug, good, _, test) in funcs.items():
                others = join(f[1] for n, f in funcs.items() if n != name)
                assert check(others + bug, test), f"{name}: test misses the bug"
                assert check(others + good, test) is None, f"{name}: fix fails"
        evaluate(perfect_model, 1)
    elif args.model and args.allow_code:
        evaluate(lambda m: call_llm(args.url, args.model, m), args.trials)
    else:
        a.error("use --selftest, or --model with --allow-code")