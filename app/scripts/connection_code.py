"""Per-Windows-user connection code. No credentials in the application directory."""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = True
USER_DIR = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'XingQiaoPanel' / ('share' if PORTABLE else 'local')
CODE_PATH = USER_DIR / 'connection.dat'

class Blob(C.Structure):
    _fields_ = [('size', W.DWORD), ('ptr', C.c_void_p)]

def _protect(raw, decrypt=False):
    lib=C.WinDLL('crypt32',use_last_error=True)
    kernel=C.WinDLL('kernel32',use_last_error=True)
    fn=lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    fn.argtypes=[C.POINTER(Blob),C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,W.DWORD,C.POINTER(Blob)]
    fn.restype=W.BOOL
    kernel.LocalFree.argtypes=[C.c_void_p]
    kernel.LocalFree.restype=C.c_void_p
    buf=C.create_string_buffer(raw)
    src=Blob(len(raw),C.addressof(buf))
    out=Blob()
    try:
        if not fn(C.byref(src),None,None,None,None,1,C.byref(out)):
            raise OSError('Windows 无法保护或读取本机连接代码。')
        return C.string_at(out.ptr,out.size)
    finally:
        C.memset(C.addressof(buf),0,len(buf))
        if out.ptr:
            C.memset(out.ptr,0,out.size)
            kernel.LocalFree(out.ptr)

def validate(value):
    text=value.strip()
    if not text or len(text)>128 or not text.isascii() or not text.isprintable():
        raise ValueError('请粘贴游戏复制的单行连接代码，最多 128 个英文字符。')
    if text.lower().startswith(('bearer ','authorization:', 'http://','https://')):
        raise ValueError('只需粘贴游戏内的代码，无需网址或授权前缀。')
    return text

def write_code(value):
    # A cleared marker suppresses fallback to an old plaintext file.
    payload=b'XQ1'+_protect(validate(value).encode('ascii')) if value is not None else b'off'
    CODE_PATH.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=CODE_PATH.parent,prefix='.connection-')
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,CODE_PATH)
    finally:
        Path(tmp).unlink(missing_ok=True)

def read_code():
    try:
        data=CODE_PATH.read_bytes()
        if data[:3]!=b'XQ1':return ''
        return validate(_protect(data[3:],True).decode('ascii'))
    except FileNotFoundError:
        if PORTABLE:return ''
    except (ValueError,OSError):
        return ''
