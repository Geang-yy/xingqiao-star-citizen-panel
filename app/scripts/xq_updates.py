"""GitHub release client. The UI opts into downloads, installation always needs consent."""
import http.client
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import xq_patch as patch
from xq_patch import UpdateError, require

RELEASES = 'https://github.com/' + patch.PRODUCT + '/releases/download/'
HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com',
         'github-releases.githubusercontent.com'}

def _trusted(url):
    parts = urllib.parse.urlsplit(url)
    require(parts.scheme == 'https' and parts.netloc.lower() in HOSTS and not parts.fragment,
            '下载地址异常，已停止更新。')

class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 4

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _trusted(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _open(url):
    _trusted(url)
    request = urllib.request.Request(url, headers={'User-Agent': 'XingQiao-Update/1',
                                                    'Accept-Encoding': 'identity'})
    return urllib.request.build_opener(ReleaseRedirect).open(request, timeout=12)

def _get(url, limit, cancel, progress=None, output=None):
    patch.cancelled(cancel)
    started = time.monotonic()
    data = bytearray()
    count = 0
    with _open(url) as response:
        _trusted(response.geturl())
        require(response.status == 200 and response.headers.get('Content-Encoding', 'identity') == 'identity')
        size = response.headers.get('Content-Length')
        if size is not None:
            require(size.isdecimal() and len(size) <= 12 and 0 < int(size) <= limit)
            if output is not None:
                require(int(size) == limit)
        if progress:
            progress(0, limit)
        while True:
            patch.cancelled(cancel)
            require(time.monotonic() - started < (2700 if output else 60), '下载超时，请稍后重试。')
            chunk = response.read1(min(128 * 1024, limit - count + 1))
            if not chunk:
                break
            count += len(chunk)
            require(count <= limit)
            if output is not None:
                output.write(chunk)
            else:
                data.extend(chunk)
            if progress:
                progress(count, limit)
        require(count > 0 and (size is None or int(size) == count))
        if output is not None:
            require(count == limit)
    return bytes(data)

class Updater:
    def __init__(self, base, user_dir):
        self.base = base
        self.user = Path(user_dir)
        self.root = patch.ROOT

    def notice(self):
        try:
            message = patch.local(patch.cache(self.user, self.root), 'result')
            text = patch.read(message, 768).decode('utf8')
            message.unlink()
            return text
        except (OSError, ValueError, UpdateError):
            return ''

    def _ready(self, where):
        tag = patch.read(patch.local(where, 'ready'), 32).decode('ascii')
        name = patch.stem(self.base, tag)
        raw = patch.read(patch.local(where, name + '.json'), patch.MAX_META)
        info = patch.signed(raw, self.base, tag)
        require(patch.local(where, name + '.zip').stat().st_size == info['bytes'])
        return tag

    def ready(self):
        try:
            return self._ready(patch.cache(self.user, self.root))
        except (OSError, ValueError, UpdateError, AttributeError):
            return ''

    def download(self, tag, progress, cancel):
        try:
            self._download(tag, progress, cancel)
        except UpdateError:
            raise
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 404:
                raise UpdateError('此版本暂无适配的增量包，可下载完整包。') from exc
            raise UpdateError('发布服务器暂不可用，请稍后重试。') from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as exc:
            raise UpdateError('连接中断，请检查网络后重试。') from exc
        except (zipfile.BadZipFile, ValueError, RuntimeError, AttributeError) as exc:
            raise UpdateError(patch.UNSAFE) from exc
        except OSError as exc:
            raise UpdateError('无法读取或保存更新，请检查磁盘空间和目录权限。') from exc

    def _download(self, tag, progress, cancel):
        name = patch.stem(self.base, tag)
        endpoint = RELEASES + tag + '/' + name
        require((self.root / patch.INDEX).is_file(), patch.INCOMPATIBLE)
        raw = _get(endpoint + '.json', patch.MAX_META, cancel)
        plan = patch.signed(raw, self.base, tag)
        patch.preflight(self.root, plan, full=False, cancel=cancel)
        where = patch.cache(self.user, self.root, True)
        previous = self.ready()
        require(shutil.disk_usage(where).free >= plan['bytes'] + (8 << 20), '下载所需磁盘空间不足。')
        with tempfile.TemporaryDirectory(dir=where, prefix='fetch-') as temp:
            partial = Path(temp) / 'patch.part'
            with partial.open('xb') as f:
                _get(endpoint + '.zip', plan['bytes'], cancel, progress, f)
                f.flush()
                os.fsync(f.fileno())
            patch.payload(partial, plan, cancel=cancel)
            patch.cancelled(cancel)
            # Keep any earlier verified choice until its replacement is complete.
            patch.save(patch.local(where, name + '.json'), raw)
            os.replace(partial, patch.local(where, name + '.zip'))
            patch.save(patch.local(where, 'ready'), tag.encode('ascii'))
        if previous and previous != tag:
            old = patch.stem(self.base, previous)
            for suffix in ('.zip', '.json'):
                try:
                    patch.local(where, old + suffix).unlink(missing_ok=True)
                except (OSError, UpdateError):
                    pass

    def install(self, tag):
        # No shell, elevation, remote arguments, or downloaded installer.
        # The local bootstrap re-checks the entire cache after this process exits.
        try:
            require(self.ready() == tag and tag, '更新包已不可用，请重新下载。')
            require(not patch._info(self.root / patch.TX), '请先重启星桥以恢复上次更新。')
            exe = patch.local(self.root, 'runtime/pythonw.exe')
            worker = patch.local(self.root, patch.BOOT)
            require(exe.is_file() and worker.is_file() and Path(sys.base_prefix).resolve() == exe.parent,
                    patch.INCOMPATIBLE)
            subprocess.Popen([str(exe), '-I', '-B', str(worker), '--apply', self.base, tag, str(os.getpid())],
                             cwd=self.root, creationflags=subprocess.CREATE_NO_WINDOW,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise UpdateError('无法启动更新程序，星桥将保持运行。') from exc
