"""Engine: owns the two PowerShell sessions, the log and the job queue.

The UI never calls PowerShell directly. It submits jobs (plain functions that
take a JobContext). Jobs run on background threads, one "lane" per session (Exchange, Purview,
Entra ID, SharePoint): jobs in the same lane run in order, jobs in different lanes run at the same
time, so a long Exchange report doesn't hold up an Entra ID change. The app stays usable throughout. Everything a
job wants to tell the UI goes through self.events (a thread-safe queue) that
the UI drains on a timer, so no Tk call ever happens off the UI thread.
"""

import os
import queue
import threading
import time
import traceback
from datetime import datetime

from . import known_errors as kb
from .paths import logs_dir
from .psworker import PSSession, PSError


class Canceled(Exception):
    pass


class Job:
    _ids = __import__("itertools").count(1)

    def __init__(self, name, lane, fn, args, kw, on_done, on_error):
        self.id = next(Job._ids)
        self.name, self.lane, self.fn, self.args, self.kw = name, lane, fn, args, kw
        self.on_done, self.on_error = on_done, on_error
        self.cancel = threading.Event()
        self.started = None
        self.progress = (0, 0, "")


class JobContext:
    def __init__(self, engine, name, job=None):
        self.engine = engine
        self.name = name
        self.job = job
        self.cancel = job.cancel if job else threading.Event()
        self._recovering = False

    @property
    def exo(self):
        return self.engine.exo

    @property
    def ipps(self):
        return self.engine.ipps

    @property
    def graph(self):
        return self.engine.graph

    @property
    def spo(self):
        return self.engine.spo

    def session(self, key):
        return self.engine.session(key)

    @property
    def cfg(self):
        return self.engine.cfg

    @property
    def profile(self):
        return self.engine.profile

    @property
    def cases(self):
        return self.engine.cases

    def log(self, text, kind="info"):
        self.engine.log(kind, "Workbench", text)

    def progress(self, done, total, text=""):
        if self.job:
            self.job.progress = (done, total, text)
        self.engine.events.put(("progress", (done, total, text, self.job.id if self.job else None)))

    def ui(self, fn, *args, **kw):
        self.engine.events.put(("call", (fn, args, kw)))

    def check(self):
        if self.cancel.is_set():
            raise Canceled()

    def sleep(self, seconds, text=None):
        end = time.time() + seconds
        while time.time() < end:
            self.check()
            if text:
                left = int(end - time.time())
                self.engine.events.put(("status", f"{text} ({left // 60}:{left % 60:02d})"))
            time.sleep(0.5)

    def ask(self, title, text, ok_text="Try the fix"):
        """Ask the user a yes/no question from the worker thread (blocks until answered)."""
        asker = self.engine.asker
        if not asker:
            return False
        done, box = threading.Event(), {}

        def show():
            try:
                box["r"] = bool(asker(title, text, ok_text))
            finally:
                done.set()
        self.ui(show)
        while not done.wait(0.3):
            self.check()
        return box.get("r", False)

    def choose(self, title, text, options, ok_text="Use this"):
        """Ask the user to pick one of options (list of str) from the worker thread. Returns the choice or None."""
        chooser = self.engine.chooser
        if not chooser or not options:
            return None
        done, box = threading.Event(), {}

        def show():
            try:
                box["r"] = chooser(title, text, options, ok_text)
            finally:
                done.set()
        self.ui(show)
        while not done.wait(0.3):
            self.check()
        return box.get("r")

    def run(self, session, built, recover=True, kb_op=None, **kw):
        """Run a (script, display) pair from exo.* on a session.

        If it fails with a known error that has a generic fix (wait and retry,
        sign in again, fresh session, connect Purview), the fix is tried or
        offered per the known-errors database, then the command runs once more.
        """
        script, display = built
        if self.cfg.get("show_full_scripts"):
            display = script
        kw.setdefault("cancel", self.cancel)
        kw.setdefault("progress", lambda d, t, x: self.progress(d, t, x))
        res = session.run(script, display=display, **kw)
        if res.ok or not recover or self._recovering:
            return res
        from . import workflows   # lazy: workflows imports this module
        self._recovering = True
        try:
            again = lambda s=session: s.run(script, display=display + "   # retry", **kw)
            handlers = {
                "wait_retry": lambda: (self.sleep(int(self.cfg.get("throttle_wait_seconds", 30)),
                                                 "Exchange Online is throttling; waiting before retrying"), again())[1],
                "reconnect": lambda: (workflows.reconnect(self, session), again())[1],
                "fresh_session": lambda: (workflows.reconnect(self, session, fresh=True), again())[1],
                "connect_purview": lambda: (workflows.connect_ipps(self, self.profile), again(self.ipps))[1],
                "reconnect_purview": lambda: (workflows.reconnect(self, self.ipps, fresh=True), again(self.ipps))[1],
            }
            ok, out = workflows.recover(self, res.error_text, kb_op, handlers)
            if ok and out is not None:
                return out
        finally:
            self._recovering = False
        return res


