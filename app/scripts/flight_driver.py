"""Offline vJoy integration. Only a local, interactive Windows dialog can install.

No paths, arguments, downloads or commands are accepted from the MFD. Inspection
does not load a driver. Detection of a previous install always vetoes Setup.
"""
import ctypes as C
import hashlib
import os
from pathlib import Path
import sys
import threading
from dataclasses import dataclass
from contextlib import contextmanager

VERSION = '2.2.2.0'
NAME = 'vJoySetup_v2.2.2.0_Win10_Win11.exe'
PACKAGE = Path(__file__).absolute().parent / 'flight-driver' / NAME
SIZE = 5302312
SHA256 = 'ef569a3105cd301b89580f18f60c66b339e95296acf2c0dfcaf4b4bbf8ab68fe'
INTERFACE = '199316aaefac95118e869c07e7f332ce492dd9a8b6dac5a3ca20b1d5bb5058a1'
DRIVER = '540ac46bc529001798068bd402bb4c36891d4c0e63b9dac9761b14bd38667d7d'
UNINSTALL = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
APP_ID = '{8E31F76F-74C3-47F1-9550-E041EEDC5FBB}_is1'
RUN_ONCE = r'SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce'
SERVICE = r'SYSTEM\CurrentControlSet\Services\vjoy'
ARGS = '/NORESTART /RESTARTEXITCODE=3010 /NOCLOSEAPPLICATIONS /NORESTARTAPPLICATIONS'


class DriverError(Exception):
    """Only fixed user-facing messages may leave this module."""


@dataclass(frozen=True)
class Detection:
    status: str
    title: str
    info: str
    path: object = None

    @property
    def installable(self):
        return self.status == 'missing'


MISSING = Detection('missing', '尚未安装 vJoy', '连续油门需要虚拟摇杆。飞行仪表、电源和其它按键可独立使用。')
UNKNOWN = Detection('unknown', '暂时无法确认驱动状态', '请检查系统权限后重新检测。未修改现有设备。')
REBOOT = Detection('restart', '等待重启电脑', '请先保存工作，再自行重启 Windows，完成驱动配置后重新检测。')
PARTIAL = Detection('partial', '检测到已有的 vJoy 组件', '设备或接口不完整。请检查已安装的应用和设备管理器。为保留原配置，星桥不会覆盖安装。')
OTHER = Detection('different', '检测到其它版本的 vJoy', '当前适配 vJoy 2.2.2.0 x64。请保留原设备配置，核对驱动和接口版本。已跳过安装。')
DISABLED = Detection('disabled', 'vJoy 驱动已停用', '请在 Windows 设备管理器核对 vJoy 设备，恢复后重新检测。')
UNSUPPORTED = Detection('unsupported', '系统不支持此驱动包', '此可选组件适用于 Windows 10 和 11 的 x64 电脑。')


def _system_directory():
    buf = C.create_unicode_buffer(1024)
    count = C.WinDLL('kernel32', winmode=0x800).GetSystemDirectoryW(buf, len(buf))
    if not 0 < count < len(buf) or not Path(buf.value).is_absolute():
        raise OSError()
    return Path(buf.value)


def _program_files():
    buf = C.create_unicode_buffer(1024)
    code = C.WinDLL('shell32', winmode=0x800).SHGetFolderPathW(None, 0x26, None, 0, buf)
    if code or not Path(buf.value).is_absolute():
        raise OSError()
    return Path(buf.value)


def _platform():
    if os.name != 'nt' or C.sizeof(C.c_void_p) != 8:
        return False
    version = sys.getwindowsversion()
    if version.major != 10 or version.product_type != 1:
        return False
    sysinfo = (C.c_ushort * 64)()
    C.WinDLL('kernel32', winmode=0x800).GetNativeSystemInfo(C.byref(sysinfo))
    return sysinfo[0] == 9  # PROCESSOR_ARCHITECTURE_AMD64


def _value(hive, key, name, flag):
    import winreg as reg
    try:
        with reg.OpenKey(hive, key, 0, reg.KEY_READ | flag) as opened:
            return reg.QueryValueEx(opened, name)[0]
    except FileNotFoundError:
        return None


