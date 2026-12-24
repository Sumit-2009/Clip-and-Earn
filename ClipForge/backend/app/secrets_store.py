"""Windows user-scoped protection. No keys in the UI or diagnostic exports."""

import base64
import ctypes as c
import os


class Blob(c.Structure):
    _fields_ = [("size", c.c_uint32), ("ptr", c.c_void_p)]


def convert(raw, decrypt=False):
    source = c.create_string_buffer(raw)
    src = Blob(len(raw), c.addressof(source))
    dest = Blob()
    function = c.windll.crypt32.CryptUnprotectData if decrypt else c.windll.crypt32.CryptProtectData
    if not function(c.byref(src), None, None, None, None, 1, c.byref(dest)):
        raise OSError("Windows could not unlock a saved integration. Restore the original Windows profile.")
    try:
        return c.string_at(dest.ptr, dest.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dest.ptr))


def protect(value):
    if not value or os.name != "nt":
        return value
    return "dpapi:" + base64.b64encode(convert(value.encode())).decode()


def reveal(value):
    if value.startswith("dpapi:"):
        return convert(base64.b64decode(value[6:]), True).decode()
    return value
