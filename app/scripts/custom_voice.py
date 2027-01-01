"""Optional local WAV overrides. Only approved navigation cues may reach a paired device."""
import array
import csv
import hashlib
import io
import json
import os
import re
import stat
import struct
import tempfile
import threading
import wave
from functools import lru_cache
from pathlib import Path

from connection_code import USER_DIR

ROOT = Path(USER_DIR) / 'custom-voice-v1'
LIST = '星桥播报台词.csv'
SHORT = '星桥常用播报.csv'
GUIDE = '给AI的制作说明.txt'
TEST = '星桥就绪。请检查起落架。'
ALERT_KEYS = 'missile hit near gear hp shield h2 qf decoy noise qt land'.split()
SAMPLES = ('nav_test.wav', 'nav_habLift.wav', 'pilot_test.wav')
COMMON = (*SAMPLES,
          *('nav_'+k+'.wav' for k in 'start arrive lost restored fuel markNear markArrive markPass markTest doorOut atGoal leftNow rightNow turnBack useLift'.split()),
          *('pilot_'+k+'.wav' for k in ALERT_KEYS),
          'pilot_sent_gear.wav', 'pilot_sent_lights.wav', 'pilot_sent_v_atc_request.wav', 'pilot_cancel.wav')
RATES = (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000)
MAX_FILE = 3 * 1024**2
MAX_TOTAL = 1024**3
_LOCK = threading.RLock()


@lru_cache(maxsize=1)
def catalog():
    """Stable names and complete fixed lines. Never export settings or game data."""
    from nav_voice import PHRASES, GROUND
    from bridge_commands import ALERTS, DANGER
    from cockpit import NAMES

    rows = {'nav_'+key+'.wav': ('地面导航' if key in GROUND else '飞行导航', line)
            for key, line in PHRASES.items()}

    def add(group, key, line):
        rows['pilot_'+key+'.wav'] = (group, line)

    add('副驾试听', 'test', TEST)
    for key in ALERT_KEYS:
        add('飞行提醒', key, ALERTS[key])
    for key, line in {
        'hurt':'生命值下降', 'critical':'生命危急', 'oxygen':'氧气过低', 'heart':'心率过高',
        'down':'已倒地', 'death':'角色死亡', 'respawn':'重新部署', 'qtReady':'量子引擎已准备就绪',
        'qtArrive':'已抵达目的地', 'qtStop':'量子航行中断', 'destroyed':'己方载具已被摧毁',
        'collision':'有飞船碰撞损毁', 'loss':'记录到飞船摧毁',
        'weaponRequest':'舰长，武器和改装请求有差异，请检查配置。',
        'weaponCheck':'舰长，当前武器与预期不符，请核对档案和改装保存状态。'
    }.items():
        add('自动提醒', key, line)
    for ship, prefix in [('', ''), ('_idris','伊德里斯，'), ('_hornet','大黄蜂，'),
                         ('_origin80','起源八零，'), ('_galaxy','银河，')]:
        for key, line in {
            'recorded':'已收到改装后的装备保险成功回执。', 'snapshot':'已收到装备保险成功回执。',
            'check':'收到改装保存请求，请核对装备保险。', 'failed':'装备保险快照请求失败，请检查终端。',
            'timeout':'未收到装备保险回执，请核对终端。'
        }.items():
            add('装备保险', 'cover_'+key+ship, prefix+line)
    for key, line in {
        'cancel':'已取消', 'expired':'遥测过期', 'offline':'未连接', 'wait':'等待进入游戏',
        'onFoot':'未登舰', 'noAction':'游戏未开放动作', 'unknown':'状态未知',
        'modeLocked':'当前模式不能直接切换到战斗', 'modeNotReady':'模式尚未就绪',
        'gearMoving':'起落架正在动作', 'same':'已经是目标状态', 'noConfirm':'没有匹配的应急确认',
        'repeated':'重复指令，已忽略', 'changed':'状态改变，已取消', 'scene':'场景已改变，请重试',
        'gearUp':'起落架已收起', 'gearLowering':'起落架放下中', 'gearDown':'起落架已放下',
        'gearRaising':'起落架收起中', 'gearUnknown':'起落架状态未知'
    }.items():
        add('口令反馈', key, line)
    for key, reason in {
        'onFoot':'未登舰', 'unavailable':'不可用', 'noData':'无数据', 'denied':'未授权',
        'unsupported':'不支持', 'lowering':'放下中', 'raising':'收起中', 'inactive':'未激活'
    }.items():
        add('口令反馈', 'cannot_'+key, '无法操作，'+reason)
    for key, name in NAMES.items():
        if key in DANGER:
            add('应急确认', 'confirm_'+key, '请确认'+name)
    # Record each receipt as a whole. A failed action must never sound successful.
    for code, feedback in {
        'sent':'已发送', 'practice':'', 'failed':'失败', 'cancelled':'已取消', 'denied':'未授权',
        'offline':'未连接', 'unavailable':'不可用', 'unsupported':'不支持', 'cooldown':'冷却中',
        'timeout':'超时', 'unconfirmed':'未确认'
    }.items():
        for key, name in NAMES.items():
            if code == 'practice':
                add('语音演练', code+'_'+key, '演练，未发送。'+name)
            else:
                add('动作回执', code+'_'+key, name+'，'+feedback)
    return rows


