"""方向检查（只点灯，不连游戏、不读口令、不发动作）。

对受支持的主屏按 1..N 编号点亮；按一下按键，看终端回显的编号/行列是否
和屏幕上一致。发现不一致就先停下，把屏幕编号和回显告诉维护者，别上线。
有桥在运行时拒绝打开同一台设备（避免抢设备）。
"""
import argparse
import sys
import time
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJ / 'StreamDock-Device-SDK-main' / 'Python-SDK' / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw, ImageFont
from StreamDock.DeviceManager import DeviceManager
from deck_devices import (device_spec_for, unsupported_label, input_to_key,
                          key_to_sdk, key_count, META as DEVMETA)
from launcher import existing_bridge_pids


def make_check_icon(path, n, cols, rows):
    x, y = (n - 1) % cols, (n - 1) // cols
    im = Image.new('RGB', (100, 100), '#071422')
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, 97, 97), radius=9, outline='#49dcff', width=3)
    try:
        f = ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc', 34)
        small = ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc', 14)
    except Exception:
        f = small = ImageFont.load_default()
    d.text((50, 44), str(n), font=f, fill='#f4faff', anchor='mm')
    d.text((50, 78), f'第{y + 1}排 第{x + 1}列', font=small, fill='#49dcff', anchor='mm')
    im.save(path, 'PNG')


def main(argv=None):
    # Match both launchers, including the multi-panel hub. Never re-init its USB device.
    from single_instance import acquire,release
    lock=acquire()
    if lock is None:
        print('多屏控制中心、面板或方向检查正在运行，请先关闭再检查。')
        return 0
    try:
        return check_direction(argv)
    finally:
        release(lock)


def check_direction(argv=None):
    ap = argparse.ArgumentParser(description='妙联宝按键方向检查（只点灯，不发动作）')
    ap.add_argument('--seconds', type=float, default=30.0)
    args = ap.parse_args(argv)
    pids = existing_bridge_pids()
    if pids:
        print('检测到星公民面板正在运行（PID: %s）。请先关闭它，再做方向检查。' % ','.join(map(str, pids)))
        return 0
    mgr = DeviceManager()
    devs = mgr.enumerate()
    if len(devs) != 1:
        print('需要恰好一台妙联宝设备；当前发现 %d 台，已停下。' % len(devs))
        return 2
    dev = devs[0]
    spec = device_spec_for(dev)
    if spec is None:
        print(f'不支持/未登记设备 {type(dev).__name__}（{unsupported_label(dev)}），不打开。')
        return 2
    n = key_count(spec)
    m = DEVMETA[spec['profile']]
    cols, rows = int(m['columns']), int(m['rows'])
    from connection_code import USER_DIR
    outdir = USER_DIR / 'check-icons'
    outdir.mkdir(parents=True, exist_ok=True)
    if not dev.open():
        print('打开设备失败。')
        return 3
    dev.init()
    try:
        dev.set_brightness(90)
    except Exception:
        pass
    print(f'设备：{spec["name"]}（{spec["id"]}，{n}键，{cols}列×{rows}排，{spec["verified"]}）')
    print('屏幕按 1..%d 编号（大数字=按键编号，小字=第几排/第几列）。只点灯，不会连游戏。' % n)
    for k in range(1, n + 1):
        p = outdir / f'check{k}.png'
        make_check_icon(p, k, cols, rows)
        sdk = key_to_sdk(spec, k)
        if sdk is None:
            continue
        try:
            dev.set_key_image(sdk, str(p))
        except Exception as e:
            print(f'点灯 {k} 失败: {e}')
    try:
        dev.refresh()
    except Exception as e:
        print(f'刷新失败: {e}')
    seen = []
    end = time.monotonic() + args.seconds

    def on_key(device, event):
        key = getattr(event, 'key', None)
        if key is None:
            return
        state = int(getattr(event, 'state', 0))
        sdk = int(key)
        official = input_to_key(spec, sdk)
        if state == 1:
            seen.append((sdk, official))
            print(f'回显：SDK键{sdk} → 屏幕编号{official or "?"}', flush=True)

    dev.set_key_callback(on_key)
    print(f'请逐个按主键核对；{args.seconds:.0f} 秒后自动结束（Ctrl+C 可提前）。')
    try:
        while time.monotonic() < end:
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            dev.close()
        except Exception:
            pass
    if not seen:
        print('没有收到按键；若按了没回显，检查连接/权限。')
    else:
        print('已收到按键：', ', '.join(f'S{sdk}→{off}' for sdk, off in seen))
    print('如果屏幕编号和回显不一致，先不要上线动作，把编号/回显发给维护者校准。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
