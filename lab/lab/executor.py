"""Parallel executor with retries, checkpoint replanning and injected failures.
Tools and planner are scripted fakes: no LLM or real system is called."""
import asyncio
from dataclasses import replace
from ghe_patch import (Task, Patch, Plan, PatchRejected, apply_patch, ready,
                       PENDING, RUNNING, DONE, FAILED)

SKILLS = {"read", "edit", "test", "deploy"}
RETRIES = 2
TIMEOUT = 0.05  # seconds, small for the demo


class Transient(Exception):
    pass


async def run_tool(task, attempt, faults):
    fault = faults.get(task.id)
    if fault == "transient" and attempt == 0:
        raise Transient("connection reset")
    if fault == "timeout":
        await asyncio.sleep(1)
    if fault == "permanent":
        raise RuntimeError("file not found")
    await asyncio.sleep(0.01)
    return "bad code" if fault == "wrong_output" else "ok"


async def run_task(task, plan, outputs, faults, log):
    # A deploy has side effects, so it is never retried automatically.
    tries = 1 if task.skill == "deploy" else RETRIES + 1
    for n in range(tries):
        try:
            out = await asyncio.wait_for(run_tool(task, n, faults), TIMEOUT)
            if task.skill == "test":  # verifier: check the latest edit
                edits = [d for d in task.deps if plan.tasks[d].skill == "edit"]
                if any(outputs[d] != "ok" for d in edits):
                    log.append(f"  {task.id}: tests failed")
                    return FAILED, None
            log.append(f"  {task.id}: done")
            return DONE, out
        except (Transient, asyncio.TimeoutError) as e:
            log.append(f"  {task.id}: try {n + 1} {type(e).__name__}")
        except Exception as e:
            log.append(f"  {task.id}: {e}")
            break
    return FAILED, None


def planner(plan, bad):
    """Stand-in for the LLM: add a new fix and test, then rewire deploy."""
    v = plan.version
    edit = next(t for t in reversed(list(plan.tasks.values())) if t.skill == "edit")
    base = frozenset({edit.id}) if edit.status == DONE else edit.deps
    fix = Task(f"fix{v + 1}", "edit", base)
    test = Task(f"test{v + 1}", "test", frozenset({fix.id}))
    cancel = tuple(t.id for t in plan.tasks.values()
                   if t.status == PENDING and t.skill == "test")
    return Patch(v, bad.id, f"{bad.id} failed", add=(fix, test), cancel=cancel,
                 rewire={"deploy": {test.id}})


def set_status(plan, tid, status):
    return Plan(plan.version, {**plan.tasks,
                               tid: replace(plan.tasks[tid], status=status)})


async def run(faults, replanning=True):
    plan = Plan(1, {t.id: t for t in (
        Task("read", "read"),
        Task("fix", "edit", frozenset({"read"})),
        Task("test", "test", frozenset({"fix"})),
        Task("deploy", "deploy", frozenset({"test"})),
    )})
    outputs, log = {}, []
    while batch := ready(plan):
        for tid in batch:
            plan = set_status(plan, tid, RUNNING)
        results = await asyncio.gather(
            *(run_task(plan.tasks[i], plan, outputs, faults, log) for i in batch))
        for tid, (status, out) in zip(batch, results):
            plan = set_status(plan, tid, status)
            outputs[tid] = out
        # Checkpoint: nothing is running, so the graph can change safely.
        bad = next((plan.tasks[i] for i in batch
                    if plan.tasks[i].status == FAILED), None)
        if bad and replanning and bad.skill in ("edit", "test"):
            try:
                plan = apply_patch(plan, planner(plan, bad), SKILLS)
                log.append(f"  patch applied: v{plan.version}")
            except PatchRejected as e:
                log.append(f"  patch rejected: {e}")
                break
    ok = plan.tasks["deploy"].status == DONE
    return ok, plan.version, log


async def main():
    cases = {
        "no fault": {},
        "transient": {"fix": "transient"},
        "permanent": {"fix": "permanent"},
        "timeout": {"fix": "timeout"},
        "wrong output": {"fix": "wrong_output"},
        "keeps failing": {"fix": "permanent", "fix2": "permanent", "fix3": "permanent"},
        "deploy error": {"deploy": "transient"},
    }
    for name, faults in cases.items():
        for replanning in (False, True):
            ok, version, log = await run(faults, replanning)
            print(f"{name:14} replan={replanning!s:5} deployed={ok!s:5} v{version}")
        if name in ("wrong output", "keeps failing"):
            print("\n".join(log))


if __name__ == "__main__":
    asyncio.run(main())