import sys,os,ctypes
from pathlib import Path
ROOT=Path(__file__).resolve().parent
APP=ROOT/'app'
for k,name in [('TCL_LIBRARY','tcl8.6'),('TK_LIBRARY','tk8.6')]:
    os.environ[k]=str(ROOT/'runtime'/'tcl'/name)
for key in ('TCLLIBPATH','TKPATH','TCL_PACKAGE_PATH','TCL_TM_PATH'):
    os.environ.pop(key,None)
sys.path[:0]=[str(APP/'scripts'),str(APP/'gen'),str(APP/'StreamDock-Device-SDK-main/Python-SDK/src')]
os.chdir(ROOT)
import xq_patch
def run():
    if not xq_patch.before_start():return 0
    if not (APP/'portable.flag').exists():
        raise RuntimeError('incomplete archive')
    import hub_gui
    if xq_patch._SESSION or sys.argv[1:]==['--check']:
        xq_patch.check_version(hub_gui.hub_public.BASE)
    if sys.argv[1:]==['--check']:
        import tkinter as tk,connection_code,hub_config,deck_profiles as P
        import xq_updates,xq_update_ui
        import deck_devices as D,panel_zh,hub_preview,deck_check
        from PIL import ImageTk
        assert connection_code.PORTABLE and hub_config.DEFAULT_PATH.parent==connection_code.USER_DIR
        assert all(Path(p).resolve().is_relative_to(ROOT) for p in sys.path if p),sys.path
        r=tk.Tk();r.withdraw()
        for slug in P.ALL_PROFILES:
            m=P.load_profile(slug)
            for page in m['pages']:
                for cell in page['cells'].values():
                    tile=panel_zh.render_image(P.preview_visual(cell))
                    assert tile.size==(100,100)
        ImageTk.PhotoImage(tile,master=r)
        r.destroy()
        print('OK: Python',sys.version.split()[0],'Tk',tk.TkVersion,'profiles',len(P.ALL_PROFILES),'models',len(D.SPECS))
        return 0
    if sys.argv[1:]==['--direction']:
        import deck_check, hub_public, tkinter as tk
        root=tk.Tk();root.withdraw()
        hub_public.fit_desktop(root)
        try:
            if not hub_public.confirm(root):return 0
        finally:root.destroy()
        return deck_check.main([])
    if sys.argv[1:]==['--mfd']:
        return hub_gui.main(['--mfd'])
    return hub_gui.main(['--background'] if sys.argv[1:]==['--background'] else [])
if __name__=='__main__':
    try:rc=run()
    except Exception as exc:
        if sys.argv[1:]==['--check'] or xq_patch._SESSION:raise
        ctypes.windll.user32.MessageBoxW(0,'启动失败。请完整解压到本地文件夹，确认系统有微软雅黑字体，并检查说明文件。\n错误类型：'+type(exc).__name__,'星桥 · 多屏中文控制中心',16)
        rc=2
    sys.exit(rc)

