"""Small binary WebSocket transport for the native squad client and loopback relay.
Only the v1 subprotocol is negotiated. No cookies, browser sessions, text or extensions.
"""
import asyncio
import base64
import hashlib
import ipaddress
import os
import ssl
import struct
from urllib.parse import urlsplit
from squad_wire import ROUTE

PROTO = 'xq-squad-v1-26'
MAGIC = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
MAX_FRAME = 512


def accept_nonce(key):
    return base64.b64encode(hashlib.sha1(key + MAGIC, usedforsecurity=False).digest())


async def headers(reader):
    raw = await reader.readuntil(b'\r\n\r\n')
    if len(raw) > 8192:
        raise ValueError('headers')
    first, *fields = raw[:-4].split(b'\r\n')
    result = {}
    for row in fields:
        k, _, v = row.partition(b':')
        k = k.lower()
        if not _ or not k or k in result:
            raise ValueError('header')
        result[k] = v.strip()
    return first, result


def upgraded(h):
    return (h.get(b'upgrade', b'').lower() == b'websocket' and
            b'upgrade' in [x.strip().lower() for x in h.get(b'connection', b'').split(b',')] and
            h.get(b'sec-websocket-protocol') == PROTO.encode())


async def accept(reader, writer, forwarded):
    first, h = await headers(reader)
    if (first != b'GET ' + ROUTE.encode() + b' HTTP/1.1' or not upgraded(h)
        or b'origin' in h or b'cookie' in h or b'authorization' in h
        or h.get(b'sec-websocket-version') != b'13' or not h.get(b'host')
        or b'transfer-encoding' in h or h.get(b'content-length', b'0') != b'0'):
        writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        await writer.drain()
        raise ValueError('native clients only')
    key = h.get(b'sec-websocket-key', b'')
    if len(base64.b64decode(key, validate=True)) != 16:
        raise ValueError('bad nonce')
    addr = ipaddress.ip_address(writer.get_extra_info('peername')[0])
    if not addr.is_loopback:
        raise ValueError('loopback only')
    if forwarded:
        addr = ipaddress.ip_address(h.get(b'x-real-ip', b'').decode('ascii'))
    writer.write(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                 b'Sec-WebSocket-Protocol: ' + PROTO.encode() + b'\r\nSec-WebSocket-Accept: '
                 + accept_nonce(key) + b'\r\nX-XQ-Squad: parts1\r\nX-XQ-Vitals: meters1\r\n\r\n')
    await writer.drain()
    return Socket(reader, writer, False), str(addr)


async def connect(host, port=443, *, context=None, proxy=None):
    """Plain transport is restricted to the local offline test harness."""
    local = host == '127.0.0.1' and context is None
    if local:
        proxy = None
    elif context is None:
        context = ssl.create_default_context()
    if context is not None and (not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED):
        raise ValueError('certificate verification required')
    writer = None
    try:
        if proxy:
            url = urlsplit(proxy)
            if url.scheme != 'http' or url.hostname not in ('127.0.0.1','localhost','::1') or not url.port:
                raise ValueError('local HTTP proxy required')
            reader, writer = await asyncio.open_connection(url.hostname, url.port, limit=8192)
            target = f'{host}:{port}'
            writer.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode('ascii'))
            await writer.drain()
            line, _ = await headers(reader)
            if not line.startswith((b'HTTP/1.1 200 ', b'HTTP/1.0 200 ')):
                raise ConnectionError('proxy')
            await writer.start_tls(context, server_hostname=host, ssl_handshake_timeout=6)
        else:
            reader, writer = await asyncio.open_connection(host, port, ssl=context, limit=8192)
        key = base64.b64encode(os.urandom(16))
        writer.write(f'GET {ROUTE} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                     f'Sec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: {PROTO}\r\n'
                     f'Sec-WebSocket-Key: {key.decode()}\r\n\r\n'.encode('ascii'))
        await writer.drain()
        line, h = await headers(reader)
        if line.startswith((b'HTTP/1.1 429 ', b'HTTP/1.1 503 ')):
            raise Busy('retry later')
        if not (line.startswith(b'HTTP/1.1 101 ') and upgraded(h)
                and h.get(b'sec-websocket-accept') == accept_nonce(key)
                and b'sec-websocket-extensions' not in h):
            raise ConnectionError('upgrade')
        sock = Socket(reader, writer, True)
        # Old relays return no feature header. Stay strictly on 24-byte states there.
        sock.parts = h.get(b'x-xq-squad') == b'parts1'
        sock.vitals = sock.parts and h.get(b'x-xq-vitals') == b'meters1'
        return sock
    except BaseException:
        if writer:
            writer.close()
        raise


class Busy(ConnectionError):
    pass


def masked(raw, key):
    return bytes(v ^ key[i & 3] for i, v in enumerate(raw))


class Socket:
    def __init__(self, reader, writer, client):
        self.reader, self.writer, self.client = reader, writer, client
        self.closing = self.peer_closed = False

    async def send(self, data, op=2):
        n = len(data)
        if n > MAX_FRAME or (op >= 8 and n > 125):
            raise ValueError('size')
        header = bytes((128 | op, (128 if self.client else 0) | min(n, 126)))
        if n >= 126:
            header += struct.pack('!H', n)
        if self.client:
            key = os.urandom(4)
            data = key + masked(data, key)
        self.writer.write(header + data)
        async with asyncio.timeout(2):
            await self.writer.drain()

    async def receive(self):
        read = self.reader.readexactly
        buf = bytearray()
        started = False
        for _ in range(12):
            a, b = await read(2)
            op, n = a & 15, b & 127
            if (a & 112 or bool(b & 128) == self.client or op not in (0, 2, 8, 9, 10)
                or n == 127 or (op >= 8 and (not a & 128 or n >= 126))):
                raise ValueError('frame')
            if n == 126:
                n, = struct.unpack('!H', await read(2))
                if n < 126:
                    raise ValueError('length')
            if n > MAX_FRAME:
                raise ValueError('size')
            key = await read(4) if not self.client else None
            raw = await read(n)
            data = masked(raw, key) if key else raw
            if op == 8:
                self.peer_closed = True
                if not self.closing:
                    self.closing = True
                    await self.send(b'\x03\xe8', 8)
                raise ConnectionError('closed')
            if op == 9:
                await self.send(data, 10)
                continue
            if op == 10:
                continue
            if (op == 2) == started or len(buf) + len(data) > MAX_FRAME:
                raise ValueError('fragment')
            started = True
            buf.extend(data)
            if a & 128:
                return bytes(buf)
        raise ValueError('too many fragments')

    async def close(self):
        if not self.writer.is_closing() and not self.closing:
            self.closing = True
            try:
                async with asyncio.timeout(.20):
                    await self.send(b'\x03\xe8', 8)
                    while not self.peer_closed:
                        await self.receive()
            except (OSError, EOFError, ValueError):
                pass
        self.writer.close()
        try:
            async with asyncio.timeout(1):
                await self.writer.wait_closed()
        except OSError:
            pass
