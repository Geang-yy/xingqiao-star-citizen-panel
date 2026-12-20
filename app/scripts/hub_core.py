"""多屏中文控制中心核心：共享遥测/动作通道 + 逐台独立设备会话。

不启动游戏、不写固件、配置不含口令。离线测试用假 DeviceManager 与本地
mock gRPC；GUI 只读 snapshot() 并调用设置方法。
"""
import hashlib
import os
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

import grpc

PROJ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJ / 'gen'))
sys.path.insert(0, str(PROJ / 'StreamDock-Device-SDK-main' / 'Python-SDK' / 'src'))

import mk2_pages as M
from mk2_pages import (PanelState, ALL_PAGES, DEFAULT_PAGE, event_is_stale,
                       STALE_FRAME_SECONDS, DANGEROUS_ACTIONS,
                       VEHICLE_PAGES as LEGACY_VEHICLE_PAGES,
                       feedback_from_status, feedback_from_rpc_code,
                       emote_action as legacy_emote_action)
from deck_panel import (ProfilePanel, VEHICLE_PAGES as PROFILE_VEHICLE_PAGES,
                        action_needs_vehicle, ARM_TIMEOUT)
from deck_profiles import load_profile
from deck_devices import (device_spec_for, key_to_sdk, input_to_key,
                          key_count, unsupported_label)
from deck_i18n import page_cn as profile_page_cn
from panel_zh import render_visual
from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc
from StreamDock.DeviceManager import DeviceManager
from hub_config import HubConfig


from connection_code import read_code as read_passphrase, PORTABLE, USER_DIR
def _safe_attr(dev, name):
    try:
        v = getattr(dev, name, None)
        if callable(v):
            v = v()
        return str(v or '').strip()
    except Exception:
        return ''


class HubProfilePanel(ProfilePanel):
    """ProfilePanel with its internal scene auto-switch disabled; the hub owns
    follow mode so per-device manual / follow choices are respected."""
    def _scene_update(self, status, frame, fresh):
        return


def _label_for(spec, name):
    if name == 'Common':
        return '常用'
    if spec.get('legacy'):
        return M.page_cn(name)
    return profile_page_cn(name)


def default_scene_page(spec):
    if spec.get('legacy'):
        return DEFAULT_PAGE
    p = load_profile(spec['profile'])
    return p['pages'][0]['name'] if p['pages'] else 'Common'


def scene_page_names(spec):
    if spec.get('legacy'):
        return list(ALL_PAGES)
    return [pg['name'] for pg in load_profile(spec['profile'])['pages']]


def page_choices(spec, mode):
    if mode == 'common':
        return [('Common', '常用')]
    return [(n, _label_for(spec, n)) for n in scene_page_names(spec)]


def _panel_page_names(panel):
    if isinstance(panel, PanelState):
        return list(ALL_PAGES)
    return list(getattr(panel, 'page_names', [getattr(panel, 'page', '')]))


def _panel_set_page(panel, target):
    if target not in _panel_page_names(panel) or (getattr(panel, 'page', None) == target and not panel.menu_open):
        return panel.page == target
    try:
        panel._set_page(target)
    except Exception:
        return False
    return getattr(panel, 'page', None) == target


def _panel_is_common(panel):
    return bool(getattr(panel, 'common_mode', False))


def identity_for_device(dev, spec, allow_serial=True):
    """Stable non-reversible short ID. Never expose/store raw serial/path."""
    serial = (_safe_attr(dev, 'get_serial_number') or _safe_attr(dev, 'serial_number')) if allow_serial else ''
    path = _safe_attr(dev, 'getPath') or _safe_attr(dev,'path')
    if serial:
        base, kind = 'sn:' + serial, 'sn'
    elif path:
        base, kind = 'port:' + path, 'port'
    else:
        base = 'local:%s:%s:%s' % (type(dev).__name__,
                                   getattr(dev, 'vendor_id', ''), getattr(dev, 'product_id', ''))
        kind = 'local'
    return kind + ':' + hashlib.sha256((spec['id']+'|'+base).encode('utf-8', 'replace')).hexdigest()[:12], kind


