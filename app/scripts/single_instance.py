"""Named mutex: only one launcher/bridge instance for this project."""
import os
import sys

MUTEX_NAME = 'Local\\MiraboxStarCitizenChineseBridge'


def acquire(name=MUTEX_NAME):
    if os.name == 'nt':
        import ctypes
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = k32.CreateMutexW(None, False, name)
        if not handle:
            return None
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            k32.CloseHandle(handle)
            return None
        return handle
    return object()  # non-Windows: no desktop deployment target here


def release(handle):
    if handle is None:
        return
    if os.name == 'nt':
        import ctypes
        the_kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        the_kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        the_kernel.CloseHandle(handle)