def _exists_key(hive, key, flag):
    import winreg as reg
    try:
        with reg.OpenKey(hive, key, 0, reg.KEY_READ | flag):
            return True
    except FileNotFoundError:
        return False


def _history():
    import winreg as reg
    lm = reg.HKEY_LOCAL_MACHINE
    service = _exists_key(lm, SERVICE, reg.KEY_WOW64_64KEY)
    disabled = _value(lm, SERVICE, 'Start', reg.KEY_WOW64_64KEY) == 4
    previous = pending = False
    for view in (reg.KEY_WOW64_64KEY, reg.KEY_WOW64_32KEY):
        for hive in (lm, reg.HKEY_CURRENT_USER):
            for name in ('vJoy Installer Phase 2', 'vJoy Setup restart'):
                if _value(hive, RUN_ONCE, name, view):
                    pending = True
            for key in (APP_ID, 'vJoy_is1', '{code:GetAppId}_is1'):
                if _exists_key(hive, UNINSTALL + '\\' + key, view):
                    previous = True
            if previous:
                continue
            # Some existing installations used a custom Inno AppId. Never
            # retrieve or execute their registered uninstall command.
            try:
                with reg.OpenKey(hive, UNINSTALL, 0, reg.KEY_READ | view) as opened:
                    for index in range(reg.QueryInfoKey(opened)[0]):
                        entry = reg.EnumKey(opened, index)
                        title = _value(opened, entry, 'DisplayName', view)
                        if str(title or '').casefold().strip().startswith('vjoy'):
                            previous = True
                            break
            except FileNotFoundError:
                pass
    return service, disabled, previous, pending


def _exists(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _plain(path):
    if path.resolve(strict=True) != path or not path.is_file():
        return False
    return not any(getattr(p.lstat(), 'st_file_attributes', 0) & 0x400
                   for p in (path, *path.parents))


def _matches(path, expected):
    if not _plain(path) or path.stat().st_size > 16 * 1024 * 1024:
        return False
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() == expected


def _classify(programs, system, history):
    service, disabled, previous, pending = history
    if pending:
        return REBOOT
    if disabled:
        return DISABLED
    folder = programs / 'vJoy'
    sysfile = system / 'drivers' / 'vJoy.sys'
    dlls = [folder / part / 'vJoyInterface.dll' for part in ('x64', 'SDK/lib/amd64', 'bin/x64')]
    library = next((p for p in dlls if _exists(p)), None)
    if library is not None:
        if not _matches(library, INTERFACE):
            return OTHER
        if not service or not _exists(sysfile):
            return PARTIAL
        if not _matches(sysfile, DRIVER):
            return OTHER
        return Detection('ready', '已检测到 vJoy 2.2.2.0', '驱动和 64 位接口匹配。设备是否空闲将在启用油门轴时检查。', library)
    if service or previous or _exists(sysfile) or _exists(folder):
        return PARTIAL
    return MISSING


def detect():
    try:
        if not _platform():
            return UNSUPPORTED
        return _classify(_program_files(), _system_directory(), _history())
    except (OSError, AttributeError, RuntimeError, ValueError):
        return UNKNOWN


# Use the platform trust provider against the same open file we hashed.
# SHA-256 also pins the exact reviewed bytes, including the vendor signature.
def _trusted(path, handle):
    class FileInfo(C.Structure):
        _fields_ = [('size', C.c_uint32), ('path', C.c_wchar_p),
                    ('file', C.c_void_p), ('subject', C.c_void_p)]

    class TrustData(C.Structure):
        _fields_ = [('size', C.c_uint32), ('policy', C.c_void_p), ('sip', C.c_void_p),
                    ('ui', C.c_uint32), ('revocation', C.c_uint32), ('choice', C.c_uint32),
                    ('info', C.POINTER(FileInfo)), ('state', C.c_uint32),
                    ('state_data', C.c_void_p), ('url', C.c_wchar_p), ('flags', C.c_uint32),
                    ('context', C.c_uint32), ('settings', C.c_void_p)]

    from uuid import UUID
    action = (C.c_ubyte * 16).from_buffer_copy(UUID('00aac56b-cd44-11d0-8cc2-00c04fc295ee').bytes_le)
    entry = FileInfo(C.sizeof(FileInfo), str(path), handle, None)
    data = TrustData()
    data.size, data.ui, data.choice = C.sizeof(TrustData), 2, 1
    data.info = C.pointer(entry)
    data.flags = 0x1000  # cache-only, no network on the user's computer
    verify = C.WinDLL('wintrust', winmode=0x800).WinVerifyTrust
    verify.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(TrustData)]
    verify.restype = C.c_long
    return verify(C.c_void_p(-1), C.byref(action), C.byref(data)) == 0


