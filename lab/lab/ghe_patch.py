"""Versioned graph patches for a task DAG (standard library only, Python 3.9+)."""
from dataclasses import dataclass, field, replace
from graphlib import TopologicalSorter, CycleError

PENDING, RUNNING, DONE, FAILED, CANCELLED = "pending", "running", "done", "failed", "cancelled"


@dataclass(frozen=True)
class Task:
    id: str
    skill: str
    deps: frozenset = frozenset()
    status: str = PENDING


@dataclass(frozen=True)
class Patch:
    base_version: int
    caused_by: str                               # task that triggered the change
    reason: str
    add: tuple = ()                              # new Task objects
    cancel: tuple = ()                           # task ids
    rewire: dict = field(default_factory=dict)   # task id -> new set of deps


@dataclass(frozen=True)
class Plan:
    version: int
    tasks: dict  # id -> Task; treat as read-only


class PatchRejected(Exception):
    pass


def apply_patch(plan, patch, skills, risky=frozenset(), approved=frozenset(),
                max_patches=2):
    """Return plan version N+1, or raise PatchRejected. Never edits `plan`."""
    def reject(msg):
        raise PatchRejected(msg)

    if patch.base_version != plan.version:
        reject("stale base version")
    if plan.version > max_patches:  # version 1 is the original plan
        reject("patch limit reached: escalate to a human")
    if patch.caused_by not in plan.tasks:
        reject("unknown cause task")

    tasks = dict(plan.tasks)
    for tid in patch.cancel:
        if tid not in tasks or tasks[tid].status not in (PENDING, FAILED):
            reject(f"cannot cancel {tid}")
        if tasks[tid].skill == "deploy":
            reject(f"cannot cancel goal task {tid}")
        tasks[tid] = replace(tasks[tid], status=CANCELLED)

    for tid, deps in patch.rewire.items():
        if tid not in tasks or tasks[tid].status != PENDING:
            reject(f"cannot rewire {tid}")
        tasks[tid] = replace(tasks[tid], deps=frozenset(deps))

    for t in patch.add:
        if t.id in tasks:
            reject(f"duplicate id {t.id}")
        if t.status != PENDING:
            reject(f"new task {t.id} must be pending")
        if t.skill not in skills:
            reject(f"unknown skill {t.skill}")
        if t.skill in risky and t.id not in approved:
            reject(f"{t.id} needs approval")
        tasks[t.id] = t

    for t in tasks.values():
        missing = t.deps - tasks.keys()
        if missing:
            reject(f"{t.id} has missing deps {sorted(missing)}")
        if t.status == PENDING:
            dead = sorted(d for d in t.deps if tasks[d].status in (FAILED, CANCELLED))
            if dead:
                reject(f"{t.id} would be blocked by {dead}")

    try:
        tuple(TopologicalSorter({i: t.deps for i, t in tasks.items()}).static_order())
    except CycleError:
        reject("cycle detected")

    check_tested(tasks, reject)

    return Plan(plan.version + 1, tasks)


def ancestors(tasks, tid):
    seen, stack = set(), list(tasks[tid].deps)
    while stack:
        d = stack.pop()
        if d not in seen:
            seen.add(d)
            stack.extend(tasks[d].deps)
    return seen


def check_tested(tasks, reject):
    """Every edit before a pending deploy must be covered by a test before it."""
    for t in tasks.values():
        if t.skill != "deploy" or t.status != PENDING:
            continue
        before = ancestors(tasks, t.id)
        tests = [i for i in before if tasks[i].skill == "test"
                 and tasks[i].status in (PENDING, DONE)]
        covered = set().union(*(ancestors(tasks, i) for i in tests))
        untested = sorted(i for i in before
                          if tasks[i].skill == "edit" and i not in covered)
        if not tests or untested:
            reject(f"{t.id} would deploy untested work {untested}")


def ready(plan):
    return sorted(t.id for t in plan.tasks.values()
                  if t.status == PENDING
                  and all(plan.tasks[d].status == DONE for d in t.deps))


if __name__ == "__main__":
    skills = {"read", "edit", "test", "deploy", "rollback_check"}
    v1 = Plan(1, {t.id: t for t in (
        Task("read", "read", status=DONE),
        Task("fix", "edit", frozenset({"read"}), FAILED),
        Task("test", "test", frozenset({"fix"})),
        Task("deploy", "deploy", frozenset({"test"})),
    )})

    def attempt(name, **kw):
        base = dict(base_version=1, caused_by="fix", reason=name)
        base.update(kw)
        try:
            new = apply_patch(v1, Patch(**base), skills, risky={"deploy"})
            print(f"OK   {name}: v{new.version}, ready={ready(new)}")
        except PatchRejected as e:
            print(f"DENY {name}: {e}")

    fix2 = Task("fix2", "edit", frozenset({"read"}))
    attempt("replace failed fix", add=(fix2,), rewire={"test": {"fix2"}})
    attempt("forgot to rewire", add=(fix2,))
    attempt("edit finished task", rewire={"read": set()})
    attempt("create cycle", add=(fix2,), rewire={"test": {"fix2", "deploy"}})
    attempt("invented skill", add=(Task("x", "magic"),), rewire={"test": {"x"}})
    attempt("unapproved deploy", add=(Task("hot", "deploy"),), rewire={"test": {"read"}})
    attempt("stale patch", base_version=0)
    attempt("skip the test", add=(fix2,), cancel=("test",),
            rewire={"deploy": {"fix2"}})