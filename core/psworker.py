"""Background PowerShell sessions.

Each PSSession is one long-lived, hidden powershell/pwsh process running
HOST_SCRIPT, a small loop that reads one base64 JSON request per line from
stdin, runs it in the session's own scope (so variables and the Exchange
connection persist between commands), and writes one base64 JSON result line
back, prefixed with a marker. Anything else the process prints (Write-Host
banners, warnings) is passed to the log as info.

Exchange Online and Purview (IPPS with -EnableSearchOnlySession) each get
their own PSSession, because policy changes need that separate session.

run() blocks, so call it from a worker thread (see jobs.JobRunner), never the
UI thread. Commands inside one session run one at a time.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import itertools

from .paths import data_dir

MARK = "@@EXODECK@@"
READY = "@@EXODECK_READY@@"
PROG = "@@EXODECK_PROG@@"

HOST_SCRIPT = r"""
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$ConfirmPreference = 'None'
$WarningPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
try { [Console]::InputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$__utf8 = New-Object System.Text.UTF8Encoding $false
# Windows PowerShell 5.1 can serialize arrays as {value, Count}; removing this type data stops it.
try { Remove-TypeData System.Array -ErrorAction SilentlyContinue } catch {}
function __Send($o) {
    $j = ConvertTo-Json -InputObject $o -Depth 8 -Compress
    [Console]::Out.WriteLine('@@EXODECK@@' + [Convert]::ToBase64String($__utf8.GetBytes($j)))
    [Console]::Out.Flush()
}
$global:__XdCancelFile = '__CANCELFILE__'
# Long scripts call this once per item: it shows "120 of 470" in the app, and stops the script
# (throws) when the user clicked Cancel, so a long report doesn't keep the session busy.
function Send-XdProgress([int]$Done, [int]$Total, [string]$Text) {
    [Console]::Out.WriteLine('@@EXODECK_PROG@@' + $Done + '|' + $Total + '|' + ($Text -replace '[\r\n|]', ' '))
    [Console]::Out.Flush()
    if ($global:__XdCancelFile -and (Test-Path -LiteralPath $global:__XdCancelFile)) { throw 'Canceled by the user.' }
}
[Console]::Out.WriteLine('@@EXODECK_READY@@')
[Console]::Out.Flush()
while ($true) {
    $__line = [Console]::In.ReadLine()
    if ($null -eq $__line) { break }
    if (-not $__line.Trim()) { continue }
    $__req = $null
    try { $__req = $__utf8.GetString([Convert]::FromBase64String($__line)) | ConvertFrom-Json } catch { continue }
    # Keep this request's id and options where a script can't overwrite them: scripts are dot-sourced (so their
    # functions stay loaded), and a script that used $__req itself made the reply carry the wrong id (All teams hung).
    $global:__XdRid = $__req.id; $global:__XdJson = [bool]$__req.json; $global:__XdStrict = [bool]$__req.strict
    $__errors = @(); $__text = ''; $__data = $null; $__ok = $true
    try {
        $__sb = [scriptblock]::Create([string]$__req.script)
        $__out = @(. $__sb 2>&1)
        $__objs = @($__out | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] })
        foreach ($__e in @($__out | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] })) { $__errors += $__e.ToString() }
        if ($__objs.Count -gt 0) {
            if ($global:__XdJson) { $__text = ($__objs | Format-List | Out-String -Width 200).Trim() }
            else { $__text = ($__objs | Out-String -Width 200).TrimEnd() }
            if ($global:__XdJson) { $__data = @($__objs) }
        }
    } catch {
        $__ok = $false
        $__errors += $_.Exception.Message
    }
    if (@($__errors).Count -gt 0 -and $global:__XdStrict) { $__ok = $false }
    __Send @{ id = $global:__XdRid; ok = $__ok; text = "$__text"; errors = @($__errors); data = $__data }
}
"""


def unwrap_ps51(v):
    """Windows PowerShell 5.1's ConvertTo-Json writes some arrays nested in an object (an @() built in the pipeline,
    which carries extra type data) as {"value": [...], "Count": n} instead of [...]. Put the plain list back, at any
    depth, so a mailbox's Folders or InPlaceHolds read the same in 5.1 and 7."""
    if isinstance(v, dict):
        if set(v) == {"value", "Count"} and isinstance(v.get("value"), list):
            return [unwrap_ps51(x) for x in v["value"]]
        return {k: unwrap_ps51(x) for k, x in v.items()}
    if isinstance(v, list):
        return [unwrap_ps51(x) for x in v]
    return v


