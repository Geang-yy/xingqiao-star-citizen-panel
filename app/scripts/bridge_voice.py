"""Local voice session. No audio, phrases or commands supplied by LAN clients."""
import ctypes
import json
import os
import queue
import re
import tempfile
import threading
import time
from pathlib import Path

import mfd
from bridge_audio import Audio
from bridge_commands import Alerts, ALERTS, Pilot, vocabulary, DANGER
from connection_code import USER_DIR
import pilot_models as pm

PREFS=Path(USER_DIR)/'pilot-voice.json'
MODES=('关闭','语音演练','实飞指令')
TRIGGERS=('唤醒词','按住右 Ctrl','连续识别')
DEFAULT=dict(mode=0,trigger=0,wake='星桥',voice='',volume=80,rate=1,
             alerts=False,enabled=list(ALERTS),aliases={},threshold=88,enhanced=True,auth=False)

def checked(settings):
    c={k:settings.get(k,v) for k,v in DEFAULT.items()}
    for k,a,b in [('mode',0,2),('trigger',0,2),('volume',1,100),('rate',-4,5),('threshold',55,98)]:
        if type(c[k])!=int or not a<=c[k]<=b:raise ValueError('设置数值超出范围')
    if not re.fullmatch('[一-龥]{2,8}',c['wake']):raise ValueError('唤醒词请用二至八个汉字')
    if type(c['enhanced'])!=bool or type(c['auth'])!=bool:raise ValueError('认证设置不正确')
    if not isinstance(c['voice'],str) or len(c['voice'])>120 or type(c['alerts'])!=bool:raise ValueError('语音设置不正确')
    if not isinstance(c['enabled'],list) or not set(c['enabled'])<=ALERTS.keys():raise ValueError('提醒设置无效')
    if not isinstance(c['aliases'],dict):raise ValueError('别名列表无效')
    vocabulary(c['aliases'])
    return c

def read_settings():
    try:
        if PREFS.stat().st_size<65536:return checked(json.loads(PREFS.read_bytes()))
    except (OSError,ValueError,TypeError,AttributeError):pass
    return checked({})

def save_settings(cfg):
    PREFS.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=PREFS.parent,delete=False) as f:
        f.write(json.dumps(checked(cfg),ensure_ascii=False).encode())
    try:os.replace(f.name,PREFS)
    finally:Path(f.name).unlink(missing_ok=True)

def dictionary(cfg):
    if not cfg['mode']:return {}
    prefix=cfg['wake'] if cfg['trigger']==0 else ''
    return {prefix+k:v for k,v in vocabulary(cfg['aliases']).items()}

def accepted(event,words,threshold):
    text=re.sub(r'[\s，。！？、,.!?]','',event.get('heard',''))
    intent=words.get(text)
    if not intent:return None
    limit=max(threshold,88 if intent.kind=='confirm' or intent.key in DANGER else 0)
    if event.get('score',0)*100<limit:return None
    return text,intent

def verify(model,profile,event,cfg,words,hit):
    if not model:return ''
    try:
        data=pm.waveform(event.get('wav',''))
        if profile is not None:
            if len(data)<8000:return '口令太短，请说完整句'
            score=pm.similarity(profile,model.embed(data))
            if score<.51:return '声纹不匹配'
        if model.asr:
            heard=re.sub('[^一-龥]','',model.transcribe(data))
            if not heard:return '未听清'
            requested,intent=hit
            skip=len(cfg['wake']) if cfg['trigger']==0 else 0
            key=requested[skip:]
            # The closed grammar supplies the wake word. Reject contradicting speech
            # from the same recording, especially negations outside that grammar.
            body=heard[skip:] if len(heard)>skip else heard
            if heard.endswith(key):body=key
            if (len(heard)>len(requested) or
                (intent.kind=='action' and len(body)>len(key) and body.startswith(key)) or
                (any(n in heard for n in ('不要','不用','先别','别再','别开','别关','不许','不能','不想','别动','不要再'))
                 and intent.kind!='cancel' and not any(n in key for n in ('不要','不用','别动')))):
                return '听到否定或多余内容'
            if body.startswith(('取消','算了')) and intent.kind!='cancel' and not key.startswith('取消'):
                return '已取消'
            if any(body.startswith(a) and key.startswith(b) for a,b in
                   [('打开','关闭'),('关闭','打开'),('开','关'),('关','开'),('收','放'),('放','收'),('解锁','锁'),('锁','解锁')]):
                return '动作方向不一致'
            alt=words.get(requested[:skip]+body)
            if alt and alt!=intent:return '口令核对不一致'
            if intent.key in DANGER:
                def standard(s):
                    return s.replace('易报','易爆').replace('弹设','弹射').replace('自会','自毁')
                if not standard(heard).endswith(key):return '应急口令核对不一致'
    except (ValueError,KeyError,OSError,EOFError,TypeError):return '音频核对失败'
    return ''

