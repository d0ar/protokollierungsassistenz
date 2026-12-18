import threading
import time

from conftest import wait_for
from db import database
from jobs import CANCELLED, COMPLETED, FAILED, QUEUED, RUNNING, Job, JobManager
from sessions import SessionStore


def make_manager(tmp_path, **concurrency):
    # jobs belong to sessions (foreign key): minimal sessions s1..s3
    with database(tmp_path).write() as conn:
        for sid in ("s1", "s2", "s3"):
            if conn.exec_driver_sql("SELECT 1 FROM sessions WHERE id = ?", (sid,)).first() is None:
                SessionStore.insert(conn, {"id": sid, "title": sid, "created_at": 1.0, "updated_at": 1.0})
    return JobManager(tmp_path, concurrency or {"gpu": 1, "llm": 2})


def test_job_runs_and_persists_result(tmp_path):
    jm = make_manager(tmp_path)

    def handler(ctx):
        ctx.progress(50, "halb")
        ctx.append_text("Hallo ")
        ctx.append_text("Welt")
        return {"answer": 42}

    jm.register("demo", "llm", handler)
    jm.start()
    try:
        job = jm.submit("s1", "demo", {"x": 1})
        wait_for(lambda: jm.get(job.id).status == COMPLETED)
        assert job.result == {"answer": 42}
        assert job.text == "Hallo Welt"
        # memory first, then the database (written outside the manager's lock)
        persisted = wait_for(lambda: (d := jm.stored()[job.id])["status"] == COMPLETED and d)
        assert persisted["result"] == {"answer": 42}
        assert "text" not in persisted  # streamed text is memory-only
    finally:
        jm.stop()


def test_failure_is_recorded(tmp_path):
    jm = make_manager(tmp_path)

    def handler(ctx):
        raise RuntimeError("LLM nicht erreichbar")

    jm.register("demo", "llm", handler)
    jm.start()
    try:
        job = jm.submit("s1", "demo")
        wait_for(lambda: jm.get(job.id).status == FAILED)
        assert job.error == "LLM nicht erreichbar"
    finally:
        jm.stop()


def test_gpu_queue_runs_one_job_at_a_time(tmp_path):
    jm = make_manager(tmp_path)
    running = []
    max_parallel = []
    lock = threading.Lock()

    def handler(ctx):
        with lock:
            running.append(ctx.job.id)
            max_parallel.append(len(running))
        time.sleep(0.05)
        with lock:
            running.remove(ctx.job.id)

    jm.register("transcribe", "gpu", handler)
    jm.start()
    try:
        jobs = [jm.submit("s1", "transcribe") for _ in range(3)]
        wait_for(lambda: all(j.status == COMPLETED for j in jobs))
        assert max(max_parallel) == 1
    finally:
        jm.stop()


def test_queue_position(tmp_path):
    jm = make_manager(tmp_path)
    release = threading.Event()
    jm.register("transcribe", "gpu", lambda ctx: release.wait(5))
    jm.start()
    try:
        first = jm.submit("s1", "transcribe")
        wait_for(lambda: first.status == RUNNING)
        second = jm.submit("s2", "transcribe")
        third = jm.submit("s3", "transcribe")
        assert jm.queue_position(first) is None
        assert (jm.queue_position(second), jm.queue_position(third)) == (1, 2)
        release.set()
        wait_for(lambda: third.status == COMPLETED)
    finally:
        release.set()
        jm.stop()


def test_interrupted_jobs_are_requeued_in_order_after_restart(tmp_path):
    make_manager(tmp_path)  # sessions
    old_running = Job(id="a", session_id="s1", kind="demo", params={}, status=RUNNING, created_at=1.0, progress=40)
    old_queued = Job(id="b", session_id="s1", kind="demo", params={}, status=QUEUED, created_at=2.0)
    done = Job(id="c", session_id="s1", kind="demo", params={}, status=COMPLETED, created_at=0.5)
    with database(tmp_path).write() as conn:
        for job in (old_running, old_queued, done):
            JobManager.put(conn, job.public())

    order = []
    jm = make_manager(tmp_path, llm=1)
    jm.register("demo", "llm", lambda ctx: order.append(ctx.job.id))
    jm.start()
    try:
        wait_for(lambda: jm.get("b").status == COMPLETED)
        assert order == ["a", "b"]
        assert jm.get("a").attempts == 1
        assert jm.get("c").status == COMPLETED
    finally:
        jm.stop()


def test_cancel_queued_and_running(tmp_path):
    jm = make_manager(tmp_path)
    started = threading.Event()

    def handler(ctx):
        started.set()
        while True:
            ctx.progress(10, "läuft")  # raises JobCancelled once cancel is requested
            time.sleep(0.01)

    jm.register("transcribe", "gpu", handler)
    jm.start()
    try:
        running = jm.submit("s1", "transcribe")
        queued = jm.submit("s1", "transcribe")
        started.wait(2)
        jm.cancel_session("s1")
        wait_for(lambda: running.status == CANCELLED and queued.status == CANCELLED)
    finally:
        jm.stop()


def test_jobs_of_deleted_sessions_are_dropped_when_they_end(tmp_path):
    jm = make_manager(tmp_path)
    alive = {"s1": True}
    jm.session_exists = lambda sid: alive.get(sid, False)
    release = threading.Event()
    jm.register("demo", "llm", lambda ctx: release.wait(5))
    jm.start()
    try:
        job = jm.submit("s1", "demo")
        wait_for(lambda: job.status == RUNNING)
        alive["s1"] = False
        jm.forget_session("s1")
        release.set()
        wait_for(lambda: jm.get(job.id) is None)
        assert job.id not in jm.stored()
    finally:
        release.set()
        jm.stop()


def test_final_write_and_completion_form_one_transaction(tmp_path):
    """ctx.on_success runs in the transaction that marks the job completed (requirement 43)."""
    jm = make_manager(tmp_path)
    db = database(tmp_path)

    def handler(ctx):
        def final():
            with db.write() as conn:  # joins the manager's transaction
                conn.exec_driver_sql("UPDATE sessions SET title = 'fertig' WHERE id = 's1'")

        ctx.on_success = final
        return {"ok": True}

    def failing(ctx):
        def final():
            with db.write() as conn:
                conn.exec_driver_sql("UPDATE sessions SET title = 'halb' WHERE id = 's2'")
            raise RuntimeError("Abbruch beim Speichern")

        ctx.on_success = final

    jm.register("demo", "llm", handler)
    jm.register("broken", "llm", failing)
    jm.start()
    try:
        ok = jm.submit("s1", "demo")
        bad = jm.submit("s2", "broken")
        wait_for(lambda: jm.stored()[ok.id]["status"] == COMPLETED and bad.status == FAILED)
        with db.read() as conn:
            titles = dict(conn.exec_driver_sql("SELECT id, title FROM sessions").all())
        assert titles["s1"] == "fertig"
        assert titles["s2"] == "s2"  # rolled back together with the completion
        wait_for(lambda: jm.stored()[bad.id]["status"] == FAILED)
    finally:
        jm.stop()