def scene_for_frame(frame):
    """Return (scene_key, target_page_or_None) for follow mode."""
    if frame is None:
        return None, None
    try:
        if not frame.HasField('vehicle'):
            return 'foot', 'On Foot'
        op = 0
        if frame.HasField('actor') and frame.actor.HasField('state'):
            st = frame.actor.state
            if st.HasField('operator_mode'):
                op = int(st.operator_mode)
        if op == 7:
            return f'veh-{op}', 'Mining'
        if op == 11:
            return f'veh-{op}', 'Salvage'
        if op == 6:
            return f'veh-{op}', 'Scanning'
        if op in (3, 4, 5):
            return f'veh-{op}', 'Ship'
        return f'veh-{op}', 'Flight'
    except Exception:
        return None, None


def _carry_contract(frame, previous):
    # ActorContract.details is sent once per revision, sometimes a few frames late.
    # Only complete an incoming frame before it becomes visible to hub consumers.
    if (previous is None or frame.header.sequence < previous.header.sequence
            or frame.game.state in (1, 2) or previous.game.state in (1, 2)):
        return
    state = frame.actor.state
    if not state.HasField('tracked_contract'):
        return
    task = state.tracked_contract
    old = previous.actor.state.tracked_contract
    if (not task.HasField('details') and task.revision == old.revision
            and old.HasField('details')):
        task.details.CopyFrom(old.details)


