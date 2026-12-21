"""Task history (Tasks page): what ran, what's still running, and what Microsoft is still doing.

Two kinds of entry, kept in tasks.json in the data folder:

  local   A job the Workbench ran on this PC (a report, a bulk change, a sign-in). It lives in the app's own
          hidden PowerShell process, so it stops if the app closes. Entries still marked "running" when the app
          starts again are marked "interrupted", with how far they got.
  cloud   Work Microsoft keeps doing after the command returned or the app closed (a compliance search and its
          purge). The Tasks page checks their status with a command (check_script) until they're finished.
          Purges and policy waits from the Purge Wizard are tracked by Cases, and the Tasks page lists them too.

Only the UI thread writes local entries; cloud entries can be added from a job thread, so every write locks.
"""

import json
import os
import threading
import uuid
from datetime import datetime

from .paths import data_dir

KEEP = 200
_lock = threading.Lock()


def _now():
    return datetime.now().isoformat(timespec="seconds")


class TaskStore:
    def __init__(self):
        self.path = os.path.join(data_dir(), "tasks.json")
        self.local, self.cloud = [], []
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.local, self.cloud = list(d.get("local") or []), list(d.get("cloud") or [])
        except Exception:
            pass
        self.interrupted_now = []
        for t in self.local:                   # the app closed (or crashed) while these ran
            if t.get("status") in ("running", "waiting"):
                t["status"] = "interrupted"
                t["ended"] = t.get("last_seen") or t.get("started")
                t["detail"] = ("The Workbench closed while it was running" + (f" (it had reached {t['progress']})"
                               if t.get("progress") else "") + ". Anything it already changed stays changed; run it "
                               "again to finish.")
                self.interrupted_now.append(t)
            elif t.get("unseen"):              # stopped when the app was closed: say so once, at the next start
                self.interrupted_now.append(t)
            t.pop("unseen", None)
        if self.interrupted_now:
            self.save()

    def save(self):
        with _lock:
            self.local = self.local[-KEEP:]
            self.cloud = [c for c in self.cloud if c.get("status") == "running"] + \
                [c for c in self.cloud if c.get("status") != "running"][-50:]
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"local": self.local, "cloud": self.cloud}, f, indent=1)
            os.replace(tmp, self.path)

    # -------------------------------------------------------------- local jobs
    def started(self, job_id, name, account, origin, lane):
        self.local.append({"id": f"{datetime.now():%Y%m%d%H%M%S}-{job_id}", "job": job_id, "name": name,
                           "account": account, "origin": origin, "lane": lane, "status": "running",
                           "started": _now(), "ended": "", "progress": "", "detail": ""})
        self.save()

    def _find(self, job_id):
        for t in reversed(self.local):
            if t.get("job") == job_id and t.get("status") == "running":
                return t
        return None

    def progress(self, job_id, text):
        t = self._find(job_id)
        if t:
            t["progress"] = text
            t["last_seen"] = _now()

    def ended(self, job_id, err=None, detail=""):
        t = self._find(job_id)
        if not t:
            return
        t["ended"] = _now()
        if err is None:
            t["status"], t["detail"] = "done", detail
        elif err == "Canceled.":
            t["status"] = "canceled"
            t["detail"] = "Canceled" + (f" at {t['progress']}" if t.get("progress") else "") + "."
        else:
            t["status"], t["detail"] = "failed", str(err)[:500]
        self.save()

    def closing(self, why="when the Workbench was closed"):
        """The app is closing: whatever still runs on this PC stops now."""
        for t in self.local:
            if t.get("status") == "running":
                t["status"], t["ended"], t["unseen"] = "interrupted", _now(), True
                t["detail"] = (f"Stopped {why}" + (f" at {t['progress']}" if t.get("progress") else "")
                               + ". Anything it already changed stays changed; run it again to finish.")
        self.save()

    def clear_finished(self):
        self.local = [t for t in self.local if t.get("status") == "running"]
        self.cloud = [c for c in self.cloud if c.get("status") == "running"]
        self.save()

    # -------------------------------------------------------------- cloud work
    def add_cloud(self, kind, name, account, check_script, session="ipps", detail="", origin=None):
        """Work Microsoft keeps doing on its own. check_script must print one object with Status (and optionally
        Detail); Status 'Completed' (or anything in DONE) finishes it."""
        c = {"id": uuid.uuid4().hex[:10], "kind": kind, "name": name, "account": account, "session": session,
             "check": check_script, "status": "running", "state": "Started", "detail": detail,
             "started": _now(), "checked": "", "ended": "", "origin": origin}
        with _lock:
            self.cloud.append(c)
        self.save()
        return c["id"]

    def update_cloud(self, cid, state, detail=None, finished=False, failed=False):
        for c in self.cloud:
            if c["id"] == cid:
                c["state"], c["checked"] = state, _now()
                if detail is not None:
                    c["detail"] = detail
                if finished or failed:
                    c["status"], c["ended"] = ("failed" if failed else "done"), _now()
        self.save()

    def open_cloud(self, account=None):
        return [c for c in self.cloud if c.get("status") == "running" and (account is None or c.get("account") == account)]
