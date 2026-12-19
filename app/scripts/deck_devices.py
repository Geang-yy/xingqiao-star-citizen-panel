"""MiraBox Stream Dock models verified against the local Python SDK.

Only models whose key grid matches an official StarDeck profile are enabled for
input/output. Devices with knobs, touch strips, secondary screens or an
unmatched grid are reported as unsupported and never opened/controlled.
"""
from deck_profiles import META

# Logical official key k (row-major top-left) -> SDK ButtonKey logical key.
# row_reverse matches SDK hardware codes 0x01.. = top row: 293/293V3/M18/M3/XL.
# direct matches 293s/293sV3/Mini (0x01.. = first key, row-major).
SPECS = [
    {'id': '293v2', 'name': '妙联宝 StreamDock 293V2', 'sdk_class': 'StreamDock293',
     'vids_pids': [(0x5500, 0x1001)], 'profile': 'mk2', 'mapping': 'row_reverse',
     'legacy': True, 'verified': '实物校准'},
    {'id': '293v3', 'name': '妙联宝 StreamDock 293V3', 'sdk_class': 'StreamDock293V3',
     'vids_pids': [(0x6603, 0x1005), (0x6603, 0x1006), (0x6603, 0x1010)],
     'profile': 'mobile', 'mapping': 'row_reverse', 'legacy': False, 'verified': 'SDK键码'},
    {'id': '293s', 'name': '妙联宝 StreamDock 293s', 'sdk_class': 'StreamDock293s',
     'vids_pids': [(0x5548, 0x6670)], 'profile': 'mobile', 'mapping': 'direct',
     'legacy': False, 'verified': 'SDK键码', 'note': '副屏 16-18 仅显示，不参与控制'},
    {'id': '293sv3', 'name': '妙联宝 StreamDock 293s V3', 'sdk_class': 'StreamDock293sV3',
     'vids_pids': [(0x6603, 0x1014)], 'profile': 'mobile', 'mapping': 'direct',
     'legacy': False, 'verified': 'SDK键码', 'note': '副屏 16-18 仅显示，不参与控制'},
    {'id': 'm18', 'name': '妙联宝 StreamDock M18', 'sdk_class': 'StreamDockM18',
     'vids_pids': [(0x6603, 0x1009), (0x6603, 0x1012), (0x5548, 0x1000)],
     'profile': 'mobile', 'mapping': 'row_reverse', 'legacy': False, 'verified': 'SDK键码'},
    {'id': 'm3', 'name': '妙联宝 StreamDock M3', 'sdk_class': 'StreamDockM3',
     'vids_pids': [(0x5548, 0x1020), (0x5548, 0x1032)],
     'profile': 'mobile', 'mapping': 'row_reverse', 'legacy': False, 'verified': 'SDK键码'},
    {'id': 'xl', 'name': '妙联宝 StreamDock XL', 'sdk_class': 'StreamDockXL',
     'vids_pids': [(0x5548, 0x1028), (0x5548, 0x1031)],
     'profile': 'xl', 'mapping': 'row_reverse', 'legacy': False, 'verified': 'SDK键码'},
    {'id': 'mini', 'name': '妙联宝 StreamDock Mini', 'sdk_class': 'StreamDockMini',
     'vids_pids': [(0x5548, 0x1036), (0x5548, 0x1037)],
     'profile': 'mini', 'mapping': 'direct', 'legacy': False, 'verified': 'SDK键码',
     'note': 'DIP 开关不参与控制'},
    {'id': 'n1', 'name': '妙联宝 StreamDock N1', 'sdk_class': 'StreamDockN1',
     'vids_pids': [(0x6603, 0x1011), (0x6603, 0x1000)],
     'profile': 'mobile', 'mapping': 'direct', 'legacy': False,
     'verified': 'SDK键码', 'note': '只控制 15 个主键；副屏16-18、侧键与旋钮不发动作'},
    {'id': 'n3', 'name': '妙联宝 StreamDock N3', 'sdk_class': 'StreamDockN3',
     'vids_pids': [(0x6602, 0x1000), (0x6603, 0x1002), (0x6603, 0x1003),
                   (0x6602, 0x1002), (0x6602, 0x1003), (0x6602, 0x2929),
                   (0x1500, 0x3001)],
     'profile': 'mini', 'mapping': 'direct', 'legacy': False,
     'verified': 'SDK键码', 'note': '只控制 6 个主键；底部键与旋钮不发动作'},
    {'id': 'k1pro', 'name': '妙联宝 StreamDock K1 Pro', 'sdk_class': 'K1Pro',
     'vids_pids': [(0x6603, 0x1015), (0x5548, 0x1025), (0x6603, 0x1019)],
     'profile': 'mini', 'mapping': 'k1pro_hw', 'legacy': False,
     'verified': 'SDK键码(方向待检查)', 'note': '6主键；3旋钮不发动作；先用方向检查确认'},
    {'id': 'h1pro', 'name': '妙联宝 StreamDock H1 Pro', 'sdk_class': 'StreamDockH1Pro',
     'vids_pids': [(0x5548, 0x1030), (0x5548, 0x1033)],
     'profile': 'h1pro', 'mapping': 'direct', 'legacy': False,
     'verified': 'SDK键码(单页常用)', 'note': '12键4×3，无官方4×3多场景；提供单页常用'},
]
BY_CLASS = {s['sdk_class']: s for s in SPECS}
BY_ID = {s['id']: s for s in SPECS}

