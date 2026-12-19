"""多屏控制中心的本地配置（无口令，按设备稳定哈希 ID 记忆）。"""
import json
import os
import tempfile
import threading
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent
from connection_code import USER_DIR,PORTABLE
DEFAULT_PATH = (USER_DIR if PORTABLE else PROJ) / 'hub_config.json'


class HubConfig:
    def __init__(self, path=None):
        self.path = Path(path) if path else DEFAULT_PATH
        self._lock = threading.RLock()
        self.data = self._load()

    def _load(self):
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(raw, dict):
                raw = {}
        except Exception:
            raw = {}
        devs = raw.get('devices')
        if not isinstance(devs, dict):
            devs = {}
        safe = {}
        for uid, row in devs.items():
            if not isinstance(row, dict):
                continue
            clean = {k: row[k][:n] for k,n in (('alias',40),('page',60),('model',40))
                     if isinstance(row.get(k), str) and row[k].strip()}
            if row.get('mode') in ('scenes','common'):
                clean['mode'] = row['mode']
            clean['follow'] = row.get('follow') is True
            safe[uid] = clean
        import re
        ports = raw.get('port_bindings')
        routes = {k:v for k,v in ports.items() if re.fullmatch('sn:[a-f0-9]{12}',k)
                  and isinstance(v,str) and (v == '' or re.fullmatch('port:[a-f0-9]{12}',v))} if isinstance(ports,dict) else {}
        return {'version': 1, 'devices': safe, 'port_bindings':routes}

    def routed_id(self, serial_hash, port_hash, duplicate, owner):
        # A collision stays recorded even after one twin is removed. Preserve the
        # first live session without re-opening its device or changing its ID.
        with self._lock:
            routes=self.data['port_bindings']
            if duplicate and serial_hash not in routes:
                routes[serial_hash]=owner
                try:
                    self._save_locked()
                except OSError:
                    print('无法保存重复序列号的端口分配。',flush=True)
            if serial_hash not in routes or routes[serial_hash]==port_hash:
                return serial_hash
            return port_hash

    def _save_locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(prefix='.hub-config-', dir=str(self.path.parent))
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            tmp = None
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    def device(self, identity, spec, default_page):
        with self._lock:
            d = self.data['devices'].get(identity)
            d = dict(d) if isinstance(d, dict) else {}
        out = {
            'alias': str(d.get('alias') or (spec['name'] + ' ' + identity[-4:])),
            'mode': d.get('mode') if d.get('mode') in ('scenes', 'common') else 'scenes',
            'page': str(d.get('page') or default_page),
            'follow': bool(d.get('follow', False)),
            'model': str(d.get('model') or spec['id']),
        }
        return out

    def update(self, identity, **fields):
        """Only whitelisted, non-secret fields can be persisted."""
        clean = {}
        with self._lock:
            cur = self.data['devices'].get(identity)
            cur = dict(cur) if isinstance(cur, dict) else {}
            if 'alias' in fields:
                clean['alias'] = str(fields['alias'] or '').strip()[:40] or '设备'
            if 'mode' in fields and fields['mode'] in ('scenes', 'common'):
                clean['mode'] = fields['mode']
            if 'page' in fields and fields['page']:
                clean['page'] = str(fields['page'])[:60]
            if 'follow' in fields:
                clean['follow'] = bool(fields['follow'])
            if 'model' in fields and fields['model']:
                clean['model'] = str(fields['model'])[:40]
            cur.update(clean)
            prev = self.data['devices'].get(identity)
            self.data['devices'][identity] = cur
            try:
                self._save_locked()
            except Exception:
                if prev is None:
                    self.data['devices'].pop(identity, None)
                else:
                    self.data['devices'][identity] = prev
                raise
            return dict(cur)

    def all(self):
        with self._lock:
            return {k: dict(v) for k, v in self.data['devices'].items()}
