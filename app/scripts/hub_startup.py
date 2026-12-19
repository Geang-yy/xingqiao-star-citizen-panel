"""User-selected Windows login launch. Reading the switch never writes to HKCU."""
from pathlib import Path
import winreg
from connection_code import ROOT, PORTABLE

RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME = 'XingQiaoPanel'


def command():
    if PORTABLE:
        exe, script = ROOT.parent/'runtime/pythonw.exe', ROOT.parent/'start.py'
    else:
        exe, script = ROOT/'.venv/Scripts/pythonw.exe', ROOT/'scripts/hub_gui.py'
    if not exe.is_file() or not script.is_file():
        raise OSError('启动文件缺失，请检查程序目录。')
    flags = '-I -B' if PORTABLE else '-B'
    cmd = f'"{exe}" {flags} "{script}" --background'
    if len(cmd.encode('utf-16-le')) > 518:
        raise OSError('路径太长，请将程序放到较短的本地路径。')
    return cmd


def current():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return winreg.QueryValueEx(key, NAME)[0]
    except FileNotFoundError:
        return None


def enabled():
    entry = current()
    return bool(entry and entry == command())


def change(want, confirm):
    cmd = command()
    old = current()
    if want and old and old != cmd:
        if not confirm():
            return
    if not want and old != cmd:
        return
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
        if current() != old:
            raise OSError('启动项已改变，请重试。')
        if want:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, cmd)
        else:
            winreg.DeleteValue(key, NAME)
    if enabled() != want:
        raise OSError('启动项写入后未能通过校验。')