class PSResult:
    def __init__(self, ok, text="", errors=None, data=None):
        self.ok = ok
        self.text = text or ""
        self.errors = errors or []
        self.data = data

    @property
    def error_text(self):
        return "\n".join(self.errors)

    def items(self):
        """data normalized to a list of dicts."""
        d = self.data
        if d is None:
            return []
        if isinstance(d, dict) and "value" in d and "Count" in d:   # PS 5.1 array quirk
            d = d["value"]
        if isinstance(d, dict):
            return [d]
        return [x for x in d if x is not None]

    def first(self):
        it = self.items()
        return it[0] if it else None


class PSError(Exception):
    pass


def find_powershell(pref="auto"):
    pwsh = shutil.which("pwsh") or _first_existing([
        r"C:\Program Files\PowerShell\7\pwsh.exe",
        r"C:\Program Files\PowerShell\7-preview\pwsh.exe"])
    winps = shutil.which("powershell") or _first_existing([
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                     r"System32\WindowsPowerShell\v1.0\powershell.exe")])
    if pref == "pwsh":
        return pwsh or winps
    if pref == "powershell":
        return winps or pwsh
    return pwsh or winps


def powershell_info(pref="auto"):
    """What the Workbench will use, for Settings and Help: {name, version, path, pwsh_installed}.
    Windows PowerShell is always 5.1; PowerShell 7's exact version is read from pwsh (about a second)."""
    exe = find_powershell(pref)
    pwsh = find_powershell("pwsh")
    has7 = bool(pwsh and os.path.basename(pwsh).lower().startswith("pwsh"))
    if not exe:
        return {"name": "", "version": "", "path": "", "pwsh_installed": has7}
    if os.path.basename(exe).lower().startswith("pwsh"):
        ver = "7"
        try:
            kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}   # CREATE_NO_WINDOW
            out = subprocess.run([exe, "-NoLogo", "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"],
                                 capture_output=True, text=True, timeout=10, **kw)
            ver = (out.stdout or "").strip() or ver
        except Exception:
            pass
        return {"name": "PowerShell", "version": ver, "path": exe, "pwsh_installed": True}
    return {"name": "Windows PowerShell", "version": "5.1", "path": exe, "pwsh_installed": has7}


