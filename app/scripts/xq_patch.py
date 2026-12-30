"""Fixed bootstrap and transaction engine for portable Windows releases.

Upgrade this file, start.py or the bundled runtime by a full install only.
A patch is signed data. Only paths owned by the signed source or explicitly
added in the signed delta can be replaced. There is no remote script hook.
"""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = bytes.fromhex('c86fdc21eae7a37dcb7e50dbcaab6c53cfc31c8d0f5e111d346fdc8b2a0dd782')
PRODUCT = 'Geang-yy/xingqiao-star-citizen-panel'
DOMAIN = b'XingQiao portable delta manifest / 1\0'
INDEX = 'app/xq-files.json'
BOOT = 'app/scripts/xq_patch.py'
TX = '.xq-pending-v1'
PAIR = {'app/navigation.xq', 'app/scripts/nav_store.py'}
MAX_META, MAX_INDEX = 1 << 20, 4 << 20
MAX_BYTES, MAX_FILES = 512 << 20, 8192
TOKEN = 'XQ_UPDATE_SESSION_V1'
TAGS = re.compile(r'v(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}\Z')
HASH = re.compile(r'[a-f0-9]{64}\Z')
BAD_COMPONENT = re.compile(r'^(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])(?: *\.|$)', re.I)
BAD_PATH = re.compile(r'[\x00-\x1f<>:"\\|?*]')
UNSAFE = '更新文件不完整或校验未通过，请重新下载。'
DIVERGED = '当前安装文件与发行版不一致，请保留本地改动并使用完整包。'
INCOMPATIBLE = '此版本需要完整包，请从发布页下载。'

class UpdateError(Exception):
    """Safe, short status shown by the desktop client."""

def require(ok, message=UNSAFE):
    if not ok:
        raise UpdateError(message)

def version(v):
    require(isinstance(v, str) and TAGS.fullmatch(v))
    return tuple(map(int, v[1:].split('.')))

