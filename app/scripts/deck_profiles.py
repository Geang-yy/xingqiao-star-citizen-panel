"""Official StarDeck profiles -> localized pages and preview sheets.

The official profile files are the layout authority (reference/sc-stardeck-plugin-main).
Pages are full screens; each logical key is row-major from the top-left. A
separate one-page "常用" mode picks common controls from the same profile.
"""
from pathlib import Path
import tomllib
from PIL import Image, ImageDraw, ImageFont

import mk2_pages as M
from deck_i18n import page_cn, field_label, action_label, folder_label, override_label
from panel_zh import render_image, FONT

PROJ = Path(__file__).resolve().parent.parent
REF = PROJ / 'reference' / 'sc-stardeck-plugin-main'
PROFILE_DIR = REF / 'profiles'
OTHER_PROFILES = ['xl', 'plus', 'plus-xl', 'galleon', 'mini', 'neo', 'mobile']
ALL_PROFILES = ['mk2'] + OTHER_PROFILES


def load_meta():
    raw = tomllib.loads((REF / 'profiles.toml').read_text(encoding='utf-8'))
    return {d['id']: d for d in raw.get('device', [])}


META = load_meta()
META['h1pro'] = {'id': 'h1pro', 'label': '妙联宝 H1 Pro', 'keys': 12,
                 'columns': 4, 'rows': 3, 'model': 'H1Pro'}


def load_profile(profile_id):
    if profile_id == 'h1pro':
        base = load_profile('mobile')
        p = dict(base)
        p.update({'id': 'h1pro', 'name': 'H1Pro', 'meta': META['h1pro'],
                  'keys': 12, 'cols': 4, 'rows': 3})
        page = build_common_page(p)
        p.update({'pages': [page], 'page_names': ['Common'], 'folders': []})
        return p
    if profile_id not in META:
        raise KeyError(f'unknown profile: {profile_id}')
    meta = META[profile_id]
    path = PROFILE_DIR / f'{profile_id}.toml'
    raw = tomllib.loads(path.read_text(encoding='utf-8'))
    cols, rows = int(meta['columns']), int(meta['rows'])
    def parse_cells(cell_rows, place):
        cells = {}
        for cell in cell_rows:
            x, y = (int(v) for v in cell['at'].split(','))
            if not (0 <= x < cols and 0 <= y < rows):
                raise ValueError(f'{profile_id} {place} bad at={cell["at"]}')
            key = y * cols + x + 1
            if key in cells:
                raise ValueError(f'{profile_id} {place} duplicate key {key}')
            cells[key] = dict(cell)
        return cells

    pages = []
    for page in raw.get('page', []):
        cells = parse_cells(page.get('key', []), page.get('name'))
        pages.append({'name': page['name'], 'label': page.get('label') or page['name'],
                      'cells': cells})
    for folder in raw.get('folder', []):
        cells = parse_cells(folder.get('key', []), folder.get('name'))
        pages.append({'name': folder['name'], 'label': folder.get('label') or folder['name'],
                      'cells': cells, 'folder': True,
                      'parent': folder.get('parent')})
    return {
        'id': profile_id, 'name': raw.get('name', profile_id), 'meta': meta,
        'keys': int(meta['keys']), 'cols': cols, 'rows': rows,
        'pages': pages, 'page_names': [p['name'] for p in pages],
    }


def _cell_key(cell):
    kind = M.cell_kind(cell)
    if kind == 'trigger':
        return (kind, cell.get('game_action'))
    if kind in ('gauge', 'annunciator', 'state-toggle'):
        return (kind, cell.get('field'))
    if kind == 'special':
        return (kind, cell.get('action'))
    if kind == 'status':
        return (kind, None)
    return None


