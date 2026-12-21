"""Check GitHub Releases for a newer Workbench and download its installer.

The release on GitHub keeps one tag (ExchangeAdminWorkbench) and its installer is replaced on each release, so the
version comes from the installer's file name ("Exchange Admin Workbench Setup v1.8.0.exe"), falling back to a
version in the release title or tag. Plain HTTPS to api.github.com (no sign-in, 60 checks an hour per IP).
"""
import json
import os
import re
import tempfile
import urllib.parse
import urllib.request

from version import APP_VERSION

REPO = "bkrampersad-cmd/ExchangeAdminWorkbench"
API = f"https://api.github.com/repos/{REPO}/releases"
PAGE = f"https://github.com/{REPO}/releases"
_VER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


def parse_version(text):
    m = _VER.search(text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def _get(url, timeout):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"ExchangeAdminWorkbench/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check(timeout=15):
    """Returns {current, latest, newer, asset_url, asset_name, size, page, notes, published}. Raises on network errors."""
    releases = _get(API, timeout)
    best = None
    for rel in releases if isinstance(releases, list) else []:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        for a in rel.get("assets") or []:
            name = a.get("name") or ""
            v = parse_version(name)
            if v and name.lower().endswith(".exe") and (best is None or v > best["v"]):
                best = {"v": v, "asset_url": a.get("browser_download_url"), "asset_name": name, "size": a.get("size") or 0,
                        "page": rel.get("html_url") or PAGE, "notes": rel.get("body") or "",
                        "published": (a.get("updated_at") or rel.get("published_at") or "")[:10]}
        if best is None:
            v = parse_version(rel.get("name")) or parse_version(rel.get("tag_name"))
            if v:
                best = {"v": v, "asset_url": None, "asset_name": "", "size": 0, "page": rel.get("html_url") or PAGE,
                        "notes": rel.get("body") or "", "published": (rel.get("published_at") or "")[:10]}
    cur = parse_version(APP_VERSION)
    if best is None:
        return {"current": APP_VERSION, "latest": None, "newer": False, "page": PAGE}
    best["latest"] = ".".join(map(str, best.pop("v")))
    best["current"] = APP_VERSION
    best["newer"] = parse_version(best["latest"]) > cur
    return best


def download(url, name, progress=None, cancel=None, timeout=30):
    """Download the installer to %TEMP%; progress(done_bytes, total_bytes). Returns the file path."""
    dest = os.path.join(tempfile.gettempdir(), re.sub(r'[<>:"/\\|?*]', "_", name or "Exchange Admin Workbench Setup.exe"))
    req = urllib.request.Request(url, headers={"User-Agent": f"ExchangeAdminWorkbench/{APP_VERSION}"})
    part = dest + ".part"
    with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancel is not None and cancel.is_set():
                raise RuntimeError("Canceled.")
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    os.replace(part, dest)
    return dest


# -- versions of what the Workbench runs on (Accounts & Connect › PowerShell and modules) -----------------------------
GALLERY = "https://www.powershellgallery.com/api/v2/Packages()?$filter={0}&$select=Version"
PS7_API = "https://api.github.com/repos/PowerShell/PowerShell/releases/latest"
PS7_PAGE = "https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows"


def gallery_latest(module, timeout=15):
    """Newest stable version of a module on the PowerShell Gallery (read over HTTPS from Python, not Find-Module,
    which can stop and ask to install the NuGet provider in a hidden PowerShell)."""
    url = GALLERY.format(urllib.parse.quote(f"Id eq '{module}' and IsLatestVersion"))
    req = urllib.request.Request(url, headers={"User-Agent": f"ExchangeAdminWorkbench/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        xml = r.read().decode("utf-8", "replace")
    vers = re.findall(r"<d:Version>([^<]+)</d:Version>", xml)
    best = max(vers, key=version_key) if vers else ""
    return best


def ps7_latest(timeout=15):
    """Newest stable PowerShell 7 release, e.g. '7.5.4'."""
    rel = _get(PS7_API, timeout)
    v = parse_version(rel.get("tag_name") or "")
    return ".".join(map(str, v)) if v else ""


def version_key(text):
    """'3.11.1' -> (3, 11, 1, 0) for comparing; non-numbers count as 0."""
    parts = [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", str(text or ""))[:4]]
    return tuple(parts + [0] * (4 - len(parts)))


def newer(latest, installed):
    return bool(latest) and (not installed or version_key(latest) > version_key(installed))