@contextmanager
def _verified():
    import msvcrt
    p = PACKAGE
    # Only the unmodified installer in its own local directory is eligible.
    if (p.name != NAME or not p.is_absolute() or len(p.drive) != 2 or
            not _plain(p) or p.stat().st_nlink != 1 or p.stat().st_size != SIZE or
            set(p.parent.iterdir()) != {p}):
        raise DriverError('驱动包缺失或目录已变动。请重新解压完整的星桥。')
    kernel = C.WinDLL('kernel32', winmode=0x800, use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [C.c_wchar_p, C.c_uint32, C.c_uint32, C.c_void_p,
                       C.c_uint32, C.c_uint32, C.c_void_p]
    create.restype = C.c_void_p
    # FILE_SHARE_READ only: deny replacement or writes through launch.
    handle = create(str(p), 0x80000000, 1, None, 3, 0x80, None)
    if handle in (None, C.c_void_p(-1).value):
        raise DriverError('无法独占检查驱动包，请稍后重试。')
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        kernel.CloseHandle(C.c_void_p(handle))
        raise
    with os.fdopen(fd, 'rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != SHA256:
            raise DriverError('驱动包内容与已核验版本不符，已阻止安装。')
        stream.seek(0)
        if not _trusted(p, handle):
            raise DriverError('Windows 未通过驱动包签名校验，已阻止安装。')
        yield p


def verify_package():
    try:
        with _verified():
            return True, '原包摘要及 Windows 签名已核验'
    except DriverError as exc:
        return False, str(exc)
    except (OSError, ValueError, AttributeError, RuntimeError):
        return False, '无法核验内置驱动包。请检查星桥文件是否完整。'


def _interactive_setup(parent, path):
    """Launch only the pinned GUI installer. The MFD and host stay unelevated."""
    if path != PACKAGE:
        raise DriverError('安装位置异常，已阻止安装。')
    class Execute(C.Structure):
        _fields_ = [('size', C.c_uint32), ('mask', C.c_uint32), ('owner', C.c_void_p),
                    ('verb', C.c_wchar_p), ('file', C.c_wchar_p), ('params', C.c_wchar_p),
                    ('directory', C.c_wchar_p), ('show', C.c_int), ('instance', C.c_void_p),
                    ('idl', C.c_void_p), ('cls', C.c_wchar_p), ('key', C.c_void_p),
                    ('hotkey', C.c_uint32), ('icon', C.c_void_p), ('process', C.c_void_p)]
    launch = C.WinDLL('shell32', winmode=0x800, use_last_error=True).ShellExecuteExW
    launch.argtypes, launch.restype = [C.POINTER(Execute)], C.c_int
    info = Execute()
    info.size, info.mask, info.owner = C.sizeof(Execute), 0x40 | 0x100 | 0x400, parent
    info.verb, info.file, info.params = 'runas', str(path), ARGS
    info.directory, info.show = str(path.parent), 1
    if not launch(C.byref(info)):
        if C.get_last_error() == 1223:
            return 1223
        raise DriverError('Windows 未能打开安装程序，请核对权限与系统提示。')
    if not info.process:
        raise DriverError('未取得安装结果，请核对 Windows 安装窗口并重新检测。')
    kernel = C.WinDLL('kernel32', winmode=0x800)
    handle = C.c_void_p(info.process)
    try:
        code = C.c_uint32()
        if kernel.WaitForSingleObject(handle, C.c_uint32(0xffffffff)) != 0 or not kernel.GetExitCodeProcess(handle, C.byref(code)):
            raise DriverError('未能确认安装结果，请重新检测。')
        return code.value
    finally:
        kernel.CloseHandle(handle)


def install(parent):
    """Caller is the PC's native confirmation button, in a worker thread."""
    before = detect()
    if not before.installable:
        return before.info
    try:
        with _verified() as p:
            before = detect()
            if not before.installable:
                return before.info
            rc = _interactive_setup(parent, p)
    except DriverError as exc:
        return str(exc)
    except (OSError, AttributeError, ValueError, RuntimeError):
        return '驱动安装未完成，请重新检测并核对系统提示。'
    if rc in (1223, 1602, 2):
        return '安装已取消。星桥没有重试，请以重新检测的状态为准。'
    if rc == 5:
        return '安装已中止，可能已写入部分组件，请先重新检测。'
    if rc in (3010, 1641, 8):  # Inno 8: a reboot is required before retrying.
        return REBOOT.info
    if rc:
        return '安装未完成（退出码 %d）。请核对安装程序提示。' % rc
    return '安装程序已退出。' + ('已检测到匹配的驱动和接口。' if detect().path else '尚未确认驱动可用，请重新检测。')


class SetupGate:
    """One per desktop host. UI thread is the sole writer of busy/restart.

    A request can only present the local explanation. Confirming or starting
    Setup is never a web operation, including on the loopback interface.
    """
    def __init__(self):
        self.requested = threading.Event()
        self.confirming = False
        self.busy = False
        self.restart = False
        self.revision = 0
        self.detected = None
        self.hint = None

    def begin(self, display):
        if self.busy or self.restart:
            return False
        self.busy = True
        if display is not None:
            with display.lock:
                cockpit = display.cockpit
            if cockpit is not None:
                with cockpit.lock:
                    if cockpit.axis.owner or cockpit.axis.config:
                        self.busy = False
                        return False
        return True

    def record(self, result, message=''):
        if result.status == 'restart' or message == REBOOT.info:
            self.restart = True
        self.detected = REBOOT if self.restart else result
        self.revision += 1
        self.busy = False
        return self.detected


def device_axes(detection):
    """Enumerate the installed inputs on demand, without taking a device."""
    if detection.path is None or detection.path != detect().path:
        return (), '请重新检测驱动。'
    from flight_axis import USAGES, FREE
    api = C.CDLL(str(detection.path), winmode=0x900)
    u = C.c_uint32
    for method, args in (('vJoyEnabled', []), ('DriverMatch', [C.c_void_p, C.c_void_p]),
                         ('GetVJDStatus', [u]), ('GetVJDAxisExist', [u, u])):
        fn = getattr(api, method)
        fn.restype, fn.argtypes = C.c_int32, args
    if not api.vJoyEnabled():
        return (), 'vJoy 未启用，请检查设备管理器中的设备状态。'
    dll_version, sys_version = C.c_ushort(), C.c_ushort()
    if not api.DriverMatch(C.byref(dll_version), C.byref(sys_version)):
        return (), '已加载的驱动与接口不一致，暂时无法接管。'
    available, busy = [], []
    for device in range(1, 17):
        status = api.GetVJDStatus(device)
        if status == FREE:
            # vJoy 2.2.2 returns -10 (not zero) for a disabled HID usage.
            axes = tuple(key for key, code in USAGES.items() if api.GetVJDAxisExist(device, code) == 1)
            if axes:
                available.append((device, axes))
        elif status in (0, 2):
            busy.append(str(device))
    if available:
        dev, axes = available[0]
        axis = 'Z' if 'Z' in axes else axes[0]
        return tuple(available), f'可用设备 {len(available)} 台，建议 vJoy {dev} 的 {axis} 轴。未接管。'
    if busy:
        return (), '设备 ' + '、'.join(busy) + ' 正在使用中。请改用空闲的独立设备。'
    return (), '未找到可用轴。请用 vJoy 配置工具启用一台设备和所需轴，再重新检测。'


def available_devices(detection):
    devices, text = device_axes(detection)
    return tuple((dev, 'Z' if 'Z' in axes else axes[0]) for dev, axes in devices), text


def controllers():
    """User-initiated Windows game controller panel. No calibration writes."""
    import subprocess
    folder = _system_directory()
    exe, applet = folder / 'control.exe', folder / 'joy.cpl'
    if not _plain(exe) or not _plain(applet):
        raise OSError()
    subprocess.Popen([str(exe), str(applet)], cwd=folder, close_fds=True)
