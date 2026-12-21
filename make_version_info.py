"""Writes version_info.txt for PyInstaller (--version-file), so the exe's Properties > Details tab shows the
product name, version, company and copyright from version.py. build_exe.bat runs this before PyInstaller."""

import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from version import APP_NAME, APP_VERSION, COPYRIGHT  # noqa: E402

nums = [int(x) for x in APP_VERSION.split(".")] + [0] * 4
v = tuple(nums[:4])
text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Beeran Rampersad'),
      StringStruct('FileDescription', {APP_NAME!r}),
      StringStruct('FileVersion', {APP_VERSION!r}),
      StringStruct('InternalName', {APP_NAME!r}),
      StringStruct('LegalCopyright', {COPYRIGHT!r}),
      StringStruct('OriginalFilename', {APP_NAME + '.exe'!r}),
      StringStruct('ProductName', {APP_NAME!r}),
      StringStruct('ProductVersion', {APP_VERSION!r})])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
with open(os.path.join(HERE, "version_info.txt"), "w", encoding="utf-8") as f:
    f.write(text)
print("Wrote version_info.txt for", APP_NAME, APP_VERSION)
