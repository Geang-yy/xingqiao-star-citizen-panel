"""Only pre-recorded prompts. Never accept user text or a filesystem path."""
from functools import lru_cache
from base64 import b64decode
from zipfile import BadZipFile
from pilot_sound import Clips

PHRASES={
    "start": "导航已开始，请确认量子目标。",
    "direct": "前方航线畅通，请按游戏引导校准。",
    "blocked": "前方有天体遮挡，暂时无法直达。",
    "detour": "已为你规划绕行路线，请先前往中转点。",
    "next": "已接近中转点，请切换到下一航段。",
    "replan": "航线已更新，请确认新的目标。",
    "local": "已进入目标天体范围，请直接选择地表量子点。",
    "surface": "已接近目标天体，请切换到地表导航。",
    "manual": "请先飞离遮挡区域，再重新校准。",
    "lost": "定位信号中断，航线引导已暂停。",
    "restored": "定位已恢复，继续为你导航。",
    "arrive": "已接近目的地，本次导航结束。",
    "cancel": "导航已结束。",
    "near": "即将抵达，请留意退出量子后的速度。",
    "drop": "已退出量子飞行，请检查前方空域。",
    "fuel": "量子燃料不足，请留意补给。",
    "engage": "量子飞行开始。",
    "align": "量子引擎正在准备，请对准目标。",
    "change": "当前量子目标与航线不符，请核对。",
    "gate": "前方是星系跳点，请按游戏提示完成穿越。",
    "station": "即将抵达空间站，请准备联系空管。",
    "offline": "正在等待定位，请检查随动设置。",
    "orbit": "请先抵达目标天体附近，再选择地表量子点。",
    "unverified": "目标坐标待确认，请以游戏星图为准。",
    "metro": "已开启到站提醒。",
    "transfer": "前方需要换乘，请留意站台方向。",
    "train": "即将到站，请准备下车。",
    "wrong": "可能偏离路线，已重新规划。",
    "trainNext": "下一站信息已更新，请核对站牌。",
    "test": "星桥导航已就绪，祝你一路顺风。",
    "walk": "已进入步行区域，请留意入口和楼层。",
    "hold": "当前星系与目的地不同，请先选择星系跳点。",
    "pause": "请先离开大气层，再校准量子目标。",
    "to_stanton4": "下一站，微科。",
    "to_stanton3": "下一站，弧科。",
    "to_stanton2": "下一站，十字军星。",
    "to_stanton1": "下一站，赫斯顿。",
    "to_rs_ext_mic-leo1": "下一站，特雷斯勒港。",
    "to_rs_ext_cru-leo1": "下一站，炽天使空间站。",
    "to_rs_ext_hur-leo1": "下一站，埃弗鲁斯港。",
    "to_rs_ext_arc-leo1": "下一站，拜基尼角。",
    "to_glaciemring_segment_levski": "下一站，德拉玛，列夫斯基。",
    "to_nyx1": "下一站，尼克斯一号。",
    "to_pyro1": "下一站，派罗一号。",
    "to_pyro2": "下一站，派罗二号。",
    "to_pyro3": "下一站，派罗三号。",
    "to_pyro4": "下一站，派罗四号。",
    "to_pyro5": "下一站，派罗五号。",
    "to_pyro6": "下一站，派罗六号。",
    "jump_stanton": "前往，斯坦顿跃迁点。",
    "jump_pyro": "前往，派罗跃迁点。",
    "jump_nyx": "前往，尼克斯跃迁点。",
    "city_area18": "前往，十八区。",
    "city_newbab": "前往，新巴贝奇。",
    "city_orison": "前往，奥里森。",
    "city_lorville": "前往，洛维尔。"
}

@lru_cache(maxsize=2)
def _bank(name):
    return Clips(name)

def prompt(key):
    voice,_,cue=key.partition('/')
    name={'daisy':'黛丝','blue':'蓝菲'}.get(voice)
    if not name or cue not in PHRASES:return None
    try:
        sound=_bank(name).audio(PHRASES[cue],100,1)
        return b64decode(sound) if sound else None
    except (BadZipFile,OSError,ValueError,RuntimeError):
        return None