@lru_cache(maxsize=1)
def _pilot_names():
    return {line: name for name, (_, line) in catalog().items() if name.startswith('pilot_')}


def _directory(folder, create=False):
    """Reject network/device paths and reparse points, including parent junctions."""
    path = Path(folder)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('请选择本机绝对路径。')
    if os.name == 'nt':
        import ctypes
        if (not re.fullmatch('[a-zA-Z]:', path.drive)
                or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3)
                or any(':' in p or p.endswith((' ', '.')) for p in path.parts[1:])):
            raise ValueError('请选择本机磁盘上的普通文件夹。')
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if not create:
                raise
            part.mkdir(exist_ok=True)
            info = part.lstat()
        if not stat.S_ISDIR(info.st_mode) or _reparse(info):
            raise ValueError('文件夹路径不能包含链接、联接点或云占位文件。')
    return path


def _reparse(info):
    return getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _regular(path, limit=None):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or _reparse(info) or info.st_nlink != 1:
        raise ValueError('只接受普通文件，不接受硬链接、符号链接或子目录。')
    if limit and not 0 < info.st_size <= limit:
        raise ValueError('文件为空或过大。每条 WAV 最多 3 MiB。')
    return info


def _read(path, limit):
    info = _regular(path, limit)
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError('检查期间文件已改变，请重试。')
        raw = stream.read(limit + 1)
    if len(raw) != info.st_size:
        raise ValueError('检查期间文件大小已改变，请重试。')
    return raw