class TelemetryHub:
    """One TelemetryStream subscription and one shared TriggerGameAction channel."""
    def __init__(self, target=None, passphrase_reader=None, action_timeout=3.0):
        self.target = target or '127.0.0.1:2942'
        if self.target.rsplit(':',1)[0] not in ('127.0.0.1','localhost','[::1]'):raise ValueError('仅支持本机遥测')
        self.read_passphrase = passphrase_reader or read_passphrase
        self.action_timeout = action_timeout
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self.status = 'CONNECTING'
        self.latest = None
        self.last_frame = 0.0
        self.last_progress = 0.0
        self._recent = {}
        from flight_log import LogReader
        self.log_reader = LogReader(self.snapshot)
        self.actions = set()
        self.holdable = set()
        self.generation = 0
        self.stream_connections = 0
        self.action_channel = None
        self.action_stub = None
        self._started = False

    def _track_impacts(self, frame, now):
        # Read every stream frame. A short HIT light can fall between two HTTP polls.
        # Health or shield loss alone never establishes the cause.
        v = frame.vehicle.state
        old = self.latest
        prev = old.vehicle.state if old is not None else None
        if (prev is None or now - self.last_progress > STALE_FRAME_SECONDS
                or frame.header.sequence <= old.header.sequence
                or not (v.class_name or v.name)
                or (v.class_name, v.name) != (prev.class_name, prev.name)):
            self._recent.clear()
            prev = None
        if frame.HasField('game') and frame.game.state in (1, 2):
            self._recent.clear()
            return
        hit = v.annunciators.hit
        if 3 <= hit <= 6:
            self._recent['hit'] = (now, hit)
        for field, key in (('health', 'hp'), ('shields', 'shield')):
            if not v.HasField(field):
                self._recent.pop(key, None)
            elif prev is not None and prev.HasField(field):
                before, after = ((prev.health, v.health) if key == 'hp'
                                 else (prev.shields.level, v.shields.level))
                if 0 <= after < before <= 1 and before - after >= .0001:
                    self._recent[key] = (now, True)

    def _set(self, *, status=None, latest=None, clear_actions=False):
        with self._lock:
            if status is not None and status != self.status:
                self.status = status
                self.generation += 1
                self._recent.clear()
            if latest is not None:
                if self.latest is None or latest.header.sequence!=self.latest.header.sequence:
                    now = time.monotonic()
                    self._track_impacts(latest, now)
                    self.log_reader.rec.event_frame(latest,now)
                    self.last_progress = now
                self.latest = latest
                self.last_frame = time.monotonic()
            if clear_actions:
                self.actions = set()

    def current_generation(self):
        with self._lock:
            return self.generation

    def snapshot(self):
        with self._lock:
            now = time.monotonic()
            fresh = (self.status == 'CONNECTED' and self.latest is not None
                     and (now - self.last_frame) <= STALE_FRAME_SECONDS)
            return {'status': self.status, 'latest': self.latest,
                    'last_frame': self.last_frame, 'actions': set(self.actions),
                    'last_progress': self.last_progress,
                    'recent': {k:v for k,(t,v) in self._recent.items() if fresh and now-t < 3.0},
                    'holdable': self.holdable.intersection(self.actions),
                    'generation': self.generation, 'fresh': fresh,
                    'stream_connections': self.stream_connections,
                    'action_count': len(self.actions)}

    def start(self):
        if self._started:return
        self._started=True
        self._wake=threading.Event()
        self._revision=0
        if self.target=='127.0.0.1:2942':
            self.log_reader.start()
        self._thread=threading.Thread(target=self._run,name='hub-telemetry',daemon=True)
        self._thread.start()

    def reconnect(self):
        """Invalidate existing button events and cancel the old subscription immediately."""
        with self._lock:
            if not self._started:return
            self._revision+=1
            self.generation+=1
            self.status='CONNECTING'
            self.actions.clear()
            self.latest=None
            self._recent.clear()
            self.last_frame=0.0
            channel=self.action_channel
            self.action_stub=None
            self._wake.set()
        if channel is not None:channel.close()

    def _run(self):
        while not self._stop.is_set():
            with self._lock:
                self._wake.clear()
                revision=self._revision
            pp=self.read_passphrase()
            if not pp:
                self._set(status='NEED_PASS',clear_actions=True)
                self._wake.wait(1.5)
                continue
            channel=None
            delay=2
            state='NO_GAME'
            try:
                with self._lock:
                    if revision!=self._revision or self._stop.is_set():continue
                    self._set(status='CONNECTING',clear_actions=True)
                    channel=grpc.insecure_channel(self.target,options=(('grpc.enable_http_proxy',0),))
                    stub=api_pb2_grpc.GameTelemetryServiceStub(channel)
                    self.action_channel=channel
                    self.action_stub=stub
                meta=(('authorization','Bearer '+pp),)
                resp=stub.ListTriggerableActions(api_pb2.ListTriggerableActionsRequest(),metadata=meta,timeout=5)
                with self._lock:
                    if revision!=self._revision:continue
                    self.actions={a.action_name for a in resp.actions}
                    self.holdable={a.action_name for a in resp.actions if getattr(a,'holdable',False)}
                stream=stub.TelemetryStream(api_pb2.TelemetryStreamRequest(),metadata=meta)
                first=True
                for frame in stream:
                    with self._lock:
                        if self._stop.is_set() or revision!=self._revision:break
                        if first:
                            self.stream_connections+=1
                            first=False
                        else:
                            _carry_contract(frame, self.latest)
                        self._set(status='CONNECTED',latest=frame)
            except grpc.RpcError as e:
                code=e.code()
                if code==grpc.StatusCode.UNAUTHENTICATED:
                    state='BAD_PASS'
                    delay=None
                elif code==grpc.StatusCode.RESOURCE_EXHAUSTED:
                    state='COOLDOWN'
                    delay=5
                elif code!=grpc.StatusCode.UNAVAILABLE:
                    state='ERROR'
            except Exception:
                state='ERROR'
            finally:
                with self._lock:
                    self.action_channel=self.action_stub=None
                    if revision==self._revision:
                        self._set(status=state,clear_actions=True)
                        self.latest=None
                if channel is not None:channel.close()
            if self._stop.is_set():break
            if delay is None:
                while not self._stop.is_set() and not self._wake.wait(1):
                    if self.read_passphrase()!=pp:break
            else:
                self._wake.wait(delay)


    def send_action(self, action, hold_ms=None, generation=None):
        """Shared action stub. Never logs the passphrase."""
        pp = self.read_passphrase()
        if not pp:
            return 'UNAUTHENTICATED', '未授权', ''
        with self._lock:
            stub=self.action_stub
            if generation is not None and generation!=self.generation:return 'FAILED','已取消',''
        if stub is None:
            return 'FAILED', '失败', ''
        meta = (('authorization', 'Bearer ' + pp),)
        req = api_pb2.TriggerGameActionRequest(action_name=action)
        if hold_ms is not None:
            req.hold_ms = int(max(1, min(10000, hold_ms)))
        try:
            r = stub.TriggerGameAction(req, metadata=meta,
                                                   timeout=self.action_timeout)
            st = api_pb2.TriggerGameActionStatus.Name(r.status)
            return st, feedback_from_status(st), r.message
        except grpc.RpcError as e:
            code = e.code().name
            return code, feedback_from_rpc_code(code), ''
        except Exception as e:
            print(f'HUB ACTION ERR {action}: {e}', flush=True)
            return 'FAILED', '失败', ''

    def stop(self):
        self._stop.set()
        self.log_reader.stop.set()
        rec=self.log_reader.rec
        with rec.lock:
            rec.close('星桥已退出')
            rec.save()
        if hasattr(self,'_wake'):self._wake.set()
        try:
            if self.action_channel is not None:
                self.action_channel.close()
        except Exception:
            pass
        if self._thread is not None:
            self._thread.join(timeout=3)
        self._started = False