def _first_existing(paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


class PSSession:
    """One hidden PowerShell process. log(kind, session, text) receives everything."""

    def __init__(self, name, log, engine="auto", show_window=False):
        self.name = name
        self.log = log
        self.engine = engine
        self.show_window = show_window
        self.proc = None
        self.exe = None
        self._ids = itertools.count(1)
        self._results = {}
        self._cv = threading.Condition()
        self._run_lock = threading.Lock()
        self._ready = threading.Event()
        self.connected = False
        self.recorder = None         # Engine._record: keeps the session's command history
        self.identity = ""
        self._progress = None        # the running command's progress callback (done, total, text)
        self._cancel_file = os.path.join(data_dir(), f"cancel-{name.lower()}.flag")

    # -- lifecycle -----------------------------------------------------------
    @property
    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.alive:
            return
        self.exe = find_powershell(self.engine)
        if not self.exe:
            raise PSError("PowerShell was not found on this PC.")
        host = os.path.join(data_dir(), f"workbench_host_{self.name.lower()}.ps1")
        with open(host, "w", encoding="utf-8-sig") as f:
            f.write(HOST_SCRIPT.replace("__CANCELFILE__", self._cancel_file.replace("'", "''")))
        args = [self.exe, "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", host]
        kw = {}
        if sys.platform == "win32":
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            # A real (hidden) console, so the Microsoft sign-in window has a
            # parent; CREATE_NO_WINDOW leaves no console and can break sign-in.
            si.wShowWindow = 1 if self.show_window else 0
            kw["startupinfo"] = si
            kw["creationflags"] = subprocess.CREATE_NEW_CONSOLE
        self._ready.clear()
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, **kw)
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        self.log("info", self.name, f"Started {os.path.basename(self.exe)} session (PID {self.proc.pid}).")
        if not self._ready.wait(60):
            raise PSError("PowerShell did not start in time.")

    def stop(self):
        self.connected = False
        self.identity = ""
        p = self.proc
        self.proc = None
        if p and p.poll() is None:
            try:
                p.stdin.close()
                p.wait(3)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        with self._cv:
            self._cv.notify_all()

    def _abandon(self, why):
        """A command never came back: kill this PowerShell so the lane is free again (it needs a new sign-in)."""
        self.log("warn", self.name, f"{why}: the command didn't finish, so this PowerShell session was closed to free it. "
                                    "Sign in again (Accounts & Connect) before running more here.")
        p = self.proc
        self.connected = False
        self.identity = ""
        self.proc = None
        if p and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass
        self._clear_cancel_flag()

    # -- I/O -----------------------------------------------------------------
    def _read_stdout(self):
        p = self.proc
        for raw in iter(p.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith(MARK):
                try:
                    msg = json.loads(base64.b64decode(line[len(MARK):]).decode("utf-8"))
                except Exception as e:
                    self.log("err", self.name, f"Could not read a result: {e}")
                    continue
                rid = msg.get("id") if isinstance(msg, dict) else None
                if not isinstance(rid, int):
                    # Never let a bad reply kill this reader thread (every later command would wait forever).
                    self.log("err", self.name, f"A result came back without a valid request id ({str(rid)[:80]}).")
                    continue
                with self._cv:
                    self._results[rid] = msg
                    self._cv.notify_all()
            elif line.startswith(PROG):
                parts = line[len(PROG):].split("|", 2) + ["", "", ""]
                cb = self._progress
                if cb:
                    try:
                        cb(int(parts[0] or 0), int(parts[1] or 0), parts[2].strip())
                    except Exception:
                        pass
            elif line.startswith(READY):
                self._ready.set()
            elif line.strip():
                self.log("info", self.name, line)
        self.connected = False
        self.log("warn", self.name, "PowerShell session ended.")
        with self._cv:
            self._cv.notify_all()

    def _read_stderr(self):
        p = self.proc
        for raw in iter(p.stderr.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                self.log("err", self.name, line)

    def _set_cancel_flag(self):
        try:
            with open(self._cancel_file, "w") as f:
                f.write("cancel")
        except Exception:
            pass

    def _clear_cancel_flag(self):
        try:
            if os.path.exists(self._cancel_file):
                os.remove(self._cancel_file)
        except Exception:
            pass

    # -- commands ------------------------------------------------------------
    def run(self, script, *, display=None, json_out=False, strict=False, timeout=900,
            quiet=False, cancel=None, op=None, args=None, secret=False, progress=None):
        """Run script; returns PSResult. display is what the console shows as the command.
        secret: the script holds a password, so it's never written to the history export.
        op/args are only used by the demo session."""
        if not self.alive:
            self.start()
        with self._run_lock:
            rid = next(self._ids)
            self._clear_cancel_flag()
            self._progress = progress
            if not quiet:
                self.log("cmd", self.name, display or script.strip())
            payload = json.dumps({"id": rid, "script": script, "json": json_out, "strict": strict})
            try:
                self.proc.stdin.write(base64.b64encode(payload.encode("utf-8")) + b"\n")
                self.proc.stdin.flush()
            except Exception as e:
                raise PSError(f"PowerShell session is not available: {e}")
            deadline = time.time() + timeout if timeout else None
            grace = None
            try:
                with self._cv:
                    while rid not in self._results:
                        if not self.alive:
                            raise PSError("PowerShell session ended while running a command.")
                        if cancel is not None and cancel.is_set():
                            if grace is None:
                                # Ask the script to stop: Send-XdProgress throws at its next item. Scripts that
                                # don't report progress keep running inside PowerShell (Console > Restart sessions).
                                self._set_cancel_flag()
                                grace = time.time() + 20
                            elif time.time() > grace:
                                # Still running 20 s after Stop: it isn't listening (stuck in one call). Close the
                                # session, or every later command in this sign-in would queue behind it.
                                self._abandon("Stopped")
                                raise PSError("Canceled.")
                        if deadline and time.time() > deadline:
                            self._abandon("Timed out")
                            raise PSError("Timed out waiting for PowerShell.")
                        self._cv.wait(0.25)
                    msg = self._results.pop(rid)
            finally:
                self._progress = None
            if cancel is not None and cancel.is_set():
                self._clear_cancel_flag()
                raise PSError("Canceled.")
            res = PSResult(bool(msg.get("ok")), msg.get("text") or "", msg.get("errors") or [], unwrap_ps51(msg.get("data")))
            if self.recorder:
                try:
                    self.recorder(self.name, display or script.strip(), script, res, secret)
                except Exception:
                    pass
            if not quiet:
                if res.text:
                    self.log("out", self.name, res.text)
                for e in res.errors:
                    self.log("err", self.name, e)
                if not res.text and not res.errors:
                    self.log("ok", self.name, "(completed, no output)")
            return res
