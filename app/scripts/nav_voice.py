"""Only pre-recorded prompts. Never accept user text or a filesystem path."""
from functools import lru_cache
from base64 import b64decode
from zipfile import BadZipFile
from pilot_sound import Clips, pack_file, PACKS
import pilot_models as models
import custom_voice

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

import hashlib, io, wave, zipfile
from pathlib import Path
GROUND_HASH=models.NAV_PINS['ground_prompts.xqv']
GROUND={
  "footMode": "现在开启地面步行导航。",
  "driveMode": "现在开启地面驾驶导航。",
  "flightMode": "现在开启飞行导航。",
  "doorOut": "请走出房门，前往住宿电梯。",
  "habLift": "下一站，住宿电梯。",
  "useLift": "请乘坐电梯前往大厅。",
  "exitLobby": "请从大厅出口前往广场。",
  "toRail": "请前往车站，搭乘前往空港的列车。",
  "a18Next": "下一站，莱克纪念空港。",
  "toShuttle": "请前往接驳站，搭乘前往空港的接驳机。",
  "toPort": "下一站，空港航站楼。",
  "toHall": "请前往航站大厅。",
  "security": "前方是安检区。",
  "passedGate": "已通过安检，请前往飞船呼叫终端。",
  "callPort": "请在空港呼叫飞船。",
  "callStation": "请在大厅呼叫飞船。",
  "hangarLift": "下一站，飞船机库。请前往机库电梯。",
  "findShip": "请前往停机坪，登船入座。",
  "toExit": "请前往出口。",
  "toEntrance": "请前往地下入口。",
  "toElevator": "请前往电梯。",
  "toStairs": "前方是楼梯，请留意楼层。",
  "toBay": "请前往飞船机库。",
  "routeBack": "您偏离了步行路线，正在重新规划。",
  "atGoal": "您已到达目的地附近。",
  "bearingOnly": "当前仅提供目标方向，请留意地形和障碍物。",
  "leaveCar": "已接近目的地，请选择安全位置停车。",
  "leftNow": "请在前方左转。",
  "rightNow": "请在前方右转。",
  "turnBack": "请在前方掉头。",
  "goOn": "请沿当前通道直行。",
  "atPlatform": "前方是站台，请核对乘车方向。",
  "exitStation": "请前往站台，搭乘前往市区的列车。",
  "toLobby": "请前往入站大厅。",
  "driveFar": "前方约一公里。",
  "driveNear": "前方约两百米。",
  "keepLeft": "随后左转。",
  "keepRight": "随后右转。",
  "left5": "前方约五米左转。",
  "right5": "前方约五米右转。",
  "left10": "前方约十米左转。",
  "right10": "前方约十米右转。",
  "left15": "前方约十五米左转。",
  "right15": "前方约十五米右转。",
  "left20": "前方约二十米左转。",
  "right20": "前方约二十米右转。",
  "left30": "前方约三十米左转。",
  "right30": "前方约三十米右转。",
  "left50": "前方约五十米左转。",
  "right50": "前方约五十米右转。",
  "left100": "前方约一百米左转。",
  "right100": "前方约一百米右转。",
  "toPortNB": "下一站，新巴贝奇国际空港。",
  "toPortLV": "下一站，蒂莎空港。",
  "toPortOR": "下一站，顿洛空港。",
  "depart": "请前往空港，准备登船。",
  "exitBunker": "请前往升降井，返回地面。",
  "pad": "请前往停机坪。",
  "goDoor": "请前往入口。",
  "upstairs": "请沿楼梯上楼。",
  "downstairs": "请沿楼梯下楼。",
  "nearGate": "请按现场指引通过安检。",
  "useTram": "请搭乘列车前往空港。",
  "driveNext": "前方接近转弯处，请减速。",
  "modeCarStop": "请先下车，再继续步行导航。",
  "footNear": "已接近目标，请核对入口位置。"
}
PHRASES.update(GROUND)
MARK_CUES={'markPass':'已飞越标记点。','markNear': '即将到达轰炸标记点。', 'markArrive': '已经到达轰炸标记点。', 'markTest': '轰炸点提醒，已开启。'}
PHRASES.update(MARK_CUES)

@lru_cache(maxsize=1)
def _marks():
    import nav_store
    root=Path(__file__).parent/'mark_data'
    if root.is_symlink() or root.is_junction():return {}
    bank=nav_store.Assets(root/'scripts'/'mfd-web')
    try:
        expected={'markPass': '3a6622ae52389c9ee6197bd07a08c67e9d3c4153e223bb406a89043cc8331011', 'markNear': '7805ff79bfcb248d9e64f304e9b44ceed6f66de25fd6c1e235fc632fb0f824ff', 'markArrive': 'bb6ad52ddfa2aeb0cd1c30988897a00821ef4372d67af9b8050009b180489ab9', 'markTest': '4971260b8b24f13944cc17ad416d2d5ae4f98a04f54041e11b6277799cfa2ea5'}
        prompts={}
        for cue,digest in expected.items():
            data=bank.read('nyx/marks/'+cue+'.wav')
            if hashlib.sha256(data).hexdigest()==digest:
                prompts[cue]=data
        return prompts
    finally:
        bank.close()


@lru_cache(maxsize=1)
def _extra(path):
    if path.is_symlink() or path.stat().st_size>26*1024*1024:return {}
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=GROUND_HASH:return {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {i.filename:archive.read(i) for i in archive.infolist()
                if i.compress_type==zipfile.ZIP_STORED and 1000<i.file_size<=300000 and not i.file_size%2}

# Paths change on import even when the MFD stays open in another process.
@lru_cache(maxsize=4)
def _bank(name,path):
    return Clips(name,path)


def _spoken(name,text):
    # Preserve a pre-existing personal bank, using the released cues for gaps.
    first=pack_file(name)
    paths=[first]
    if first.parent==models.ROOT:
        paths.append(models.navigation_file(PACKS[name]))
    for path in paths:
        try:
            sound=_bank(name,path).audio(text,100,1)
            if sound:return b64decode(sound)
        except (BadZipFile,OSError,ValueError,RuntimeError):
            continue
    return None

def prompt(key):
    if not isinstance(key,str):return None
    voice,_,cue=key.partition('/')
    name={'daisy':'黛丝','blue':'蓝菲'}.get(voice)
    if not name or cue not in PHRASES:return None
    recorded=custom_voice.audio('nav_'+cue+'.wav')
    if recorded:return recorded
    try:
        if cue in MARK_CUES:return _marks().get(cue)
        if cue in GROUND:
            pcm=_extra(models.navigation_file('ground_prompts.xqv')).get(key)
            if not pcm:return None
            stream=io.BytesIO()
            with wave.open(stream,'wb') as w:
                w.setparams((1,2,24000,0,'NONE','not compressed'))
                w.writeframes(pcm)
            return stream.getvalue()
        return _spoken(name,PHRASES[cue])
    except (BadZipFile,OSError,ValueError,RuntimeError):
        return None
