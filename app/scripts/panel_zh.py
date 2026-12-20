"""Draw 100x100 Chinese key cards and 5x3 page sheets (Pillow only)."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from dock_zh import pictogram

try:
    import emote_art as _emote_art
    _emote_renderer = getattr(_emote_art, 'render_emote', None)
except Exception:
    _emote_renderer = None

try:
    import dock_symbols as _dock_symbols
    _dock_symbol_renderer = getattr(_dock_symbols, 'render_symbol', None)
except Exception:
    _dock_symbol_renderer = None

S = 3
TILE = 100
FONT_CANDIDATES = ('msyhbd.ttc', 'msyh.ttc', 'simhei.ttf')
FONT = next((str(f) for f in (Path('C:/Windows/Fonts') / n for n in FONT_CANDIDATES)
             if f.exists()), 'C:/Windows/Fonts/arial.ttf')
DIGIT_FONT = 'C:/Windows/Fonts/arialbd.ttf'
DARK = '#071422'
DARK_ACTION = '#0e2235'
DARK_PAGE = '#1a1738'
DARK_STATUS = '#10283b'
DARK_DANGER = '#2a0f13'
DARK_MENU = '#102238'
DARK_WAIT = '#0b1622'
DARK_EMPTY = '#050a10'
TEXT = '#f4faff'
INK = '#07101c'


def rgb(color):
    if isinstance(color, tuple):
        return color
    c = str(color).lstrip('#')
    if len(c) == 3:
        c = ''.join(x * 2 for x in c)
    if len(c) != 6:
        return (144, 167, 189)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


@lru_cache(maxsize=128)
def _font(size, digits):
    return ImageFont.truetype(DIGIT_FONT if digits else FONT, int(size * S))


def _fit(d, text, width, height, start, digits=False, minimum=7):
    size = start
    while size > minimum:
        f = _font(size, digits)
        l, t, r, b = d.textbbox((0, 0), text, font=f)
        if r - l <= width * S and b - t <= height * S:
            return f
        size -= 1
    return _font(minimum, digits)


def _put(d, xy, text, f, color):
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    x, y = xy
    d.text((round(x * S - (l + r) / 2), round(y * S - (b + t) / 2)), text, font=f, fill=color)


def _logical_width(text, f):
    l, t, r, b = f.getbbox(text)
    return r - l


def _render_card(vis):
    kind = vis.get('kind', 'card')
    color = rgb(vis.get('color', '#49dcff'))
    if vis.get('kind') == 'danger':
        bg = DARK_DANGER
    elif kind == 'page':
        bg = DARK_PAGE
    elif kind == 'status':
        bg = DARK_STATUS
    elif kind == 'menu':
        bg = DARK_MENU
    elif kind == 'wait':
        bg = DARK_WAIT
    elif kind in ('gauge', 'annunciator'):
        bg = DARK
    else:
        bg = DARK_ACTION
    im = Image.new('RGB', (TILE * S, TILE * S), bg)
    d = ImageDraw.Draw(im)

    def rect(x, y, r, b, fill=None, outline=None, width=1, radius=0):
        d.rounded_rectangle((round(x * S), round(y * S), round(r * S), round(b * S)),
                            radius=round(radius * S), fill=fill, outline=outline,
                            width=max(1, round(width * S)))

    # frame and accent strip
    border = color if vis.get('armed') else (rgb(vis['color']) if kind in ('danger', 'wait', 'status', 'menu') else (45, 70, 105))
    fw = 3 if vis.get('armed') or vis.get('current') else 1.5
    rect(2.5, 2.5, 97.5, 97.5, outline=border, width=fw, radius=9)
    rect(8, 4, 92, 6.5, fill=color, radius=1)

    # old line pictogram where the function existed in the old dashboard;
    # otherwise the Chinese single-character badge.
    icon = vis.get('icon')
    if icon:
        try:
            pic = pictogram(int(icon), color, 18)
            im.paste(pic, (round(7 * S), round(8 * S)), pic)
        except Exception:
            icon = None
    badge = str(vis.get('badge') or '')
    if badge and not icon:
        rect(7, 11, 26, 29, fill=color, radius=5)
        bf = _fit(d, badge, 17, 16, 17, digits=all(ord(c) < 128 for c in badge), minimum=8)
        _put(d, (16.5, 20), badge, bf, INK)

    # label
    label = str(vis.get('label') or '')
    lf = _fit(d, label, 60 if icon else (64 if badge else 88), 17, 15, minimum=8)
    _put(d, (64 if icon else (62 if badge else 50), 20), label, lf, TEXT)

    # main value
    value = str(vis.get('value') or '')
    is_digits = bool(value) and all(c in '0123456789.%/+-' for c in value)
    size = 33 if is_digits and len(value) <= 5 else (30 if len(value) <= 4 else 24)
    vf = _fit(d, value, 88, 34, size, digits=is_digits, minimum=10)
    value_color = color if vis.get('level') is not None or vis.get('sub') == '次/分' else TEXT
    if kind in ('danger', 'trigger', 'status', 'page', 'menu', 'wait', 'nav') or vis.get('color') in ('#ff6068', '#ffbf4a', '#90a7bd'):
        value_color = color
    if kind in ('wait', 'danger') and vis.get('color') == '#90a7bd':
        value_color = rgb('#90a7bd')
    _put(d, (50, 52 if vis.get('level') is not None else 54), value, vf, value_color)

    level = vis.get('level')
    if level is not None:
        try:
            lv = max(0.0, min(100.0, float(level)))
        except Exception:
            lv = 0.0
        for i in range(10):
            x = 8 + 8.4 * i
            rect(x, 72, x + 6.2, 79, fill=(27, 54, 77), radius=1)
            if lv > 10 * i:
                fill_w = min(6.2, max(1.2, (lv - 10 * i) * 0.62))
                rect(x, 72, x + fill_w, 79, fill=color, radius=1)
        sub_y = 88
        sub_h = 9
        sub_size = 10
    else:
        sub_y = 82
        sub_h = 15
        sub_size = 12

    # bottom hint / unit
    sub = str(vis.get('sub') or '')
    if sub:
        sf = _fit(d, sub, 88, sub_h, sub_size, minimum=7)
        _put(d, (50, sub_y), sub, sf, color if kind in ('danger', 'trigger', 'status', 'page', 'menu', 'wait') else rgb('#90a7bd'))
    return im


def render_image(vis):
    if vis.get('emote') and not vis.get('empty'):
        return _render_emote_tile(vis)
    if vis.get('kind') == 'empty' or vis.get('empty'):
        im = Image.new('RGB', (TILE * S, TILE * S), DARK_EMPTY)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((round(2.5 * S), round(2.5 * S), round(97.5 * S), round(97.5 * S)),
                            radius=round(9 * S), outline=(18, 32, 46), width=round(1.2 * S))
        d.rounded_rectangle((round(47 * S), round(47 * S), round(53 * S), round(53 * S)),
                            radius=round(3 * S), fill=(22, 39, 55))
        return im.resize((TILE, TILE), Image.Resampling.LANCZOS)
    # Icon-pack override: after Social/Emote and empty branches, before the
    # legacy card renderer. Missing module or any exception falls back cleanly.
    if _dock_symbol_renderer is not None:
        try:
            symbol = _dock_symbol_renderer(vis)
            if symbol is not None:
                if not isinstance(symbol, Image.Image):
                    raise TypeError('render_symbol must return PIL Image or None')
                if symbol.mode != 'RGB':
                    symbol = symbol.convert('RGB')
                if symbol.size != (TILE, TILE):
                    symbol = symbol.resize((TILE, TILE), Image.Resampling.LANCZOS)
                return symbol.copy()
        except Exception:
            pass
    return _render_card(vis).resize((TILE, TILE), Image.Resampling.LANCZOS)


def _render_emote_tile(vis):
    """Prefer黛丝's emote_art.render_emote; fall back to the old icon placeholder."""
    action = str(vis.get('emote') or '')
    label = str(vis.get('label') or '表情')
    feedback = str(vis.get('feedback') or '')
    enabled = bool(vis.get('enabled', True))
    img = None
    if _emote_renderer is not None:
        try:
            img = _emote_renderer(action, label, feedback, enabled)
            if not isinstance(img, Image.Image):
                img = None
        except Exception:
            img = None
    if img is None:
        ph = dict(vis)
        ph.update({'kind': 'emote', 'icon': vis.get('icon') or 10, 'badge': '',
                   'level': None, 'value': feedback or '',
                   'sub': '' if feedback else '表情'})
        return _render_card(ph).resize((TILE, TILE), Image.Resampling.LANCZOS)
    if img.mode != 'RGB':
        img = img.convert('RGB')
    if img.size != (TILE, TILE):
        img = img.resize((TILE, TILE), Image.Resampling.LANCZOS)
    img = img.copy()
    if feedback:
        # A repeated press bumps feedback_seq; alternate the highlight so the
        # same receipt text is still visibly refreshed.
        seq = int(vis.get('feedback_seq') or 0)
        color = (255, 191, 74) if seq % 2 else (73, 220, 255)
        ImageDraw.Draw(img).rectangle((1, 1, TILE - 2, TILE - 2), outline=color, width=3)
    return img


def render_visual(path, vis):
    render_image(vis).save(path, 'JPEG', quality=94, subsampling=0)


def make_sheet(visuals, dest, title=None):
    """Assemble logical keys 1..15 into a 5x3 sheet (left-to-right, top-to-bottom)."""
    top = 36 if title else 0
    im = Image.new('RGB', (562, 342 + top), '#050a10')
    d = ImageDraw.Draw(im)
    if title:
        tf = ImageFont.truetype(FONT, 20)
        d.text((11, 7), title, font=tf, fill='#f4faff')
    for i in range(1, 16):
        tile = render_image(visuals.get(i) or {'kind': 'empty', 'empty': True})
        x = 11 + 110 * ((i - 1) % 5)
        y = top + 11 + 110 * ((i - 1) // 5)
        im.paste(tile, (x, y))
    im.save(dest, 'PNG')
