"""Bring the Microsoft sign-in window in front of the Workbench (Windows only).

Sign-in runs in the Workbench's hidden PowerShell. Windows doesn't let a background process put its window in
front of the app you're using, so the sign-in window (Exchange's MSAL window, or the Windows account broker for
Microsoft Graph) often opens *behind* the Workbench. The Workbench is the foreground app, so it may raise another
window itself: while a sign-in is running, SignInWatcher looks for new top-level windows that belong to the
sign-in and raises each one once (it never fights you if you move it back).
"""
import os
import sys
import threading
import time

_ON_WINDOWS = sys.platform == "win32"

# Processes that show Microsoft sign-in UI for a PowerShell session: the session itself (and its children, e.g.
# WebView2), and the Windows account broker used by WAM sign-in.
# Microsoft.Graph.Authentication 2.34+ always signs in through WAM (it can't be turned off), so the Entra sign-in
# window belongs to one of these Windows processes, not to the Workbench's PowerShell.
BROKER_EXES = {"microsoft.aad.brokerplugin.exe", "applicationframehost.exe", "credentialuibroker.exe", "wwahost.exe",
               "consent.exe", "aadcloudap.exe"}
# Titles that only a Microsoft sign-in window has: raised whichever process shows them.
STRONG_TITLES = ("sign in to your account", "pick an account", "work or school account", "microsoft account",
                 "windows security", "verify your identity", "approve sign in", "stay signed in", "let's get you signed in")
# A browser that was already open gets a new tab, not a new window: raise it when its title turns into this.
BROWSER_SIGN_IN = ("sign in to your account", "pick an account")

if _ON_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_uint]
    _user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def _processes():
    """{pid: (parent pid, exe name lowercased)}"""
    out = {}
    snap = _kernel32.CreateToolhelp32Snapshot(2, 0)          # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return out
    try:
        e = _PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _kernel32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile.lower())
            ok = _kernel32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _kernel32.CloseHandle(snap)
    return out


def _sign_in_pids(roots):
    """(the PowerShell sessions and everything they started, the Windows account broker processes)"""
    procs = _processes()
    tree = {p for p in roots if p}
    changed = True
    while changed:
        changed = False
        for pid, (parent, _exe) in procs.items():
            if parent in tree and pid not in tree:
                tree.add(pid)
                changed = True
    brokers = {pid for pid, (_p, exe) in procs.items() if exe in BROKER_EXES}
    changed = True
    while changed:                                  # and whatever a broker starts (e.g. its WebView2)
        changed = False
        for pid, (parent, _exe) in procs.items():
            if parent in brokers and pid not in brokers:
                brokers.add(pid)
                changed = True
    names = {pid: exe for pid, (_p, exe) in procs.items()}
    return tree, brokers, names


def _windows():
    """[(hwnd, pid, title)] for visible top-level windows."""
    found = []

    def cb(hwnd, _l):
        if _user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            n = _user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            _user32.GetWindowTextW(hwnd, buf, n + 1)
            found.append((hwnd, pid.value, buf.value))
        return True
    _user32.EnumWindows(_WNDENUMPROC(cb), 0)
    return found


def raise_window(hwnd):
    """Restore and bring a window to the front (the topmost on/off trick works even when focus rules say no)."""
    SWP = 0x0001 | 0x0002 | 0x0040                            # NOSIZE | NOMOVE | SHOWWINDOW
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, 9)                           # SW_RESTORE
    _user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, SWP)   # HWND_TOPMOST
    _user32.SetWindowPos(hwnd, wintypes.HWND(-2), 0, 0, 0, 0, SWP)   # HWND_NOTOPMOST
    _user32.SetForegroundWindow(hwnd)


class SignInWatcher:
    """Started when a sign-in begins (get_pids() returns the PowerShell process ids, which may not exist yet);
    stop() when it ends. Raises each new sign-in window once. Does nothing outside Windows."""

    def __init__(self, get_pids, log=None, limit=300):
        self.get_pids = get_pids
        self.log = log
        self.limit = limit
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if not _ON_WINDOWS or self._thread:
            return
        try:
            _user32.AllowSetForegroundWindow(0xFFFFFFFF)      # ASFW_ANY: let the sign-in take focus itself, too
        except Exception:
            pass
        self._thread = threading.Thread(target=self._run, daemon=True, name="sign-in-window")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _say(self, text):
        if self.log:
            try:
                self.log("info", "Workbench", text)
            except Exception:
                pass

    def _run(self):
        try:
            start = {h: (t or "").lower() for h, _p, t in _windows()}   # windows already open: left alone, unless
            before = set(start)                                        # a browser one turns into a sign-in page
        except Exception:
            return
        raised, noted = set(), set()
        mine = os.getpid()
        end = time.time() + self.limit
        while not self._stop.is_set() and time.time() < end:
            try:
                tree, brokers, names = _sign_in_pids([p for p in self.get_pids() if p])
                for hwnd, pid, title in _windows():
                    if hwnd in raised or pid == mine:
                        continue
                    t = (title or "").lower()
                    exe = names.get(pid, "?")
                    if hwnd in before:
                        if any(k in t for k in BROWSER_SIGN_IN) and not any(k in start[hwnd] for k in BROWSER_SIGN_IN):
                            raised.add(hwnd)
                            raise_window(hwnd)
                            self._say(f"Brought the browser's sign-in page to the front ({exe}).")
                        continue
                    # New window: from the sign-in's own PowerShell, from the Windows account broker (WAM, used by
                    # Entra), or titled like a Microsoft sign-in.
                    why = ("PowerShell" if pid in tree else "Windows sign-in broker" if pid in brokers
                           else "sign-in title" if any(k in t for k in STRONG_TITLES) else "")
                    if why:
                        raised.add(hwnd)
                        raise_window(hwnd)
                        self._say(f"Brought the sign-in window to the front: {title or 'untitled'} ({exe}, {why}).")
                    elif title and hwnd not in noted:
                        noted.add(hwnd)       # for diagnosing a sign-in window it didn't recognize
                        self._say(f"New window while signing in, left alone: {title or 'untitled'} ({exe}).")
            except Exception:
                pass
            self._stop.wait(0.4)