PRIORITY = [
    ('special', 'boost'), ('special', 'quantum-drive'), ('special', 'master-mode'),
    ('special', 'operator-mode'),
    ('state-toggle', 'gear'), ('state-toggle', 'lights'), ('state-toggle', 'pwr_shields'),
    ('state-toggle', 'pwr_engines'), ('state-toggle', 'pwr_weapons'),
    ('state-toggle', 'doors_lock'), ('state-toggle', 'doors_open'),
    ('state-toggle', 'ifcs_coupled'),
    ('trigger', 'v_scanning_trigger_scan'), ('trigger', 'v_invoke_ping'),
    ('trigger', 'mobiglas'), ('trigger', 'v_starmap'),
    ('trigger', 'emote_agree'), ('trigger', 'emote_cheer'), ('trigger', 'emote_wave'),
    ('gauge', 'speed'), ('gauge', 'shields'), ('gauge', 'hull'),
    ('gauge', 'h2_fuel'), ('gauge', 'qt_fuel'), ('gauge', 'oxygen'), ('gauge', 'health'),
    ('annunciator', 'ann_hit'), ('status', None),
]


def build_common_page(profile):
    """One full screen of common controls, in the deck's own grid."""
    found = {}
    fill = []
    seen = set()
    status_cell = None
    for page in profile['pages']:
        for key in sorted(page['cells']):
            cell = page['cells'][key]
            kind = M.cell_kind(cell)
            if kind in ('page', 'folder', 'unknown'):
                continue
            if kind == 'status':
                if status_cell is None:
                    status_cell = dict(cell)
                continue
            # Never auto-fill dangerous actions into the common page.
            if M.is_danger(cell):
                continue
            identity = _cell_key(cell)
            if identity is None or identity in seen:
                continue
            seen.add(identity)
            found[identity] = cell
            fill.append(cell)
    ordered = []
    used = set()
    for identity in PRIORITY:
        if identity == ('status', None):
            continue
        if identity in found and identity not in used:
            ordered.append(found[identity])
            used.add(identity)
    for cell in fill:
        ident = _cell_key(cell)
        if ident is not None and ident not in used:
            ordered.append(cell)
            used.add(ident)
    cells = {}
    if not status_cell:status_cell={'kind':'status'}
    limit = profile['keys'] - (1 if status_cell else 0)
    for i, cell in enumerate(ordered[:limit], 1):
        c = dict(cell)
        c['at'] = f'{(i - 1) % profile["cols"]},{(i - 1) // profile["cols"]}'
        cells[i] = c
    if status_cell is not None:
        k = profile['keys']
        c = status_cell
        c['at'] = f'{(k - 1) % profile["cols"]},{(k - 1) // profile["cols"]}'
        cells[k] = c
    return {'name': 'Common', 'label': '常用', 'cells': cells, 'common': True}


def _targets(cell):
    return [cell.get('target', '')] + list(cell.get('also') or [])


