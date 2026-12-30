#!/usr/bin/env python3
"""Harness ของ job 001: python harness.py check-tests | run"""
import os, signal, subprocess, sys
from pathlib import Path

JOB = "001-date-parser"
ROOT = Path(__file__).resolve().parent / "jobs" / JOB
TASK = f"{JOB}-build"
MAX_FAILS = 2
EXPECTED_TESTS = 4
HERMES_TIMEOUT = int(os.environ.get("HERMES_TIMEOUT", "1800"))  # วินาที ปรับตามเวลาจริง
IMAGE = "python:3.12-slim"
PROFILE = "proofloop"  # profile แยก ไม่กระทบ Hermes ที่ใช้ประจำ
RUNNER = ("import sys,unittest; sys.path.append('/work/src'); "
          "unittest.main(module=None, argv=['t','discover','-s','/work/tests'])")

def verify():
    """รัน test เองใน container ที่ไม่มี network และแก้ไฟล์ไม่ได้"""
    cmd = ["docker", "run", "--rm", "--network", "none", "-w", "/tmp",
           "-v", f"{ROOT/'src'}:/work/src:ro", "-v", f"{ROOT/'tests'}:/work/tests:ro",
           IMAGE, "python", "-B", "-c", RUNNER]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return False, "verify timeout"
    out = (p.stdout + p.stderr)[-3000:]
    ok = (p.returncode == 0 and f"Ran {EXPECTED_TESTS} tests" in p.stderr
          and p.stderr.rstrip().endswith("OK"))
    return ok, out

def hermes(prompt):
    p = subprocess.Popen(["hermes", "-p", PROFILE, "-t", "file,terminal", "-z", prompt], cwd=ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=HERMES_TIMEOUT)
        return p.returncode == 0, out[-3000:]
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return False, "hermes timeout"
    except BaseException:  # เช่น Ctrl+C: ห้ามทิ้ง hermes ให้รันค้าง
        os.killpg(p.pid, signal.SIGKILL)
        raise

def git_checkpoint(msg):
    subprocess.run(["git", "add", "-A"], cwd=ROOT, check=True)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", msg], cwd=ROOT, check=True)

def one(db, sql, *args):
    cur = db.execute(sql, args)
    return cur.fetchone() if cur.description else None

def trace(db, attempt, step, ok, detail):
    one(db, "INSERT INTO trace(task_id,attempt,step,ok,detail) VALUES (%s,%s,%s,%s,%s)",
        TASK, attempt, step, ok, detail)

def set_status(db, status):
    one(db, "UPDATE task SET status=%s WHERE id=%s", status, TASK)

def run(db):
    # harness ตัวเดียวเท่านั้น จึงกู้งานค้างได้ทันทีตอนเริ่ม
    if not one(db, "SELECT pg_try_advisory_lock(1)")[0]:
        sys.exit("มี harness อีกตัวกำลังทำงาน")
    one(db, "INSERT INTO job(id,pack) VALUES (%s,'trial') ON CONFLICT DO NOTHING", JOB)
    one(db, "INSERT INTO task(id,job_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", TASK, JOB)
    one(db, "UPDATE task SET status='PENDING' WHERE id=%s AND status IN ('RUNNING','VERIFYING')", TASK)
    last = ""
    while True:
        status, attempt = one(db, "SELECT status, attempt FROM task WHERE id=%s", TASK)
        fails = one(db, "SELECT fail_count FROM job WHERE id=%s", JOB)[0]
        if status == "DONE":
            return print("DONE")
        if attempt:  # เคยลองแล้ว: ตรวจก่อนว่ารอบก่อนสำเร็จไปแล้วหรือไม่
            ok, out = verify()
            if ok:
                trace(db, attempt, "verify", True, out)
                set_status(db, "DONE")
                continue
            last = out
        if status == "ESCALATED" or fails >= MAX_FAILS or attempt >= MAX_FAILS:
            set_status(db, "ESCALATED")
            return print("ESCALATED: ให้คนตรวจตาราง trace")
        attempt += 1
        one(db, "UPDATE task SET status='RUNNING', attempt=%s WHERE id=%s", attempt, TASK)
        git_checkpoint(f"before attempt {attempt}")
        prompt = (ROOT / "spec.md").read_text(encoding="utf-8")
        if last:
            prompt += "\n\nรอบก่อนไม่ผ่าน ผล test:\n" + last[-1500:]
        ran, log = hermes(prompt)
        trace(db, attempt, "build", ran, log)
        set_status(db, "VERIFYING")
        ok, out = verify()
        trace(db, attempt, "verify", ok, out)
        if ok:
            set_status(db, "DONE")
        else:
            one(db, "UPDATE job SET fail_count=fail_count+1 WHERE id=%s", JOB)
            set_status(db, "PENDING")

def check_tests():
    """ขั้น T และ H: test ต้องไม่ผ่านกับ stub และคนต้องอนุมัติ"""
    ok, out = verify()
    print(out)
    if ok:
        sys.exit("ผิด: test ผ่านทั้งที่ยังไม่ได้เขียนโค้ด")
    if f"Ran {EXPECTED_TESTS} tests" not in out:
        sys.exit("ผิด: test ไม่ได้รันครบ ตรวจ docker และ path")
    if input("อ่าน test แล้ว และอนุมัติ? (yes/no) ") != "yes":
        sys.exit("ยังไม่อนุมัติ")
    git_checkpoint("tests approved")

if __name__ == "__main__":
    if sys.argv[1:] == ["check-tests"]:
        check_tests()
    elif sys.argv[1:] == ["run"]:
        import psycopg
        with psycopg.connect(os.environ["HARNESS_DB_URL"], autocommit=True) as conn:
            run(conn)
    else:
        sys.exit(__doc__)
