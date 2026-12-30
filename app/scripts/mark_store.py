"""Small, local-only list of named Star Citizen surface markers. No flight track."""
import base64
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading

_BODY = re.compile(r'(?:nyx1|stanton1[a-d]?|stanton2[a-c]|stanton3[ab]?|stanton4[a-c]?|pyro[1-46]|pyro5[a-f])\Z')
_LIMIT = 24


def checked(data):
    if len(data) > 6000:
        raise ValueError('oversize')
    points = json.loads(data.decode('utf-8'))
    if not isinstance(points, list) or len(points) > _LIMIT:
        raise ValueError('invalid markers')
    for p in points:
        if not isinstance(p, dict) or set(p) != {'body', 'title', 'lon', 'lat'}:
            raise ValueError('fields')
        if not isinstance(p['body'], str) or not _BODY.fullmatch(p['body']):
            raise ValueError('body')
        for key, limit in [('lon', 180), ('lat', 90)]:
            n = p[key]
            if type(n) not in (float, int) or not math.isfinite(n) or abs(n) > limit:
                raise ValueError('coordinate')
        title = p['title']
        if not isinstance(title, str) or not title.strip() or len(title)>18 or not title.isprintable():
            raise ValueError('name')
    return json.dumps(points, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


class MarkStore:
    def __init__(self):
        self.path = Path(os.environ.get('LOCALAPPDATA',Path.home()))/'XingQiaoPanel'/'share'/'surface-marks-v1.json'
        self.lock = threading.Lock()

    def read(self):
        with self.lock:
            try:
                with self.path.open('rb') as f:
                    return checked(f.read(6001))
            except FileNotFoundError:
                return b'[]'

    def write(self, raw):
        if not isinstance(raw, str) or not (0 < len(raw) <= 8000):
            raise ValueError('size')
        data = checked(base64.b64decode(raw, validate=True))
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False)
            try:
                with temp:
                    temp.write(data)
                    temp.flush()
                    os.fsync(temp.fileno())
                os.replace(temp.name, self.path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