def _wav(raw, volume=100, rate=1):
    """Validate actual RIFF boundaries and frame count. Rebuild PCM without metadata."""
    if (len(raw) < 44 or raw[:4] != b'RIFF' or raw[8:12] != b'WAVE'
            or struct.unpack_from('<I', raw, 4)[0] != len(raw)-8):
        raise ValueError('需要完整的 RIFF WAV 文件。')
    pos = 12
    fmt = pcm = fact = None
    for _ in range(32):
        if pos == len(raw):
            break
        if pos+8 > len(raw):
            raise ValueError('WAV 块头不完整。')
        tag, size = struct.unpack_from('<4sI', raw, pos)
        pos += 8
        end = pos + size
        if end > len(raw):
            raise ValueError('WAV 数据截断。')
        if tag == b'fmt ' and fmt is None and size in (16, 18, 40):
            fmt = raw[pos:end]
        elif tag == b'data' and fmt is not None and pcm is None:
            pcm = raw[pos:end]
        elif tag == b'fact' and fact is None and size == 4:
            fact = struct.unpack_from('<I', raw, pos)[0]
        elif tag not in (b'LIST', b'JUNK', b'bext', b'iXML', b'cue ', b'PAD '):
            raise ValueError('WAV 块重复、次序错误或格式不支持。')
        pos = end + (size & 1)
        if end == len(raw) and tag == b'data':
            pos = end  # Some writers omit the final pad byte for 8/24-bit mono.
    if pos != len(raw) or fmt is None or not pcm:
        raise ValueError('WAV 结构异常或无录音。')
    kind, channels, hz, byte_rate, align, bits = struct.unpack_from('<HHIIHH', fmt)
    standard = kind == 1 and fmt[16:] in (b'', b'\0\0')
    extended = (kind == 0xfffe and len(fmt) == 40
                and struct.unpack_from('<HH', fmt, 16) == (22, bits)
                and struct.unpack_from('<I', fmt, 20)[0].bit_count() in (0, channels)
                and fmt[24:] == bytes.fromhex('0100000000001000800000aa00389b71'))
    if not (standard or extended) or bits not in (8, 16, 24, 32):
        raise ValueError('请导出整数 PCM WAV，建议 16 位。')
    if hz not in RATES or channels not in (1, 2):
        raise ValueError('请使用 8 至 48 kHz 常用采样率，单声道或双声道。')
    width = bits // 8
    if align != channels*width or byte_rate != hz*align or len(pcm) % align:
        raise ValueError('WAV 帧长或数据速率不正确。')
    frames = len(pcm)//align
    if fact not in (None, frames):
        raise ValueError('WAV 声明的采样帧数不匹配。')
    if frames*10 < hz or frames > hz*15:
        raise ValueError('每句时长须为 0.1 至 15 秒。')
    if bits == 8:
        pcm = array.array('h', ((n-128) << 8 for n in pcm)).tobytes()
    elif bits > 16:
        # Take the most significant two bytes of each little-endian signed sample.
        data = bytearray(len(pcm)//width*2)
        data[0::2], data[1::2] = pcm[width-2::width], pcm[width-1::width]
        pcm = data
    if volume != 100:
        gain = max(0, min(volume, 100))/100
        pcm = array.array('h', (round(n*gain) for n in array.array('h', pcm))).tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as out:
        out.setparams((channels, 2, round(hz*(1+.03*(rate-1))), 0, 'NONE', 'not compressed'))
        out.writeframes(pcm)
    return buffer.getvalue()


def export_templates(folder):
    """Export only static text, without overwriting files."""
    folder = _directory(folder)
    if any(os.path.lexists(folder/name) for name in (LIST, SHORT, GUIDE)):
        raise ValueError('该文件夹已有台词或说明，请选择一个新文件夹。')
    rows = catalog()
    for filename, names in ((LIST, rows), (SHORT, COMMON)):
        with (folder/filename).open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['分类', '文件名', '完整台词'])
            for name in names:
                group, line = rows[name]
                writer.writerow([group, name, line])
    with (folder/GUIDE).open('x', encoding='utf-8-sig') as stream:
        stream.write(f"""请为星桥制作中文播报录音。默认只做下列三句试听，然后停下来等我确认。
未经我明确同意，不要批量生成，不得付费、购买服务或消耗付费额度。
只用已获授权的普通话音色。不要克隆人声，不调用外部服务，不上传任何文件。
如果你无法在本机合成 WAV，请直接说明。不要输出程序、安装包或改名伪装的音频。
""")
        for name in SAMPLES:
            stream.write(f'{name}    {rows[name][1]}\n')
        stream.write(f"""
后续只制作我指定的条目。《{SHORT}》精选 {len(COMMON)} 句。《{LIST}》共 {len(rows)} 句，可按分类筛选。
两张表有重叠，同名文件只需录一次。只想更换某句时，只做指定的文件。
逐行按“完整台词”朗读。不要读出文件名、分类和标点，不要补充称呼、说明或背景音乐。
请使用同一音色，自然清晰、音量平稳，不截断开头和尾音。警报要简短，数字和方向须准确。
严格区分已发送、已取消、未确认、失败和演练。不要录制脱离语境的片段或虚构实时数据。
每句一个文件，按“文件名”原样保存到同一个新的本地文件夹。不要建子目录。
使用 RIFF WAV、16 位整数 PCM、24000 Hz、单声道，每条 0.1 至 15 秒、最多 3 MiB。
整组最多 1 GiB。不要使用 MP3、浮点 WAV 或 ZIP。交付前核对名称、格式和时长，列出缺项。
""")
    return len(rows)


def _digest(name, raw):
    # Bind the approved audio to this cue and its exact text, including after an upgrade.
    line = catalog()[name][1]
    h = hashlib.sha256((name+'\0'+line+'\0').encode('utf-8'))
    h.update(raw)
    return h.hexdigest()


@lru_cache(maxsize=2)
def _parse(raw):
    obj = json.loads(raw)
    if (not isinstance(obj, dict) or type(obj.get('enabled')) is not bool
            or not isinstance(obj.get('files'), dict)):
        raise ValueError('录音目录异常，请重新导入。')
    files = {k: v for k, v in obj['files'].items() if k in catalog()
             and isinstance(v, str) and re.fullmatch('[a-f0-9]{64}', v)}
    return obj['enabled'] and bool(files), files