def stem(base, target):
    require(version(target) > version(base))
    return f'XingQiao-Patch-{base}-to-{target}'

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf8')

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def filehash(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()

def _verify(data, signature):
    # One-shot Ed25519 verification through the same OpenSSL as Python ssl.
    lib = C.CDLL(str(Path(sys.base_prefix) / 'DLLs/libcrypto-3-x64.dll'))
    ptr, size, raw, integer = C.c_void_p, C.c_size_t, C.c_char_p, C.c_int
    def evp(name, result, *params):
        fn = getattr(lib, 'EVP_' + name)
        fn.restype, fn.argtypes = result, params
        return fn
    create = evp('PKEY_new_raw_public_key_ex', ptr, ptr, raw, ptr, raw, size)
    init = evp('DigestVerifyInit', integer, ptr, ptr, ptr, ptr, ptr)
    verify = evp('DigestVerify', integer, ptr, raw, size, raw, size)
    alloc = evp('MD_CTX_new', ptr)
    drop = evp('MD_CTX_free', None, ptr)
    release = evp('PKEY_free', None, ptr)
    key = create(None, b'ED25519', None, PUBLIC, len(PUBLIC))
    ctx = alloc()
    try:
        require(ctx and key and init(ctx, None, None, None, key) == 1)
        require(verify(ctx, signature, len(signature), data, len(data)) == 1,
                '发布签名无效，已阻止更新。')
    finally:
        drop(ctx)
        release(key)

def valid_path(name):
    require(isinstance(name, str) and 0 < len(name) <= 210 and not BAD_PATH.search(name))
    for part in name.split('/'):
        require(part and not part.startswith(('.', ' ')) and not part.endswith((' ', '.'))
                and not BAD_COMPONENT.match(part) and '~' not in part)
    return name

def mutable(name):
    """Only program assets are patchable. Never models, profiles or the bootstrap."""
    key = valid_path(name).casefold()
    require(key not in {BOOT, INDEX, 'app/portable.flag', 'start.py', 'app/scripts/single_instance.py'}
            and (key.startswith(('app/scripts/', 'app/reference/', 'app/gen/', '许可与来源/'))
                 or key in ('app/navigation.xq', 'app/speech-v1.sha256')
                 or ('/' not in key and key.endswith(('.md', '.txt', '.cmd'))))
            and not key.endswith(('.xqv', '.wav', '.log', '.dat', '.tmp', '.p4k', '.pem', '.key', '.ini'))
            and key.split('/')[-1] not in {'hub_config.json', 'pilot-voice.json', 'passphrase.txt'},
            INCOMPATIBLE)

def check_names(names):
    # Reject case collisions, file/directory shadowing and Windows device names.
    paths, dirs = set(), {}
    for name in names:
        key = valid_path(name).casefold()
        require(key not in paths)
        paths.add(key)
        prefix = ''
        for part in name.split('/')[:-1]:
            prefix += ('/' if prefix else '') + part
            require(dirs.setdefault(prefix.casefold(), prefix) == prefix)
    require(paths.isdisjoint(dirs))

def parse(raw):
    try:
        obj = json.loads(raw.decode('utf8'))
        require(isinstance(obj, dict) and canonical(obj) == raw)
        return obj
    except (RecursionError, UnicodeError, ValueError, TypeError) as exc:
        raise UpdateError(UNSAFE) from exc

def signed(raw, base, target):
    require(0 < len(raw) <= MAX_META)
    envelope = parse(raw)
    require(set(envelope) == {'body', 'sig'} and isinstance(envelope['sig'], str)
            and re.fullmatch('[a-f0-9]{128}', envelope['sig']))
    body = envelope['body']
    _verify(DOMAIN + canonical(body), bytes.fromhex(envelope['sig']))
    validate(body, base, target)
    return body

def validate(body, base, target):
    stem(base, target)
    require(isinstance(body, dict) and set(body) == {
        'schema', 'product', 'base', 'target', 'before', 'after', 'sha256', 'bytes', 'write', 'remove'})
    require(type(body['schema']) is int and body['schema'] == 1
            and body['product'] == PRODUCT and body['base'] == base and body['target'] == target)
    require(all(isinstance(body[k], str) and HASH.fullmatch(body[k]) for k in ('before', 'after', 'sha256')))
    require(type(body['bytes']) is int and 0 < body['bytes'] <= MAX_BYTES)
    write, removed = body['write'], body['remove']
    require(isinstance(write, dict) and isinstance(removed, list) and
            0 < len(write) + len(removed) <= MAX_FILES)
    names = [*write, *removed]
    check_names(names)
    for name in names:
        mutable(name)
    require(not PAIR.intersection(names) or PAIR.issubset(write), INCOMPATIBLE)
    require('app/scripts/hub_public.py' in write and not {'app/scripts/xq_updates.py',
            'app/scripts/hub_gui.py', 'app/scripts/hub_public.py'}.intersection(removed))
    total = 0
    for item in write.values():
        require(isinstance(item, list) and len(item) == 2 and type(item[0]) is int and
                0 <= item[0] <= MAX_BYTES and isinstance(item[1], str) and HASH.fullmatch(item[1]))
        total += item[0]
    require(total <= MAX_BYTES)

def derive(raw, plan):
    require(len(raw) <= MAX_INDEX and digest(raw) == plan['before'], DIVERGED)
    before = parse(raw)
    require(set(before) == {'version', 'files'} and before['version'] == plan['base'])
    files = before['files']
    require(isinstance(files, dict) and 1 <= len(files) <= MAX_FILES and
            all(isinstance(v, str) and HASH.fullmatch(v) for v in files.values()))
    check_names([*files, INDEX])
    check_names(list(set(files) | set(plan['write']) | {INDEX}))
    result = files.copy()
    for name in plan['remove']:
        require(name in files)
        del result[name]
    for name, (_, expected) in plan['write'].items():
        require(expected != files.get(name) or name in PAIR)
        result[name] = expected
    updated = canonical({'version': plan['target'], 'files': result})
    require(len(result) <= MAX_FILES and len(updated) <= MAX_INDEX and digest(updated) == plan['after'])
    return files, result, updated

def _info(p):
    try:
        s = p.lstat()
    except FileNotFoundError:
        return None
    require(not stat.S_ISLNK(s.st_mode) and not (getattr(s, 'st_file_attributes', 0) & 0x400), DIVERGED)
    return s

def folder(p, create=False):
    s = _info(p)
    if s is None and create:
        p.mkdir(exist_ok=True)
        s = _info(p)
    require(s and stat.S_ISDIR(s.st_mode), DIVERGED)
    return p

def local(root, name, create=False):
    # Callers supply a checked, fixed root. Never follow directory junctions
    # inside the install or the update cache, even when deleting an old file.
    parts = valid_path(name).split('/')
    current = folder(root)
    for part in parts[:-1]:
        current = current / part
        if create or _info(current):
            folder(current, create)
    f = current / parts[-1]
    s = _info(f)
    require(s is None or (stat.S_ISREG(s.st_mode) and s.st_nlink == 1), DIVERGED)
    return f

def read(p, limit):
    s = _info(p)
    require(s and stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_size <= limit)
    with p.open('rb') as fp:
        raw = fp.read(limit + 1)
    require(len(raw) == s.st_size)
    return raw

def save(p, raw):
    folder(p.parent)
    s = _info(p)
    require(s is None or stat.S_ISREG(s.st_mode))
    fd, name = tempfile.mkstemp(dir=p.parent, prefix='xq-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, p)
    finally:
        Path(name).unlink(missing_ok=True)

def cache(user, root=ROOT, create=False):
    if create:
        user.mkdir(parents=True, exist_ok=True)
    folder(user)
    unit = digest(os.path.normcase(str(root.resolve())).encode('utf8'))[:24]
    return folder(folder(user / 'updates-v1', create) / unit, create)

def cancelled(event):
    if event is not None and event.is_set():
        raise UpdateError('下载已取消。')

def payload(archive, plan, stage=None, cancel=None):
    # Hash the same open handle we use as a ZIP. Never extract archive paths.
    s = _info(archive)
    require(s and stat.S_ISREG(s.st_mode) and s.st_size == plan['bytes'] and s.st_nlink == 1)
    with archive.open('rb') as f:
        h = hashlib.sha256()
        while block := f.read(512 * 1024):
            cancelled(cancel)
            h.update(block)
        require(h.hexdigest() == plan['sha256'])
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            expected = plan['write']
            require(len(z.infolist()) == len(expected) and set(z.namelist()) == set(expected))
            for item in z.infolist():
                require(item.orig_filename == item.filename and not item.is_dir()
                        and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
                        and not (item.flag_bits & 1) and not (item.external_attr & 0x400)
                        and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED))
                length, checksum = expected[item.filename]
                require(item.file_size == length)
                h, count = hashlib.sha256(), 0
                out = local(stage, item.filename, True).open('xb') if stage else None
                try:
                    with z.open(item) as stream:
                        while data := stream.read(256 * 1024):
                            cancelled(cancel)
                            count += len(data)
                            require(count <= length)
                            h.update(data)
                            if out:
                                out.write(data)
                    require(count == length and h.hexdigest() == checksum)
                    if out:
                        out.flush()
                        os.fsync(out.fileno())
                finally:
                    if out:
                        out.close()

def preflight(root, plan, full=True, cancel=None):
    raw = read(local(root, INDEX), MAX_INDEX)
    files, result, updated = derive(raw, plan)
    changes = set(plan['write']) | set(plan['remove'])
    for key in (set(files) | changes if full else changes):
        cancelled(cancel)
        p = local(root, key)
        if key in files:
            require(p.is_file() and filehash(p) == files[key], DIVERGED)
        else:
            require(not p.exists(), '新增文件与本地文件重名，已停止覆盖。')
    return raw, files, result, updated

def _transaction(root):
    return root / TX

def _write_state(work, value):
    save(work / 'state', value.encode('ascii'))

def _state(work):
    return read(work / 'state', 80).decode('ascii') if _info(work / 'state') else ''

def _cleanup(root):
    work = _transaction(root)
    if _info(work) is None:
        return
    folder(work)
    # Never recursively delete a directory just because it has the reserved name.
    if not _info(work / 'owned') or read(work / 'owned', 64) != DOMAIN:
        raise UpdateError('更新工作目录已被占用，请保留其中的文件。')
    require(_state(work) in ('', 'finished', 'restored', 'preparing'))
    for p in work.rglob('*'):
        _info(p)
    require(work.resolve() == root.resolve() / TX)
    # Evacuate the marker atomically so a crash while removing backups
    # cannot strand an otherwise valid installation at its next startup.
    retired = root / (TX + '-done-' + secrets.token_hex(8))
    work.rename(retired)
    require(retired.resolve().parent == root.resolve())
    shutil.rmtree(retired)

def _install(root, raw, plan, archive):
    original, files, result, updated = preflight(root, plan)
    names = [*plan['write'], *plan['remove']]
    before_size = sum((root / k).stat().st_size for k in names if k in files)
    after_size = sum(size for size, _ in plan['write'].values())
    require(shutil.disk_usage(root).free >= before_size + after_size + 16 * 1024**2,
            '星桥所在磁盘空间不足，请清理空间后再更新。')
    work = _transaction(root)
    prepared = Path(tempfile.mkdtemp(prefix=TX + '-init-', dir=root))
    try:
        save(prepared / 'owned', DOMAIN)
        _write_state(prepared, 'preparing')
        prepared.rename(work)
    finally:
        if _info(prepared):
            require(prepared.resolve().parent == root.resolve())
            for f in prepared.iterdir():
                if _info(f) and f.is_file():
                    f.unlink()
            prepared.rmdir()
    save(work / 'manifest', raw)
    save(work / 'before', original)
    old, new = folder(work / 'old', True), folder(work / 'new', True)
    payload(archive, plan, new)
    save(local(new, INDEX, True), updated)
    for k in names:
        if k in files:
            src = local(root, k)
            backup = local(old, k, True)
            with src.open('rb') as src_file, backup.open('xb') as dst_file:
                shutil.copyfileobj(src_file, dst_file, 512 * 1024)
                dst_file.flush()
                os.fsync(dst_file.fileno())
            require(filehash(backup) == files[k], DIVERGED)
    # The signed plan and intact originals are durable before the first change.
    _write_state(work, 'applying')
    for k in names:
        dest = local(root, k, True)
        if k in files:
            require(filehash(dest) == files[k], DIVERGED)
            if k in plan['write']:
                os.replace(local(new, k), dest)
            else:
                dest.unlink()
        else:
            require(not dest.exists(), DIVERGED)
            os.rename(local(new, k), dest)
    os.replace(local(new, INDEX), local(root, INDEX))
    require(read(local(root, INDEX), MAX_INDEX) == updated)
    for k in names:
        dest = local(root, k)
        require(filehash(dest) == result[k] if k in result else not dest.exists())

def _rollback(root):
    work = folder(_transaction(root))
    raw = read(work / 'manifest', MAX_META)
    body = parse(raw)['body']
    plan = signed(raw, body['base'], body['target'])
    original = read(work / 'before', MAX_INDEX)
    files, result, _ = derive(original, plan)
    original_hashes = {**files, INDEX: plan['before']}
    new_hashes = {**result, INDEX: plan['after']}
    old = folder(work / 'old')
    # Idempotent across a power loss during the rollback itself. Do not undo
    # a third-party write that appeared after initial verification.
    for k in [*reversed([*plan['write'], *plan['remove']]), INDEX]:
        dest = local(root, k)
        current = filehash(dest) if dest.is_file() else None
        if current == original_hashes.get(k):
            continue
        require(current == new_hashes.get(k) or current is None, DIVERGED)
        if k == INDEX:
            save(dest, original)
        elif k in files:
            backup = local(old, k)
            require(filehash(backup) == files[k])
            os.replace(backup, local(root, k, True))
        else:
            dest.unlink()
    _write_state(work, 'restored')

def recover(root):
    work = _transaction(root)
    if not _info(work):
        return False
    folder(work)
    require(_info(work / 'owned') and read(work / 'owned', 64) == DOMAIN, DIVERGED)
    state = _state(work)
    interrupted = state == 'applying' or state.startswith('trial-')
    if interrupted:
        _rollback(root)
    _cleanup(root)
    return interrupted

_SESSION = ''

def _lock_name():
    return 'Local\\XingQiao.Update.' + digest(os.path.normcase(str(ROOT)).encode())[:24]

def _user_cache():
    from connection_code import USER_DIR
    return cache(USER_DIR, ROOT, True)

def _result(path, message):
    try:
        save(path / 'result', message.encode('utf8'))
    except (OSError, UpdateError):
        pass

def before_start():
    """Called before any changeable module is imported by start.py."""
    global _SESSION
    work = _transaction(ROOT)
    token = os.environ.pop(TOKEN, '')
    if not _info(work):
        return not token
    folder(work)
    if token:
        require(re.fullmatch('trial-[0-9a-f]{32}', token) and token == _state(work))
        _SESSION = token
        return True
    from single_instance import acquire, release
    lock = acquire(_lock_name())
    if not lock:
        return False  # The update process will start the new instance.
    try:
        if recover(ROOT):
            _result(_user_cache(), '上次更新未完成，已恢复更新前的文件。')
        return True
    finally:
        release(lock)

def check_version(current):
    if _SESSION or _info(ROOT / INDEX):
        data = parse(read(local(ROOT, INDEX), MAX_INDEX))
        require(data.get('version') == current, DIVERGED)

def confirm_start():
    # Reaching Tk's event loop proves more than simply starting pythonw.
    if _SESSION:
        work = _transaction(ROOT)
        require(_state(work) == _SESSION)
        _write_state(work, 'finished')

def _wait_for_exit(pid):
    kernel = C.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [C.c_uint32, C.c_int, C.c_uint32]
    kernel.OpenProcess.restype = C.c_void_p
    kernel.CloseHandle.argtypes = [C.c_void_p]
    kernel.WaitForSingleObject.argtypes = [C.c_void_p, C.c_uint32]
    kernel.WaitForSingleObject.restype = C.c_uint32
    proc = kernel.OpenProcess(0x00100000, 0, pid)
    if not proc:
        # The parent may have exited between Popen and OpenProcess.
        return C.get_last_error() == 87
    try:
        return kernel.WaitForSingleObject(proc, 45000) == 0
    finally:
        kernel.CloseHandle(proc)

def _launch(token='', check=False):
    exe = ROOT / ('runtime/python.exe' if check else 'runtime/pythonw.exe')
    env = os.environ.copy()
    env.pop(TOKEN, None)
    if token:
        env[TOKEN] = token
    command = [str(exe), '-I', '-B', str(ROOT / 'start.py')]
    options = dict(cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    if check:
        # Avoid touching the real settings, tray, devices or launch preferences.
        with tempfile.TemporaryDirectory() as tmp:
            env.update(LOCALAPPDATA=tmp, APPDATA=tmp, TEMP=tmp, TMP=tmp)
            result = subprocess.run([*command, '--check'], timeout=75, **options)
            require(result.returncode == 0, '新版本启动检查失败。')
        return
    return subprocess.Popen(command, **options)

def _trial(token):
    proc = _launch(token)
    work = _transaction(ROOT)
    deadline = time.monotonic() + 90
    while proc.poll() is None and time.monotonic() < deadline:
        if _state(work) == 'finished':
            return
        time.sleep(0.2)
    if _state(work) == 'finished':
        return
    if proc.poll() is None:
        # Only the as-yet uninitialized process that we just spawned.
        proc.terminate()
        proc.wait(timeout=10)
    raise UpdateError('新版控制中心未能正常启动。')

def forget(where, base, target):
    ident = stem(base, target)
    for name in ('ready', ident + '.zip', ident + '.json'):
        try:
            local(where, name).unlink(missing_ok=True)
        except (OSError, UpdateError):
            pass

def _worker(base, target, pid):
    from single_instance import acquire, release
    name = stem(base, target)
    where = _user_cache()
    if not _wait_for_exit(pid):
        _result(where, '星桥仍在运行，未更改文件，请稍后再试。')
        return 1
    guard = acquire(_lock_name())
    if not guard:
        return 1
    mutex = None
    try:
        mutex = acquire()
        if not mutex:
            _result(where, '已有星桥实例在运行，未更改文件。')
            return 1
        work = _transaction(ROOT)
        try:
            require(not _info(work), '上次更新尚未恢复，请先重新启动。')
            raw = read(local(where, name + '.json'), MAX_META)
            plan = signed(raw, base, target)
            _install(ROOT, raw, plan, local(where, name + '.zip'))
            token = 'trial-' + secrets.token_hex(16)
            _write_state(work, token)
            _launch(token, check=True)
            release(mutex)
            mutex = None
            _result(where, '已更新到 ' + target + '。')
            _trial(token)
        except Exception as exc:
            message = str(exc) if isinstance(exc, UpdateError) else '文件可能正被占用或磁盘不可写。'
            if _info(work) and _state(work) == 'finished':
                return 0
            try:
                restored = recover(ROOT)
            except Exception:
                _result(where, '恢复未完成，请关闭占用程序并重启星桥。')
                C.windll.user32.MessageBoxW(0, '更新遇到问题。请先关闭占用文件的程序，重新启动星桥以恢复。'
                    '\n请保留原目录和 .xq-pending-v1 文件夹。', '星桥 · 更新', 16)
                return 2
            _result(where, ('已恢复旧版。' if restored else '未安装更新。') + message)
            forget(where, base, target)
            release(mutex)
            mutex = None
            _launch()
            return 1
        forget(where, base, target)
        _cleanup(ROOT)
        return 0
    finally:
        release(mutex)
        release(guard)

if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] != '--apply':
        sys.exit(2)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(_worker(sys.argv[2], sys.argv[3], int(sys.argv[4])))