class DeviceSession:
    """One physical device: own panel, queue, cache, icons, config and worker.

    A blocking RPC or unplug on this device never stalls another session.
    """
    def __init__(self, center, identity, device_path, dev, spec, settings):
        self.center = center
        self.identity = identity
        self.device_path = device_path
        self.dev = dev
        self.spec = spec
        self.alias = settings.get('alias') or (spec['name'] + ' ' + identity[-4:])
        self.mode = settings.get('mode') if settings.get('mode') in ('scenes', 'common') else 'scenes'
        if spec['profile']=='h1pro':self.mode='common'
        self.scene_page = settings.get('page') or default_scene_page(spec)
        self.follow = bool(settings.get('follow', False))
        self.online = False
        self.error = ''
        self._lock = threading.RLock()
        self._pending = None
        self._stop = threading.Event()
        self._event_q = queue.Queue()
        self._held = {}
        self._last_down = {}
        self._worker = None
        self._snapshot_cache = {}
        self.preview_frame = {}
        self._bad_transport = False
        self._last_draw = 0.0
        self._force_draw = True
        self._telemetry_gen = None
        self._last_scene = None
        self.key_count = key_count(spec)
        self.icon_dir = Path(center.icon_root) / identity.replace(':', '_')
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        self.panel = self._make_panel(self.mode)
        names = _panel_page_names(self.panel)
        if self.mode == 'scenes' and self.scene_page not in names:
            self.scene_page = default_scene_page(spec) if default_scene_page(spec) in names else names[0]
        target = self.scene_page
        if self.mode == 'common' or not self.can_scene_mode:
            target = 'Common' if 'Common' in names else names[0]
        _panel_set_page(self.panel, target)

    # ---- config / panel helpers
    @property
    def can_scene_mode(self):
        return len(scene_page_names(self.spec)) > 1

    def scene_page_names(self):
        return scene_page_names(self.spec)

    def page_choices(self):
        return page_choices(self.spec, self.mode)

    def _make_panel(self, mode):
        if self.spec.get('legacy'):
            if mode == 'common':
                return HubProfilePanel('mk2', 'common')
            return PanelState()
        if self.spec['profile'] == 'h1pro':
            return HubProfilePanel('h1pro', 'scenes')
        return HubProfilePanel(self.spec['profile'], mode=(
            'common' if mode == 'common' else 'scenes'))

    def set_alias(self, alias):
        with self._lock:
            self.alias = str(alias or '').strip()[:40] or self.alias

    def request_settings(self, *, mode=None, page=None, follow=None):
        with self._lock:
            p = dict(self._pending or {})
            if mode in ('scenes', 'common'):
                p['mode'] = mode
            if page:
                p['page'] = str(page)
            if follow is not None:
                p['follow'] = bool(follow)
            self._pending = p

    def needs_vehicle(self, action, action_page):
        if self.spec.get('legacy'):
            if self.mode == 'common':
                return action_needs_vehicle(action)
            return action_page in LEGACY_VEHICLE_PAGES or action in DANGEROUS_ACTIONS
        if self.mode == 'common' or self.spec['profile'] == 'h1pro':
            return action_needs_vehicle(action) or action in DANGEROUS_ACTIONS
        return action_page in PROFILE_VEHICLE_PAGES or action in DANGEROUS_ACTIONS

    def _emote(self, page, key):
        if isinstance(self.panel, PanelState):
            return legacy_emote_action(page, key)
        fn = getattr(self.panel, 'emote_action', None)
        return fn(page, key) if fn else None

    def _clear_events(self):
        while True:
            try:
                self._event_q.get_nowait()
            except queue.Empty:
                break
        self._held.clear()
        self._last_down.clear()
        self.panel._clear_armed()
        self.panel._clear_pending()
        self.panel.feedback.clear()

    # ---- device open/close
    def open(self):
        if not self.dev.open():
            raise RuntimeError('open failed')
        try:
            self.dev.init()
        except Exception:
            try:
                self.dev.close()
            except Exception:
                pass
            raise
        try:
            self.dev.set_brightness(85)
        except Exception:
            pass
        self.dev.set_key_callback(self._on_key)
        self.online = True
        self._worker = threading.Thread(target=self._run, name=f'hub-{self.identity}',
                                       daemon=True)
        self._worker.start()

    def stop(self):
        self._stop.set()
        if self._worker is not None:
            self._worker.join(timeout=3)
        self.online = False
        try:
            self.dev.close()
        except Exception:
            pass

    # ---- physical keys
    def _on_key(self, device, event):
        if self._stop.is_set() or device is not self.dev:
            return
        try:
            sdk_key = getattr(event, 'key', None)
            if sdk_key is None:
                return
            key = input_to_key(self.spec, int(sdk_key))
            if key is None:
                return
            state = int(getattr(event, 'state', 0))
            now = time.monotonic()
            gen = self.center.telemetry.current_generation()
            if state == 1:
                if key in self._held or (now - self._last_down.get(key, -99.0)) < 0.12:
                    return
                self._last_down[key] = now
                with self._lock:
                    epoch = self.panel.epoch
                self._held[key] = {'started': now, 'epoch': epoch}
                self._event_q.put(('down', key, now, epoch, now, gen))
            elif state == 0:
                info = self._held.pop(key, None)
                if info is not None:
                    self._event_q.put(('up', key, now, info['epoch'], info['started'], gen))
        except Exception as e:
            print(f'HUB callback_err {self.identity}: {e}', flush=True)

    # ---- worker loop
    def _apply_pending(self):
        with self._lock:
            p = self._pending
            self._pending = None
        if not p:
            return
        mode = p.get('mode', self.mode)
        page = p.get('page', self.scene_page)
        follow = p.get('follow', self.follow)
        if mode != self.mode:
            self.mode = mode
            self.panel = self._make_panel(mode)
            names = _panel_page_names(self.panel)
            if mode == 'common' or not self.can_scene_mode:
                target = 'Common' if 'Common' in names else names[0]
            else:
                target = page if page in names else (
                    default_scene_page(self.spec) if default_scene_page(self.spec) in names else names[0])
                self.scene_page = target
            _panel_set_page(self.panel, target)
            self._clear_events()
            self._snapshot_cache.clear()
            self._last_scene = None
            self._force_draw = True
        elif 'page' in p:
            self.scene_page = page
            if self.mode == 'scenes' and (page!=self.panel.page or self.panel.menu_open):
                self._clear_events()
                _panel_set_page(self.panel, page)
                self._snapshot_cache.clear()
                self._force_draw = True
        if follow != self.follow:
            self.follow = follow
            self._last_scene = None
            self._force_draw = True
        if self.mode == 'common':
            self._last_scene = None

    def _apply_follow(self, status, frame, fresh):
        if self.mode != 'scenes' or not self.follow:
            return
        if status != 'CONNECTED' or not fresh or frame is None:
            return
        scene, target = scene_for_frame(frame)
        if scene is None:
            return
        if scene != self._last_scene:
            self._last_scene = scene
            names = _panel_page_names(self.panel)
            if target and target in names and self.panel.page != target:
                if _panel_set_page(self.panel, target):
                    self.scene_page = target
                    self._snapshot_cache.clear()
                    self._force_draw = True
                    try:
                        self.center.config.update(self.identity, page=target)
                    except Exception:
                        pass

    def _process_events(self, now, status, frame, fresh, actions, gen):
        while not self._stop.is_set():
            try:
                entry = self._event_q.get_nowait()
            except queue.Empty:
                break
            kind, key, ts, press_epoch, started_hold, ev_gen = entry
            if ev_gen != gen:
                # telemetry disconnected/reconnected: discard old physical events
                print(f'HUB DROP old-event {self.identity} key={key} gen={ev_gen}/{gen}', flush=True)
                continue
            if kind == 'up' and event_is_stale(press_epoch,self.panel.epoch,ts,time.monotonic()):
                continue
            if kind == 'down':
                if event_is_stale(press_epoch, self.panel.epoch, ts, time.monotonic()):
                    print(f'HUB IGNORE stale {self.identity} key={key}', flush=True)
                    continue
                page_before, menu_before = self.panel.page, getattr(self.panel, 'menu_open', False)
                action, reason = self.panel.press(
                    key, now, connected=(status == 'CONNECTED'), fresh=fresh,
                    actions=actions, frame=frame)
                print(f'HUB KEY {self.alias}({self.identity}) {key} DOWN action={action or "-"} reason={reason}', flush=True)
                emote = self._emote(page_before, key)
                if action and emote:
                    self.panel.set_feedback(page_before, key, '发送中', now)
                    try:
                        self._draw(status, frame, fresh, actions, time.monotonic())
                    except Exception:
                        pass
                    fb = self.center.send_action(self, action, page_before, key)
                    self.panel.set_feedback(page_before, key, fb or '失败', time.monotonic())
                    print(f'HUB FEEDBACK {self.identity} emote={emote} key={key} text={fb}', flush=True)
                elif action:
                    self.center.send_action(self, action, page_before, key)
                elif emote and reason in ('offline', 'unsupported'):
                    if reason == 'unsupported':
                        fb = '不支持'
                    elif status != 'CONNECTED':
                        fb = '未连接'
                    else:
                        fb = '数据过期'
                    self.panel.set_feedback(page_before, key, fb, now)
                    print(f'HUB FEEDBACK {self.identity} emote={emote} key={key} text={fb}', flush=True)
                self._force_draw = True
                if self.mode=='scenes' and self.panel.page!=page_before:
                    self.scene_page=self.panel.page
                    try:
                        self.center.config.update(self.identity,page=self.scene_page)
                    except OSError:
                        self.error='设置未保存'
                if (self.panel.page != page_before
                        or getattr(self.panel, 'menu_open', False) != menu_before):
                    break
            else:
                action, reason, hold_ms = self.panel.release(
                    key, now, press_epoch, started_hold,
                    connected=(status == 'CONNECTED'), fresh=fresh,
                    actions=actions, frame=frame)
                if action or reason not in ('no_pending',):
                    extra = f' hold_ms={hold_ms}' if hold_ms is not None else ''
                    print(f'HUB KEY {self.alias}({self.identity}) {key} UP action={action or "-"} reason={reason}{extra}', flush=True)
                if action:
                    self.center.send_action(self, action, self.panel.page, key, hold_ms)
                if reason != 'no_pending':
                    self._force_draw = True

    def _draw(self, status, frame, fresh, actions, now):
        try:
            visuals = self.panel.view(status, frame, fresh, actions, now)
        except Exception as e:
            print(f'HUB view_err {self.identity}: {e}', flush=True)
            return
        changed = False
        preview = self.preview_frame.copy()
        for k in range(1, self.key_count + 1):
            vis = visuals.get(k) or M.empty_visual()
            sig = tuple(sorted((kk, repr(vv)) for kk, vv in vis.items()))
            if self._snapshot_cache.get(k) == sig:
                continue
            sdk = key_to_sdk(self.spec, k)
            if sdk is None:
                continue
            p = self.icon_dir / f'key{k}.jpg'
            try:
                render_visual(p, vis)
                preview[k] = p.read_bytes()
                if self.dev.set_key_image(sdk, str(p)) == -1:
                    raise RuntimeError('image upload failed')
            except Exception as e:
                print(f'HUB set_key {self.identity} key={k} {type(e).__name__}',flush=True)
                self._bad_transport=True
                self.online=False
                self._stop.set()
                return
            self._snapshot_cache[k] = sig
            changed = True
        if changed:
            try:
                self.dev.refresh()
                self.preview_frame = preview
            except Exception as e:
                self._snapshot_cache.clear()
                self._bad_transport=True
                self.online=False
                self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            try:
                self._apply_pending()
                snap = self.center.telemetry.snapshot()
                gen = snap['generation']
                if self._telemetry_gen != gen:
                    self._telemetry_gen = gen
                    self._clear_events()
                    self._last_scene = None
                    self._force_draw = True
                now = time.monotonic()
                status = snap['status']
                frame = snap['latest']
                fresh = snap['fresh']
                actions = set(snap['actions'])
                if not fresh:
                    self.panel._clear_pending()
                    self.panel._clear_armed()
                self._process_events(now, status, frame, fresh, actions, gen)
                now = time.monotonic()
                if self._force_draw or (now - self._last_draw) >= 0.2:
                    self._apply_follow(status, frame, fresh)
                    self._draw(status, frame, fresh, actions, now)
                    self._last_draw = now
                    self._force_draw = False
            except Exception:
                print(f'HUB worker_err {self.identity}:', flush=True)
                traceback.print_exc()
            self._stop.wait(0.05)

    def status_dict(self):
        with self._lock:
            try:
                pages = page_choices(self.spec, self.mode)
            except Exception:
                pages = []
            return {
                'identity': self.identity,
                'alias': self.alias,
                'model': self.spec['name'],
                'spec_id': self.spec['id'],
                'online': bool(self.online),
                'mode': self.mode,
                'page': getattr(self.panel, 'page', ''),
                'page_label': _label_for(self.spec, getattr(self.panel, 'page', '')),
                'scene_page': self.scene_page,
                'follow': bool(self.follow),
                'pages': [{'name': n, 'label': l} for n, l in pages],
                'can_scene_mode': self.can_scene_mode,
                'can_follow': bool(self.mode == 'scenes' and self.can_scene_mode),
                'error': self.error,
            }


