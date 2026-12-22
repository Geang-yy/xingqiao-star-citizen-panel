"""One read-only telemetry check on the local game endpoint. No game actions."""
from dataclasses import dataclass
import queue
import socket
import threading
import time

import grpc
import connection_code as codes
from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc


@dataclass(frozen=True, slots=True)
class Result:
    port: str
    code: str
    data: str
    hint: str
    tone: str = 'warn'
    reconnect: bool = False


# A transport error does not establish whether the passphrase is correct.
FAILURES = {
    grpc.StatusCode.UNAUTHENTICATED: Result('已连通', '被拒绝', '未检查',
        '游戏拒绝了连接代码。请从游戏重新复制，粘贴后再验证。', 'error'),
    grpc.StatusCode.PERMISSION_DENIED: Result('已连通', '权限受限', '未检查',
        '游戏拒绝访问。请检查游戏内的遥测权限，暂时无法确认代码。'),
    grpc.StatusCode.RESOURCE_EXHAUSTED: Result('已连通', '暂时限流', '未检查',
        '游戏暂时限制了验证请求。请等 5 秒再试，无需更换代码。'),
    grpc.StatusCode.UNAVAILABLE: Result('已连通', '未验证', '未检查',
        '端口可达，遥测服务暂不可用。请确认游戏已启用遥测并生成连接代码。'),
    grpc.StatusCode.DEADLINE_EXCEEDED: Result('已连通', '未验证', '未检查',
        '端口可达，但遥测接口响应超时。请稍后再试。'),
    grpc.StatusCode.UNIMPLEMENTED: Result('已连通', '未验证', '未检查',
        '此端口不支持当前遥测接口。请核对游戏和星桥版本。'),
}
UNKNOWN = Result('未确认', '未验证', '未检查', '本次验证未完成，请稍后重试。')
BUSY = Result('待重试', '未验证', '未检查', '刚刚验证过，请稍候再试。')


def _probe(hub, typed, cancel):
    # Match TelemetryHub's local-only policy, including test servers on ephemeral ports.
    host, _, port = hub.target.rpartition(':')
    host = {'localhost':'127.0.0.1', '[::1]':'::1', '127.0.0.1':'127.0.0.1'}.get(host)
    if not host or not port.isascii() or not port.isdecimal() or not 0 < int(port) < 65536:
        return Result('地址无效', '未验证', '未检查', '只允许验证本机遥测端口。', 'error')
    try:
        with socket.create_connection((host, int(port)), timeout=1.5):
            pass
    except TimeoutError:
        return Result('连接超时', '未验证', '未检查',
                      '本机遥测端口未响应。请启动游戏并确认已开启 Game Telemetry。', 'error')
    except OSError:
        return Result('未连通', '未验证', '未检查',
                      '无法连接本机遥测端口。请启动游戏并确认已开启 Game Telemetry。', 'error')
    if cancel.is_set():
        return UNKNOWN
    try:
        secret = typed if typed else hub.read_passphrase()
        if not secret:
            return Result('已连通', '未读取到', '未检查', '未读取到已存代码。请粘贴游戏内的连接代码。')
        secret = codes.validate(secret)
    except (OSError, ValueError):
        return Result('已连通', '读取异常', '未检查', '无法读取有效代码。请重新复制游戏内的单行连接代码。')
    # A bounded unary RPC checks the same authorization as the main stream.
    # Do not open a second stream, write the candidate or change live subscriptions.
    try:
        address = f'[{host}]:{int(port)}' if ':' in host else f'{host}:{int(port)}'
        with grpc.insecure_channel(address, options=(('grpc.enable_http_proxy', 0),
                                                    ('grpc.enable_retries', 0))) as channel:
            stub = api_pb2_grpc.GameTelemetryServiceStub(channel)
            if cancel.is_set():
                return UNKNOWN
            stub.ListTriggerableActions(api_pb2.ListTriggerableActionsRequest(),
                metadata=(('authorization','Bearer '+secret),), timeout=2.5)
    except grpc.RpcError as exc:
        # Never forward server details, metadata or exception text to the UI.
        return FAILURES.get(exc.code(), Result('已连通', '未验证', '未检查',
                                                '遥测接口返回异常，无法确认代码。请稍后重试。'))
    if typed:
        return Result('已连通', '已通过', '待连接',
                      '新代码验证通过。点击「保存并连接」后生效。', 'ok')
    snap = hub.snapshot()
    if snap.get('fresh') and snap.get('status') == 'CONNECTED':
        return Result('已连通', '已通过', '接收中',
                      '已存代码有效，星桥正在接收游戏遥测。', 'ok')
    stale = snap.get('status') == 'CONNECTED'
    return Result('已连通', '已通过', '已过期' if stale else '等待数据',
                  '已存代码有效，暂未收到新数据。进入游戏后仍无更新，可点「重新连接」。',
                  reconnect=True)


class Checker:
    """Serialize manual requests, including across rapidly reopened dialogs."""
    def __init__(self):
        self.lock = threading.Lock()
        self.next_check = 0.

    def check(self, hub, typed, cancel):
        if not self.lock.acquire(blocking=False):
            return BUSY
        try:
            if time.monotonic() < self.next_check:
                return BUSY
            try:
                result = _probe(hub, typed, cancel)
            except Exception:
                result = UNKNOWN
            delay = 5 if result is FAILURES[grpc.StatusCode.RESOURCE_EXHAUSTED] else 1.5
            self.next_check = time.monotonic() + delay
            return result
        finally:
            self.lock.release()

    def start(self, hub, typed):
        # No Tk objects or callbacks cross the worker boundary.
        responses = queue.SimpleQueue()
        cancel = threading.Event()
        def run():
            result = self.check(hub, typed, cancel)
            if not cancel.is_set():
                responses.put((result, self.next_check))
        threading.Thread(target=run, name='telemetry-check', daemon=True).start()
        return responses, cancel


checker = Checker()