UNSUPPORTED_SDK = {
    'StreamDockN4': 'N4（14键+4旋钮+滑动）',
    'StreamDockN4Pro': 'N4 Pro（14键+4旋钮+滑动）',
}
PREVIEW_ONLY_PROFILES = {
    'plus': 'Stream Deck +（8键4×2+4旋钮）',
    'plus-xl': 'Stream Deck + XL（36键9×4+6旋钮）',
    'galleon': 'Galleon 100 SD（12键3×4+4旋钮）',
    'neo': 'Stream Deck Neo（8键4×2）',
}


def _rev(k, cols, rows):
    if not 1 <= k <= cols * rows:
        return None
    row, col = divmod(k - 1, cols)
    return 1 + (rows - 1 - row) * cols + col


def key_to_sdk(spec, key):
    """Official top-left row-major key -> SDK ButtonKey logical key."""
    p = META[spec['profile']]
    n, cols, rows = int(p['keys']), int(p['columns']), int(p['rows'])
    if not 1 <= key <= n:
        return None
    if spec['mapping'] == 'k1pro_hw':
        return [3, 6, 2, 5, 1, 4][key - 1]
    if spec['mapping'] == 'row_reverse':
        return _rev(key, cols, rows)
    return key


def input_to_key(spec, sdk_key):
    """SDK ButtonKey logical key -> official top-left row-major key."""
    p = META[spec['profile']]
    n, cols, rows = int(p['keys']), int(p['columns']), int(p['rows'])
    if not 1 <= sdk_key <= n:
        return None
    if spec['mapping'] == 'k1pro_hw':
        table = [3, 6, 2, 5, 1, 4]
        return table.index(sdk_key) + 1 if sdk_key in table else None
    if spec['mapping'] == 'row_reverse':
        return _rev(sdk_key, cols, rows)
    return sdk_key


def key_count(spec):
    return int(META[spec['profile']]['keys'])


def device_spec_for(dev):
    cls = type(dev).__name__
    spec = BY_CLASS.get(cls)
    if spec is None:
        return None
    vid = getattr(dev, 'vendor_id', None)
    pid = getattr(dev, 'product_id', None)
    if vid is not None and pid is not None:
        if not any((int(vid), int(pid)) == pair for pair in spec['vids_pids']):
            return None
    return spec


def unsupported_label(dev):
    cls = type(dev).__name__
    return UNSUPPORTED_SDK.get(cls, f'未登记型号 {cls}')


def model_for_legacy():
    return BY_ID['293v2']
