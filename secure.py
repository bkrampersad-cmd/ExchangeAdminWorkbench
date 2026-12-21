"""Password protection for saved sign-ins.

Uses Windows DPAPI (CryptProtectData, current-user scope). The encrypted blob
is the UTF-16LE password, hex-encoded: exactly the format PowerShell's
ConvertFrom-SecureString produces, so the PowerShell session decrypts it with
ConvertTo-SecureString and the plain password never appears in a script,
the console or a log. A blob only decrypts for the same Windows user on the
same PC; copying config.json elsewhere does not expose the password.
"""

import ctypes
import sys


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def available():
    return sys.platform == "win32"


def protect(password: str) -> str:
    if not password:
        return ""
    if not available():
        raise RuntimeError("Saved passwords need Windows (DPAPI).")
    data = password.encode("utf-16-le")
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
    if not ok:
        raise ctypes.WinError()
    try:
        raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    return raw.hex()


def unprotect(blob_hex: str) -> str:
    """The saved password back from protect()'s hex blob (same Windows user and PC only). Used only to re-encrypt it
    with a password the user chose, for Settings › Export settings; it's never logged or shown."""
    if not blob_hex:
        return ""
    if not available():
        raise RuntimeError("Saved passwords need Windows (DPAPI).")
    data = bytes.fromhex(blob_hex)
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
    if not ok:
        raise ctypes.WinError()
    try:
        raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    return raw.decode("utf-16-le")
