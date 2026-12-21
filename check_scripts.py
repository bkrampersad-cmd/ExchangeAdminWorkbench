"""Static checks for the PowerShell inside the Workbench. Run before every build:  python tools\\check_scripts.py

Demo mode never runs real PowerShell, so it can't catch these. Each check is a bug class that has happened or would
only show up on a real tenant:
  1. A script assigns one of the PS host's own variables (1.6.0: All teams set $__req, the reply lost its id and hung).
  2. PowerShell 7-only syntax (the Workbench usually runs on Windows PowerShell 5.1).
  3. A Graph change (POST/PATCH/PUT/DELETE) whose response isn't discarded: it leaks into the results table.
  4. A running total (+=) or counter (++) that isn't reset in the script: scripts share one session, so it would
     keep growing from one run to the next.
Exit code 1 if anything is found.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = ("demo.py", "demo_tenant.py", "assistant.py", "known_errors.py", "known_errors_users.py", "psworker.py")
HOST_VARS = ("__req", "__line", "__errors", "__text", "__data", "__ok", "__sb", "__objs", "__utf8", "__e")
PS7 = {
    "&& / || pipeline chain": r"\)\s*(&&|\|\|)\s",
    "?? null-coalescing": r"\s\?\?=?\s",
    "?. null-conditional": r"\$\{?\w+\}?\?\.",
    "ConvertFrom-Json -AsHashtable/-Depth": r"ConvertFrom-Json[^|\n]*-(AsHashtable|Depth)",
    "ForEach-Object -Parallel": r"ForEach-Object\s+-Parallel",
    "Join-String / Get-Error / Test-Json": r"\b(Join-String|Get-Error|Test-Json)\b",
    "Invoke-RestMethod 7-only parameters": r"-(SkipHttpErrorCheck|StatusCodeVariable|ResponseHeadersVariable)\b",
    "ConvertTo-Json -AsArray/-EnumsAsStrings": r"ConvertTo-Json[^\n]*-(AsArray|EnumsAsStrings|EscapeHandling)",
    "[Math]::Clamp": r"\[Math\]::Clamp",
}


def main():
    problems = []
    files = [p for p in sorted(glob.glob(os.path.join(ROOT, "core", "*.py"))) if not p.endswith(SKIP)]
    for p in files:
        s = open(p, encoding="utf-8").read()
        rel = os.path.relpath(p, ROOT)
        line = lambda pos: s[:pos].count("\n") + 1
        for v in HOST_VARS:
            for m in re.finditer(r"\$" + re.escape(v) + r"\s*=(?!=)", s):
                problems.append(f"{rel}:{line(m.start())}: assigns ${v}, a variable the PowerShell host uses")
        for name, rx in PS7.items():
            for m in re.finditer(rx, s, re.M):
                problems.append(f"{rel}:{line(m.start())}: PowerShell 7 only ({name})")
        for m in re.finditer(r"Invoke-XdGraph\s+'?(POST|PATCH|PUT|DELETE)", s):
            ln = line(m.start())
            seg = "\n".join(s.splitlines()[ln - 1:ln + 3])
            start = s.rfind("\n", 0, m.start()) + 1
            prefix = s[start:m.start()]
            if "Out-Null" not in seg and not re.search(r"(=\s*(@\()?|\[void\]\s*)$", prefix.rstrip()):
                problems.append(f"{rel}:{ln}: Graph {m.group(1)} output isn't discarded (add | Out-Null)")
        for m in re.finditer(r"\$([A-Za-z_]\w*)\s*\+=|\$([A-Za-z_]\w*)\+\+", s):
            v = m.group(1) or m.group(2)
            if v.lower().startswith(("global:", "script:")):
                continue
            before = s[max(0, m.start() - 4000):m.start()]
            if not re.search(r"\$" + re.escape(v) + r"\s*=(?!=)", before):
                problems.append(f"{rel}:{line(m.start())}: ${v} is added to but never reset in this script")
    for p in problems:
        print(p)
    print(f"{len(files)} files checked, {len(problems)} problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