class ControlCenter:
    def __init__(self, config_path=None, manager=None, manager_factory=None,
                 icon_root=None, telemetry=None, poll_interval=1.0,
                 passphrase_reader=None):
        self.config = HubConfig(config_path)
        self._manager = manager if manager is not None else (
            manager_factory() if manager_factory else DeviceManager())
        self.icon_root = Path(icon_root) if icon_root else ((USER_DIR if PORTABLE else PROJ) / 'runtime-hub')
        self.icon_root.mkdir(parents=True, exist_ok=True)
        self.telemetry = telemetry or TelemetryHub(passphrase_reader=passphrase_reader)
        self.poll_interval = float(poll_interval)
        self._scan_lock = threading.Lock()
        self.sessions = {}
        self.unsupported = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._started = False

    def start(self):
        if self._started:
            return
        self._started = True
        self.telemetry.start()
        self.refresh_devices()
        self._thread = threading.Thread(target=self._monitor, name='hub-monitor', daemon=True)
        self._thread.start()

    def _monitor(self):
        while not self._stop.wait(self.poll_interval):
            try:
                self.refresh_devices()
            except Exception as e:
                print(f'HUB monitor_err={e}', flush=True)

    def refresh_devices(self):
        with self._scan_lock:
            if not self._stop.is_set():
                self._scan_once()

    def _scan_once(self):
        try:
            devs = list(self._manager.enumerate())
        except Exception as e:
            print(f'HUB enumerate_err={e}', flush=True)
            return
        # The SDK returns fresh Python wrappers on every enumeration.
        # Track each physical path once, never compare wrapper identity.
        items, counts, hidden, paths = [], {}, {}, set()
        for dev in devs:
            spec = device_spec_for(dev)
            path = _safe_attr(dev, 'getPath') or _safe_attr(dev, 'path')
            if spec is None:
                hidden[type(dev).__name__]=unsupported_label(dev)
                continue
            if not path:
                hidden[spec['id']]=spec['name']+'（无可用设备路径）'
                continue
            if path in paths:
                continue
            paths.add(path)
            serial = _safe_attr(dev,'get_serial_number') or _safe_attr(dev,'serial_number')
            reliable = bool(serial.strip('0 -:')) and serial.lower() not in ('none','unknown','n/a','default')
            sid = identity_for_device(dev,spec)[0] if reliable else ''
            port = identity_for_device(dev,spec,False)[0]
            counts[sid]=counts.get(sid,0)+1
            items.append((dev,spec,path,sid,port))
        with self._lock:
            self.unsupported = hidden
            current=dict(self.sessions)
        live={}
        for dev,spec,path,sid,port in items:
            if sid:
                prev=current.get(sid)
                owner=identity_for_device(prev.dev,prev.spec,False)[0] if prev else ''
                uid=self.config.routed_id(sid,port,counts[sid]>1,owner)
            else:
                uid=port
            live[uid]=(dev,spec,path)
        for uid,sess in current.items():
            item=live.get(uid)
            if (item and item[2]==sess.device_path and item[1]['id']==sess.spec['id']
                    and not sess._stop.is_set() and not getattr(sess,'_bad_transport',False)):
                continue
            with self._lock:
                self.sessions.pop(uid,None)
            sess.stop()
            print(f'HUB REMOVED id={uid}',flush=True)
        for uid,(dev,spec,path) in live.items():
            if self._stop.is_set() or self._session(uid):
                continue
            settings=self.config.device(uid,spec,default_scene_page(spec))
            sess=DeviceSession(self,uid,path,dev,spec,settings)
            try:
                sess.open()
            except Exception as e:
                print(f'HUB open_err id={uid} {type(e).__name__}',flush=True)
                sess.stop()
                with self._lock:
                    self.unsupported[uid]=spec['name']+'（打开失败）'
                continue
            with self._lock:
                self.sessions[uid]=sess
            print(f'HUB DEVICE {spec["name"]} id={uid} mode={sess.mode} page={sess.panel.page}',flush=True)

    def _session(self, ident):
        with self._lock:
            return self.sessions.get(ident)

    def send_action(self, session, action, action_page, key, hold_ms=None):
        snap = self.telemetry.snapshot()
        if (self._stop.is_set() or session._stop.is_set() or self._session(session.identity) is not session
                or session._telemetry_gen != snap['generation'] or session._pending):
            return '已取消'
        if not (snap['status'] == 'CONNECTED' and snap['fresh']
                and snap['actions'] and action in snap['actions']):
            print(f'HUB ACTION {session.alias} {action} key={key} skipped: connection/whitelist/stale', flush=True)
            if snap['status'] != 'CONNECTED':
                return '未连接'
            if not snap['fresh']:
                return '数据过期'
            return '不支持'
        if getattr(session.panel, 'page', None) != action_page:
            print(f'HUB ACTION {session.alias} {action} skipped: page changed', flush=True)
            return '不可用'
        if session.needs_vehicle(action, action_page):
            latest = snap['latest']
            if latest is None or not latest.HasField('vehicle'):
                print(f'HUB ACTION {session.alias} {action} skipped: no vehicle data', flush=True)
                return '无数据'
        st, fb, _msg = self.telemetry.send_action(action, hold_ms, session._telemetry_gen)
        extra = f' hold_ms={hold_ms}' if hold_ms is not None else ''
        print(f'HUB ACTION {session.alias}({session.identity}) {action} key={key} status={st} receipt={fb}{extra}', flush=True)
        return fb

    def snapshot(self):
        with self._lock:
            sessions = list(self.sessions.values())
            unsupported = list(self.unsupported.values())
        return {
            'telemetry': self.telemetry.snapshot(),
            'devices': sorted((s.status_dict() for s in sessions), key=lambda d: d['identity']),
            'unsupported': unsupported,
            'config_path': str(self.config.path),
            'running': bool(self._started and not self._stop.is_set()),
        }

    def set_alias(self, identity, alias):
        self.config.update(identity, alias=alias)
        sess = self._session(identity)
        if sess:
            sess.set_alias(alias)
        return True

    def set_mode(self, identity, mode):
        if mode not in ('scenes', 'common'):
            return False
        sess = self._session(identity)
        if sess is None:
            return False
        self.config.update(identity, mode=mode)
        sess.request_settings(mode=mode)
        return True

    def set_page(self, identity, page):
        sess = self._session(identity)
        if sess is None or page not in scene_page_names(sess.spec):
            return False
        self.config.update(identity, page=page)
        if sess._pending or sess.panel.page!=page or sess.panel.menu_open:
            sess.request_settings(page=page)
        return True

    def set_follow(self, identity, follow):
        sess = self._session(identity)
        if sess is None:
            return False
        self.config.update(identity, follow=bool(follow))
        sess.request_settings(follow=bool(follow))
        return True

    def refresh_now(self):
        self.refresh_devices()

    def stop(self):
        if not self._started:
            return
        self._stop.set()
        self._started = False
        with self._scan_lock, self._lock:
            sessions = list(self.sessions.values())
            self.sessions.clear()
        for s in sessions:
            try:
                s.stop()
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=3)
        self.telemetry.stop()
        print('HUB STOPPED', flush=True)