def _state():
    try:
        _directory(ROOT)
        return _parse(_read(ROOT/'index.json', 512*1024))
    except (OSError, ValueError, RecursionError):
        return False, {}


def status():
    enabled, files = _state()
    return enabled, tuple(files)


def _replace(path, data):
    if os.path.lexists(path):
        _regular(path)
    pending = tempfile.NamedTemporaryFile(dir=ROOT, delete=False)
    try:
        with pending:
            pending.write(data)
        os.replace(pending.name, path)
    finally:
        Path(pending.name).unlink(missing_ok=True)


def _publish(enabled, files):
    # An atomic index switch leaves the previous selection intact on validation/write errors.
    _replace(ROOT/'index.json', json.dumps(dict(enabled=enabled, files=files)).encode('utf8'))


def set_enabled(enabled):
    with _LOCK:
        active, files = _state()
        if enabled and not files:
            raise ValueError('请先导入至少一条有效录音。')
        if active != bool(enabled):
            _publish(bool(enabled), files)


def _discard(digests):
    for digest in digests:
        try:
            (ROOT/(digest+'.wav')).unlink(missing_ok=True)
        except OSError:
            pass  # A player may still hold the old recording open.


def install(folder):
    """Validate a complete replacement before switching. A new set always starts disabled."""
    folder = _directory(folder)
    rows = catalog()
    names = set()
    total = 0
    with os.scandir(folder) as listing:
        for item in listing:
            if item.name in (LIST, SHORT, GUIDE):
                _regular(folder/item.name, 512*1024)
                continue
            if item.name not in rows or item.name in names:
                raise ValueError('清单外的文件或子目录「'+item.name[:72]+'」。请仅保留按清单命名的 WAV。')
            names.add(item.name)
            total += _regular(folder/item.name, MAX_FILE).st_size
            if total > MAX_TOTAL:
                raise ValueError('整组 WAV 不能超过 1 GiB。')
    if not names:
        raise ValueError('未找到录音。请按台词清单命名，例如 nav_test.wav。')
    return _install(folder, names, False)


def update_files(paths):
    """Add selected files, retaining other approved recordings."""
    paths = [Path(p) for p in paths]
    if not paths:
        raise ValueError('请选择 WAV 文件。')
    folder = _directory(paths[0].parent)
    names = {p.name for p in paths}
    if (len(names) != len(paths) or not names <= catalog().keys()
            or any(p.parent != folder for p in paths)):
        raise ValueError('请在同一文件夹选择按清单命名的 WAV，文件名不可重复。')
    return _install(folder, names, True)


def _install(folder, names, merge):
    with _LOCK:
        _directory(ROOT, create=True)
        previous = _state()[1]
        old = set(previous.values())
        files = previous.copy() if merge else {}
        stored = sum(_regular(ROOT/(v+'.wav'), MAX_FILE).st_size
                     for key, v in files.items() if key not in names)
        total = 0
        try:
            for name in catalog():
                if name not in names:
                    continue
                try:
                    raw = _read(folder/name, MAX_FILE)
                    total += len(raw)
                    if total > MAX_TOTAL:
                        raise ValueError('整组 WAV 不能超过 1 GiB。')
                    data = _wav(raw)
                    stored += len(data)
                    if stored > MAX_TOTAL:
                        raise ValueError('转换后的整组录音不能超过 1 GiB。')
                except ValueError as exc:
                    raise ValueError(name+'    '+str(exc)) from exc
                digest = _digest(name, data)
                path = ROOT/(digest+'.wav')
                _replace(path, data)
                files[name] = digest
            _publish(False, files)
        except Exception:
            _discard(set(files.values())-old)
            raise
        _discard(old-set(files.values()))
    return tuple(files)


def audio(name, volume=100, rate=1, preview=False):
    """No caller-supplied path. Preview may only be requested by the local desktop UI."""
    enabled, files = _state()
    if not (preview or enabled) or name not in files:
        return None
    digest = files[name]
    try:
        raw = _read(ROOT/(digest+'.wav'), MAX_FILE)
        if _digest(name, raw) == digest:
            return _wav(raw, volume, rate)
    except (OSError, ValueError):
        pass
    return None


def pilot_audio(line, volume=100, rate=1):
    name = _pilot_names().get(line)
    return audio(name, volume, rate) if name else None
