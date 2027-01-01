"""Data-driven panel for non-293V2 MiraBox decks using official profiles.

Safety rules mirror the 293V2 bridge: only fresh telemetry + whitelisted actions,
page/menu switches never send actions, dangerous actions need a second press,
and hold actions send one hold_ms on release. Unsupported toggles/actions stay
read-only/disabled rather than guessing a game action.
"""
import mk2_pages as M
import deck_i18n as I
import deck_readings as R
from deck_profiles import load_profile, common_profile

ARM_TIMEOUT = 4.0
VEHICLE_PAGES = {'Flight', 'Ship', 'Ship Weapons', 'Ship IFCS', 'Mining',
                 'Salvage', 'Scanning'}
ON_FOOT_ACTIONS = {'mobiglas', 'v_starmap', 'toggle_flashlight',
                   'toggleEquipHelmet', 'pc_pit_inventory', 'visor_wipe',
                   'v_target_hail'}
ON_FOOT_PREFIXES = ('emote_', 'foip_', 'headtrack_', 'hmd_')


def action_needs_vehicle(action):
    return not (action in ON_FOOT_ACTIONS or str(action).startswith(ON_FOOT_PREFIXES))


class ProfilePanel:
    def __init__(self, profile_id, mode='scenes'):
        self.profile_id = profile_id
        src = load_profile(profile_id)
        self.common_mode = (mode == 'common')
        self.profile = common_profile(src) if self.common_mode else src
        self.pages = self.profile['pages']
        self.page_names = [p['name'] for p in self.pages]
        self.keys = self.profile['keys']
        self.cols = self.profile['cols']
        self.rows = self.profile['rows']
        self._page_index = 0
        self.page = self.pages[0]['name']
        self.menu_open = False
        self.epoch = 0
        self.armed = None
        self.pending_hold = None
        self.feedback = {}
        self.feedback_seq = 0
        self._last_scene = None
        self.menu_offset = 0

    def _cur(self):
        return self.pages[self._page_index]

    def _bump(self):
        self.epoch += 1

    def _clear_armed(self):
        self.armed = None

    def _clear_pending(self):
        self.pending_hold = None

    def set_feedback(self, page, key, text, now, ttl=1.5):
        self.feedback_seq += 1
        self.feedback[(page, key)] = {'text': str(text or '失败')[:12],
                                      'expires': now + ttl, 'seq': self.feedback_seq}

    def _prune_feedback(self, now):
        for k in [k for k, v in self.feedback.items() if now >= v.get('expires', 0)]:
            self.feedback.pop(k, None)

    def _set_page(self, target):
        if target not in self.page_names:
            return False
        self._page_index = self.page_names.index(target)
        self.page = target
        self.epoch += 1
        self._clear_armed()
        self._clear_pending()
        self.feedback.clear()
        self.menu_open = False
        self.menu_offset = 0
        return True

    def emote_action(self, page, key):
        for p in self.pages:
            if p['name'] == page:
                cell = p['cells'].get(key)
                if cell is not None and M.cell_kind(cell) == 'trigger':
                    act = cell.get('game_action', '')
                    if act.startswith('emote_'):
                        return act
                break
        return None

    def required_actions(self):
        out = set()
        for page in self.pages:
            for cell in page['cells'].values():
                kind = M.cell_kind(cell)
                if kind == 'trigger':
                    out.add(cell.get('game_action'))
                elif kind == 'state-toggle':
                    field = cell.get('field')
                    if field == 'ifcs_coupled':
                        out.update(M.COUPLING_COMMAND.values())
                        continue
                    out.update(R.extra_actions(field))
                    act = M.TOGGLE_ACTION.get(field)
                    if act:
                        out.add(act)
                    if field == 'doors_lock':
                        out.update(('v_lock_all_doors', 'v_unlock_all_doors'))
                elif kind == 'special':
                    act = cell.get('action')
                    if act == 'master-mode':
                        out.update(('v_master_mode_set_nav', 'v_master_mode_set_scm'))
                    elif act == 'quantum-drive':
                        out.add('v_toggle_qdrive_engagement')
                    elif act == 'operator-mode':
                        out.add('v_operator_mode_cycle_forward')
        out.discard(None)
        return out

    def _allowed(self, action, connected, fresh, actions):
        return bool(connected and fresh and actions and action in actions)

    def press(self, key, now, *, connected, fresh, actions, frame):
        if self.menu_open:
            self._clear_armed()
            self._clear_pending()
            per = max(1, self.keys - 1)
            if key == self.keys:
                if self.menu_offset + per < len(self.pages):
                    self.menu_offset += per
                    self._bump()
                    return None, 'menu_more'
                self.menu_open = False
                self.menu_offset = 0
                self._bump()
                return None, 'menu_close'
            if 1 <= key < self.keys:
                idx = self.menu_offset + key - 1
                if idx < len(self.pages):
                    self._set_page(self.pages[idx]['name'])
                    return None, 'menu_page'
                return None, 'menu_empty'
            return None, 'menu_ignore'
        if not 1 <= key <= self.keys:
            return None, 'invalid'
        cell = self._cur()['cells'].get(key)
        if cell is None:
            self._clear_armed()
            self._clear_pending()
            return None, 'empty'
        kind = M.cell_kind(cell)
        if kind == 'page':
            self._clear_pending()
            target = cell.get('target', '')
            if self._set_page(target):
                return None, 'page'
            return None, 'no_page'
        if kind == 'folder':
            self._clear_pending()
            target = cell.get('target', '')
            if self._set_page(target):
                return None, 'folder'
            return None, 'no_page'
        if kind == 'status':
            self._clear_armed()
            self._clear_pending()
            self.menu_open = True
            self.menu_offset = 0
            self._bump()
            return None, 'menu_open'
        if kind in ('gauge', 'annunciator', 'status', 'empty', 'unknown'):
            self._clear_armed()
            self._clear_pending()
            return None, 'readonly'
        if not connected or not fresh:
            self._clear_armed()
            self._clear_pending()
            return None, 'offline'
        if not actions:
            self._clear_armed()
            self._clear_pending()
            return None, 'unsupported'
        if ((self.page in VEHICLE_PAGES or M.is_danger(cell))
                and (frame is None or not frame.HasField('vehicle'))):
            self._clear_armed()
            self._clear_pending()
            return None, 'no_data'
        if M.is_danger(cell):
            action = cell.get('game_action', '')
            if action not in actions:
                self._clear_armed()
                self._clear_pending()
                return None, 'unsupported'
            if (self.armed and self.armed.get('key') == key
                    and self.armed.get('action') == action
                    and (now - self.armed.get('at', 0)) <= ARM_TIMEOUT):
                self._clear_armed()
                self._clear_pending()
                self._bump()
                return action, 'danger_confirm'
            self._clear_pending()
            self.armed = {'key': key, 'action': action, 'at': now}
            self._bump()
            return None, 'armed'
        self._clear_armed()
        try:
            action, can_fire, reason = R.action_for(cell, frame, actions)
        except Exception:
            action, can_fire, reason = None, False, 'no_data'
        if not action:
            self._clear_pending()
            return None, reason or 'readonly'
        if action not in actions:
            self._clear_pending()
            return None, 'unsupported'
        if not can_fire:
            self._clear_pending()
            return None, reason or 'unavailable'
        if (self.common_mode and action_needs_vehicle(action)
                and (frame is None or not frame.HasField('vehicle'))):
            self._clear_pending()
            return None, 'no_data'
        settings = cell.get('settings') or {}
        if settings.get('press_hold') == 'held' or action == 'v_scanning_trigger_scan':
            self._clear_pending()
            self.pending_hold = {'key': key, 'action': action, 'started': now,
                                 'epoch': self.epoch}
            return None, 'hold_pending'
        self._clear_pending()
        self._bump()
        return action, reason or 'trigger'

    def release(self, key, now, press_epoch, started, *, connected, fresh,
                actions, frame):
        if self.pending_hold is None:
            return None, 'no_pending', None
        info = self.pending_hold
        self.pending_hold = None
        if (info['key'] != key or info['epoch'] != press_epoch
                or self.epoch != press_epoch):
            self._bump()
            return None, 'stale', None
        if action_needs_vehicle(info['action']) and (frame is None or not frame.HasField('vehicle')):
            self._bump()
            return None,'no_data',None
        if not self._allowed(info['action'], connected, fresh, actions):
            self._bump()
            return None, 'offline', None
        ms = max(1, min(10000, int((now - info['started']) * 1000)))
        self._bump()
        return info['action'], 'hold_release', ms

    def _status_visual(self, status, frame, fresh):
        if status != 'CONNECTED':
            value = M.WAIT_VALUE.get(status, '未连接')
            color = M.WAIT_COLOR.get(status, M.DIM)
            return M.make_visual('status', '状态', value, '按一下选页', color, badge='态')
        if not fresh or frame is None:
            return M.make_visual('status', '状态', '数据过期', '按一下选页', M.GOLD, badge='态')
        st = int(frame.game.state) if frame.HasField('game') else 0
        value = M.GAME_STATE_CN.get(st, '游戏中')
        if frame.HasField('game') and frame.game.menu_open:
            value = '暂停菜单'
        return M.make_visual('status', '状态', value, '按一下选页', M.MINT, badge='态')

    def view(self, status, frame, fresh, actions, now):
        self._prune_feedback(now)
        if self.menu_open:
            self._clear_pending()
            self._clear_armed()
            return self._menu_visuals()
        if status != 'CONNECTED' or not fresh or frame is None:
            self._clear_pending()
        if self.armed and (status != 'CONNECTED' or not fresh or frame is None
                           or (now - self.armed.get('at', 0)) > ARM_TIMEOUT):
            self._clear_armed()
        self._scene_update(status, frame, fresh)
        vals = {}
        for key in range(1, self.keys + 1):
            cell = self._cur()['cells'].get(key)
            vals[key] = M.empty_visual() if cell is None else self._cell_visual(
                key, cell, status, frame, fresh, actions, now)
        return vals

    def _menu_visuals(self):
        per = max(1, self.keys - 1)
        entries = self.pages[self.menu_offset:self.menu_offset + per]
        vals = {}
        for i, page in enumerate(entries, 1):
            is_cur = page['name'] == self.page
            folder = bool(page.get('folder'))
            vals[i] = M.make_visual(
                'menu', f'选页{i}', I.page_cn(page['name']),
                '当前页' if is_cur else ('分组' if folder else '短按'),
                M.GOLD if is_cur else M.PAGE_COLOR,
                badge='组' if folder else str(i), current=is_cur)
        for i in range(len(entries) + 1, self.keys):
            vals[i] = M.empty_visual()
        more = (self.menu_offset + per) < len(self.pages)
        rng = f'{self.menu_offset + 1}-{min(self.menu_offset + per, len(self.pages))}/{len(self.pages)}'
        vals[self.keys] = M.make_visual(
            'menu' if more else 'page', '选页' if more else '关闭',
            '下一页' if more else '返回', rng if more else '短按',
            M.CYAN if more else M.MINT, badge='页' if more else '返')
        return vals

    def _scene_update(self, status, frame, fresh):
        """Official scenes follow the game situation; manual page keys stay
        usable until the scene itself changes."""
        if status != 'CONNECTED' or not fresh or frame is None:
            return
        try:
            op = 0
            if frame.HasField('actor') and frame.actor.HasField('state'):
                st = frame.actor.state
                if st.HasField('operator_mode'):
                    op = int(st.operator_mode)
            if frame.HasField('vehicle'):
                scene = f'veh-{op}'
                target = {7: 'Mining', 11: 'Salvage', 6: 'Scanning'}.get(op, 'Flight' if self._last_scene and self._last_scene != f'veh-{op}' else None)
            else:
                scene = 'foot'
                target = 'On Foot'
        except Exception:
            return
        old = self._last_scene
        self._last_scene = scene
        if scene != old and target in self.page_names and target != self.page:
            self._set_page(target)

    def _cell_visual(self, key, cell, status, frame, fresh, actions, now):
        kind = M.cell_kind(cell)
        connected = (status == 'CONNECTED')
        if kind == 'page':
            active = self.page in ([cell.get('target', '')] + list(cell.get('also') or []))
            return M.make_visual('page', '翻页', '→' + I.page_cn(cell.get('target', '')),
                                 '当前' if active else '短按',
                                 M.GOLD if active else M.PAGE_COLOR, badge='页',
                                 current=active)
        if kind == 'folder':
            active = (self.page == cell.get('target'))
            return M.make_visual('page', '分组', I.folder_label(cell.get('target', '')),
                                 '当前' if active else '子页',
                                 M.GOLD if active else M.PAGE_COLOR, badge='组',
                                 current=active)
        if kind == 'status':
            return self._status_visual(status, frame, fresh)
        if kind in ('gauge','annunciator','special','state-toggle'):
            return R.reading(cell,status,frame,fresh,actions)
        action = cell.get('game_action')
        try:
            got, can_fire, reason = M.cell_action(cell, frame, actions)
        except Exception:
            got, can_fire, reason = None, False, 'no_data'
        label, badge = I.action_label(action or '')
        label = I.override_label(cell.get('label'), label)
        is_danger = M.is_danger(cell)
        armed = bool(self.armed and self.armed.get('key') == key
                     and self.armed.get('action') == action
                     and (now - self.armed.get('at', 0)) <= ARM_TIMEOUT)
        if is_danger:
            if not connected:
                value, color = '未连接', M.DIM
            elif not fresh:
                value, color = '数据过期', M.GOLD
            elif action not in actions:
                value, color = '不支持', M.DIM
            elif armed:
                value, color = '确认?', M.GOLD
            else:
                value, color = '已锁', M.RED
            vis = M.make_visual('danger', label, value,
                                '再按一次' if armed else '按两下',
                                color, badge=badge, armed=armed)
            return vis
        connected_fire = bool(connected and fresh and action in actions
                              and can_fire)
        if not connected:
            value, color = '未连接', M.DIM
        elif not fresh:
            value, color = '数据过期', M.GOLD
        elif action not in actions:
            value, color = '不支持', M.DIM
        elif not can_fire:
            value, color = ('只读' if reason == 'readonly' else '不可用'), M.DIM
        else:
            value, color = '就绪', M.CYAN
        if (not can_fire) and reason in ('readonly', 'no_data') and kind == 'special':
            return M.make_visual('gauge', label, '—', '读数', M.CYAN, badge=badge,
                                 icon=M.OLD_SPECIAL_ICONS.get(cell.get('action')))
        vis = M.make_visual('trigger', label, value, '短按' if connected_fire else '',
                            color, badge=badge,
                            icon=M.OLD_TRIGGER_ICONS.get(action))
        fb = self.feedback.get((self.page, key))
        if fb and now < fb.get('expires', 0):
            vis['feedback'] = fb['text']
            vis['feedback_seq'] = fb['seq']
        else:
            vis['feedback'] = ''
            vis['feedback_seq'] = 0
        if action and action.startswith('emote_'):
            vis['emote'] = action
            vis['enabled'] = connected_fire
        return vis