def preview_visual(cell, current_page=None):
    kind = M.cell_kind(cell)
    if kind == 'gauge':
        label, badge = field_label(cell.get('field'))
        return M.make_visual('gauge', override_label(cell.get('label'), label), '—', '读数',
                             M.CYAN, badge=badge, icon=M.OLD_FIELD_ICONS.get(cell.get('field')))
    if kind == 'annunciator':
        label, badge = field_label(cell.get('field'))
        return M.make_visual('annunciator', override_label(cell.get('label'), label), '正常',
                             '告警', M.MINT, badge=badge)
    if kind == 'state-toggle':
        label, badge = field_label(cell.get('field'))
        return M.make_visual('trigger', override_label(cell.get('label'), label), '切换', '短按',
                             M.CYAN, badge=badge, icon=M.OLD_FIELD_ICONS.get(cell.get('field')))
    if kind == 'trigger':
        act = cell.get('game_action', '')
        label, badge = action_label(act)
        label = override_label(cell.get('label'), label)
        if M.is_danger(cell):
            return M.make_visual('danger', label, '已锁', '确认后发送', M.RED, badge=badge)
        if act.startswith('emote_'):
            vis = M.make_visual('trigger', label, '就绪', '短按', M.CYAN, badge=badge)
            vis.update({'emote': act, 'enabled': True, 'feedback': '', 'feedback_seq': 0})
            return vis
        return M.make_visual('trigger', label, '就绪', '短按', M.CYAN, badge=badge,
                             icon=M.OLD_TRIGGER_ICONS.get(act))
    if kind == 'special':
        name = cell.get('action', '')
        label, badge = action_label(name)
        if name=='flight-instrument':
            label,badge=('速度','速') if cell.get('settings',{}).get('fi_metric')=='speed' else ('大气密度','气')
        label = override_label(cell.get('label'), label)
        if name in ('boost', 'pilot', 'mission', 'flight-instrument'):
            return M.make_visual('gauge', label, '—', '读数', M.CYAN, badge=badge,
                                 icon=M.OLD_SPECIAL_ICONS.get(name))
        if name in ('master-mode', 'quantum-drive', 'operator-mode'):
            return M.make_visual('trigger', label, '就绪', '短按', M.CYAN, badge=badge,
                                 icon=M.OLD_SPECIAL_ICONS.get(name))
        return M.make_visual('status', label, '—', '只读', M.DIM, badge=badge)
    if kind == 'page':
        active = bool(current_page and current_page in _targets(cell))
        return M.make_visual('page', '翻页', '→' + page_cn(cell.get('target', '')),
                             '当前' if active else '短按',
                             M.GOLD if active else M.PAGE_COLOR, badge='页', current=active)
    if kind == 'folder':
        active = bool(current_page and cell.get('target') == current_page)
        return M.make_visual('page', '分组', folder_label(cell.get('target', '')),
                             '当前' if active else '子页',
                             M.GOLD if active else M.PAGE_COLOR, badge='组', current=active)
    if kind == 'status':
        return M.make_visual('status', '状态', '游戏中', '短按', M.MINT, badge='态')
    return M.empty_visual()


def page_visuals(profile, page):
    out = {}
    for k in range(1, profile['keys'] + 1):
        cell = page['cells'].get(k)
        out[k] = M.empty_visual() if cell is None else preview_visual(cell, page['name'])
    return out


def make_sheet_grid(visuals, cols, rows, dest, title):
    top = 36
    gap = 8
    tile = 100
    width = 11 + cols * (tile + gap) - gap + 11
    height = top + 11 + rows * (tile + gap) - gap + 11
    im = Image.new('RGB', (width, height), '#050a10')
    d = ImageDraw.Draw(im)
    if title:
        d.text((11, 7), title, font=ImageFont.truetype(FONT, 20), fill='#f4faff')
    for k in range(1, cols * rows + 1):
        v = visuals.get(k) or M.empty_visual()
        tileim = render_image(v)
        x = 11 + (k - 1) % cols * (tile + gap)
        y = top + 11 + (k - 1) // cols * (tile + gap)
        im.paste(tileim, (x, y))
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, 'PNG')


def common_profile(profile):
    p = dict(profile)
    page = build_common_page(profile)
    p['pages'] = [page]
    p['page_names'] = ['Common']
    return p


def generate_previews(out_root=None, profile_ids=None, common=True):
    out_root = Path(out_root or (PROJ / '页图'))
    paths = []
    for pid in (profile_ids or OTHER_PROFILES):
        p = load_profile(pid)
        d = out_root / '其它StarDeck' / pid
        for i, page in enumerate(p['pages'], 1):
            dest = d / f'{i:02d}-{page_cn(page["name"])}.png'
            make_sheet_grid(page_visuals(p, page), p['cols'], p['rows'], dest,
                            f'{pid} · {page_cn(page["name"])} · {p["cols"]}×{p["rows"]}')
            paths.append(dest)
        if common:
            cp = common_profile(p)
            dest = out_root / '常用模式' / f'{pid}-常用.png'
            make_sheet_grid(page_visuals(cp, cp['pages'][0]), p['cols'], p['rows'], dest,
                            f'{pid} · 常用单页 · {p["cols"]}×{p["rows"]}')
            paths.append(dest)
    return paths