class Engine:
    MAX_UI_LINES = 60

    def __init__(self, cfg, demo=False):
        self.cfg = cfg
        self.demo = demo
        self.profile = None
        self.cases = None
        self.events = queue.Queue()
        self.lanes = {}              # lane -> queue.Queue of Jobs (one worker thread each)
        self.queued = []             # Jobs waiting in a lane
        self.running = {}            # job id -> Job
        self._jl = threading.Lock()
        self.org_holds = None
        self.policy_cache = None
        self.policy_status = None
        self.asker = None            # set by the UI: fn(title, text, ok_text) -> bool
        self.chooser = None          # set by the UI: fn(title, text, options, ok_text) -> str | None
        self.history = []            # every command run this session (Console › Export session commands)
        self._tipped = {}
        from .storage import CaseStore
        self.cases = CaseStore('none')
        self._logfile = os.path.join(logs_dir(), datetime.now().strftime("session-%Y-%m-%d.log"))
        self._make_sessions()

    def _make_sessions(self):
        if self.demo:
            from .demo import DemoSession
            self.exo = DemoSession("Exchange", self.log)
            self.ipps = DemoSession("Purview", self.log)
            self.graph = DemoSession("Entra", self.log)
            self.spo = DemoSession("SharePoint", self.log)
        else:
            eng = self.cfg.get("ps_engine", "auto")
            show = bool(self.cfg.get("show_ps_window"))
            self.exo = PSSession("Exchange", self.log, eng, show)
            self.ipps = PSSession("Purview", self.log, eng, show)
            self.graph = PSSession("Entra", self.log, eng, show)
            # The SharePoint Online Management Shell only loads in Windows PowerShell 5.1.
            self.spo = PSSession("SharePoint", self.log, "powershell", show)
        for s in self.all_sessions():
            s.recorder = self._record

    def all_sessions(self):
        return (self.exo, self.ipps, self.graph, self.spo)

    def session(self, key):
        return {"exo": self.exo, "ipps": self.ipps, "graph": self.graph, "spo": self.spo}[key or "exo"]

    def _record(self, session, display, script, res, secret=False):
        self.history.append({"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "session": session,
                             "display": display, "script": None if secret else script,
                             "ok": bool(res.ok) if res is not None else None})

    def reset_sessions(self):
        """Stop all sessions (used when switching account profile or engine)."""
        for s in self.all_sessions():
            try:
                s.stop()
            except Exception:
                pass
        self.org_holds = None
        self.policy_cache = None
        self._make_sessions()
        self.events.put(("conn", None))

    # -- logging -------------------------------------------------------------
    def log(self, kind, session, text):
        rec = {"ts": datetime.now().strftime("%H:%M:%S"), "kind": kind, "session": session, "text": str(text)}
        lines = rec["text"].splitlines()
        if kind == "out" and len(lines) > self.MAX_UI_LINES:
            shown = dict(rec, text="\n".join(lines[:self.MAX_UI_LINES]) +
                         f"\n... {len(lines) - self.MAX_UI_LINES} more lines (full output is in today's log file)")
            self.events.put(("log", shown))
        else:
            self.events.put(("log", rec))
        if kind in ("err", "warn", "info") and session != "Workbench":
            self._maybe_tip(rec["text"])
        try:
            with open(self._logfile, "a", encoding="utf-8") as f:
                prefix = "PS> " if kind == "cmd" else ""
                for i, line in enumerate(rec["text"].splitlines() or [""]):
                    f.write(f"{rec['ts']} [{session}] {kind.upper():4} {prefix if i == 0 else '    '}{line}\n")
        except Exception:
            pass

    def _maybe_tip(self, text):
        """Explain a known error right under it in the console (once per minute per issue)."""
        import time as _t
        e = kb.match(text)
        if not e:
            return
        now = _t.time()
        if now - self._tipped.get(e["id"], 0) < 60:
            return
        self._tipped[e["id"]] = now
        self.log("tip", "Workbench", kb.tip_text(e))

    # -- jobs ----------------------------------------------------------------
    LANES = {"exo": "exo", "both": "exo", None: "exo", "ipps": "ipps", "graph": "graph", "spo": "spo"}

    def submit(self, name, fn, *args, on_done=None, on_error=None, lane="exo", **kw):
        """Queue a job in its session's lane. Returns the Job (its .id identifies it in events)."""
        lane = self.LANES.get(lane, lane or "exo")
        job = Job(name, lane, fn, args, kw, on_done, on_error)
        with self._jl:
            q = self.lanes.get(lane)
            if q is None:
                q = self.lanes[lane] = queue.Queue()
                threading.Thread(target=self._worker, args=(q,), daemon=True, name=f"lane-{lane}").start()
            self.queued.append(job)
        q.put(job)
        self.events.put(("queue", len(self.queued)))
        return job

    @property
    def busy(self):
        return bool(self.running) or bool(self.queued)

    @property
    def current(self):
        """Names of the running jobs (for messages), or None."""
        names = [j.name for j in list(self.running.values())]
        return ", ".join(names) if names else None

    def jobs_running(self):
        return sorted(self.running.values(), key=lambda j: j.started or 0)

    def cancel(self, job_id=None):
        """Cancel one job (by id) or, with no id, every running and queued job."""
        dropped = 0
        gone = []
        with self._jl:
            for j in list(self.queued):
                if job_id is None or j.id == job_id:
                    j.cancel.set()           # the worker skips it
                    self.queued.remove(j)
                    dropped += 1
                    gone.append(j)
            hit = [j for j in self.running.values() if job_id is None or j.id == job_id]
        for j in gone:
            # Tell whoever queued it, or they'd wait forever (service health stayed "Checking..." after a Stop).
            if j.on_error:
                self.events.put(("call", (j.on_error, ("Canceled.",), {})))
        for j in hit:
            j.cancel.set()
        if hit or dropped:
            what = hit[0].name if job_id is not None and hit else ("the running job" if len(hit) == 1 else f"{len(hit)} running jobs")
            self.log("warn", "Workbench", (f"Cancel requested for {what}." if hit else "")
                     + (f" Dropped {dropped} queued job(s)." if dropped else ""))
        self.events.put(("queue", len(self.queued)))

    def _worker(self, q):
        while True:
            job = q.get()
            with self._jl:
                if job not in self.queued:   # canceled while queued
                    continue
                self.queued.remove(job)
                job.started = time.time()
                self.running[job.id] = job
            self.events.put(("job", ("start", job.name, job.id)))
            ctx = JobContext(self, job.name, job)
            result, err = None, None
            try:
                result = job.fn(ctx, *job.args, **job.kw)
            except Canceled:
                err = "Canceled."
                self.log("warn", "Workbench", f"{job.name}: canceled.")
            except PSError as e:
                err = str(e)
                if err == "Canceled." or job.cancel.is_set():
                    err = "Canceled."
                    self.log("warn", "Workbench", f"{job.name}: canceled.")
                else:
                    self.log("err", "Workbench", f"{job.name}: {e}")
            except Exception as e:
                err = str(e) or e.__class__.__name__
                self.log("err", "Workbench", f"{job.name} failed: {err}")
                self.log("err", "Workbench", traceback.format_exc().strip())
            with self._jl:
                self.running.pop(job.id, None)
            took = time.time() - job.started
            self.events.put(("job", ("end", job.name, job.id, err, took)))
            self.events.put(("progress", (0, 0, "", job.id)))
            self.events.put(("conn", None))
            if err is None and job.on_done:
                self.events.put(("call", (job.on_done, (result,), {})))
            elif err is not None and job.on_error:
                self.events.put(("call", (job.on_error, (err,), {})))