class Voice:
    def __init__(self,hub):
        self.hub=hub
        self.audio=None
        self.history=[]
        self.status='已关闭'
        self.stop=None
        self.preview=None
        self.window=None
        self.apply(read_settings())
    def note(self,msg):
        self.history=([time.strftime('%H:%M:%S')+'   '+msg]+self.history)[:10]
    def close(self):
        if self.stop:self.stop.set()
        if self.audio:self.audio.close()
        self.audio=None
        self.stop=None
        self.preview=None
        self.status='已关闭'
    def apply(self,cfg,test=''):
        cfg=checked(cfg)
        self.close()
        self.cfg=cfg
        if not (cfg['mode'] or cfg['alerts'] or test):return
        self.status='启动中'
        self.stop=threading.Event()
        threading.Thread(target=self.work,args=(self.stop,cfg,test),daemon=True).start()
    def preview_line(self,txt,cfg):
        if self.audio:
            self.preview=(txt,cfg)
        else:
            self.apply(dict(cfg,mode=0,alerts=False),txt)
    def work(self,stop,cfg,test):
        words=dictionary(cfg)
        pilot=Pilot(self.hub)
        alerts=Alerts()
        ctrl=cfg['trigger']==1 and bool(words)
        listening=bool(words) and not ctrl
        audio=None
        ready=False
        speaking=False
        prev=None
        recent_scene=None
        stable_since=0
        cooldown=0
        started=time.monotonic()
        model=profile=None
        try:
            if words and cfg['auth']:
                try:profile=pm.read_signature()
                except Exception:
                    if not stop.is_set():self.status='未启动 · 请重新录入声纹'
                    return
            if words and (cfg['auth'] or (cfg['enhanced'] and pm.available())):
                model=pm.Models(cfg['enhanced'],cfg['auth'])
            if stop.is_set():return
            audio=Audio(dict(words=list(words),listen=listening,voice=cfg['voice'],volume=cfg['volume'],rate=cfg['rate'],audio=bool(model)))
            if stop.is_set():return
            self.audio=audio
            while not stop.wait(.045):
                now=time.monotonic()
                if now-started>15 and not ready:raise TimeoutError()
                if ready and ctrl:
                    pressed=bool(ctypes.windll.user32.GetAsyncKeyState(0xA3)&0x8000)
                    if listening!=pressed:
                        listening=pressed
                        audio.send(listen=pressed)
                line=''
                try:stamp,event=audio.events.get_nowait()
                except queue.Empty:event={}
                if event.get('error'):
                    self.status=event['error']
                    self.note(self.status)
                    return
                if 'ready' in event:
                    ready=True
                    self.status=(MODES[cfg['mode']] if words else '仅提醒') if not test else '试听中'
                    if profile is not None:self.status+=' · 声纹验证中'
                    if model and model.asr:self.status+=' · 中文增强'
                    self.note(self.status+' · '+event['ready'])
                    if test:line=test
                if not ready:continue
                if 'done' in event:
                    speaking=False
                    if test and not (cfg['mode'] or cfg['alerts']):
                        self.status='已关闭'
                        return
                if test and not words and not cfg['alerts']:
                    if line:audio.send(say=line)
                    continue
                snap,scene,_=pilot.sample(now)
                if scene!=recent_scene:
                    stable_since=now
                    recent_scene=scene
                ship=scene[1:5] if scene else None
                if ship!=prev:
                    alerts.reset()
                    prev=ship
                if 'heard' in event and not speaking and now-stamp<.9 and not stop.is_set():
                    hit=accepted(event,words,cfg['threshold'])
                    if hit:
                        reason=verify(model,profile,event,cfg,words,hit)
                        event.clear()
                        if reason or time.monotonic()-stamp>1.8:
                            pilot.pending=None
                            self.note((reason or '口令已过期')+'，未执行')
                            continue
                        text,intent=hit
                        if stop.is_set():return
                        if scene and cfg['mode']==2 and intent.kind in ('action','confirm') and stamp-stable_since<.4:
                            line='场景已改变，请重试'
                            pilot.pending=None
                        else:line=pilot.run(intent,cfg['mode']==2,time.monotonic(),stop.is_set)
                        if stop.is_set():return
                        self.note(text+' → '+line)
                    else:
                        pilot.pending=None
                        self.note('识别把握不足，未执行')
                if not speaking and not line and self.preview and not pilot.pending:
                    (line,preview),self.preview=self.preview,None
                    speaking=True
                    audio.send(say=line,preview={k:preview[k] for k in ('volume','voice','rate')})
                    continue
                if cfg['alerts'] and scene:
                    notice=alerts.tick(mfd.encode(snap,0),cfg['enabled'],now,
                              not line and not speaking and not pilot.pending and now>=cooldown)
                    if notice:
                        line=notice
                        self.note('提醒 · '+line)
                if line and not stop.is_set():
                    speaking=True
                    cooldown=now+1.2
                    audio.send(say=line)
        except Exception as exc:
            if not stop.is_set():
                self.status='语音暂停 · '+type(exc).__name__
                self.note(self.status)
        finally:
            if model:model.close()
            if audio:
                if self.audio is audio:self.audio=None
                audio.close()
