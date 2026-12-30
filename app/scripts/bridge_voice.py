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
import pilot_sound
import custom_voice
from pilot_input import Microphone

PREFS=Path(USER_DIR)/'pilot-voice.json'
MODES=('关闭','语音演练','实飞指令')
TRIGGERS=('唤醒词','按住右 Ctrl','连续识别')
DEFAULT=dict(mode=0,trigger=0,wake='星桥',voice=(pilot_sound.voices() or [''])[0],volume=80,rate=1,
             alerts=False,enabled=list(ALERTS),aliases={},threshold=88,enhanced=True,auth=False,engine="sensevoice")

def checked(settings):
    c={k:settings.get(k,v) for k,v in DEFAULT.items()}
    for k,a,b in [('mode',0,2),('trigger',0,2),('volume',1,100),('rate',-4,5),('threshold',55,98)]:
        if type(c[k])!=int or not a<=c[k]<=b:raise ValueError('设置数值超出范围')
    if c['engine'] not in pm.ENGINES:raise ValueError('识别模型无效')
    if not re.fullmatch('[一-龥]{2,8}',c['wake']):raise ValueError('唤醒词请用二至八个汉字')
    if type(c['enhanced'])!=bool or type(c['auth'])!=bool:raise ValueError('认证设置不正确')
    if not isinstance(c['voice'],str) or len(c['voice'])>120 or type(c['alerts'])!=bool:raise ValueError('语音设置不正确')
    if not isinstance(c['enabled'],list) or not set(c['enabled'])<=ALERTS.keys():raise ValueError('提醒设置无效')
    if settings.get('logOptions')!=1 and 'enabled' in settings:
        from flight_log import LABELS
        c['enabled']=list(dict.fromkeys([*c['enabled'],*LABELS]))
    if settings.get('fitOptions')!=1 and 'weaponCheck' not in c['enabled']:
        c['enabled']=[*c['enabled'],'weaponCheck']
    if settings.get('fieldOptions')!=1:
        from tactics import OPTIONS
        c['enabled']=list(dict.fromkeys([*c['enabled'],*OPTIONS]))
    if settings.get('insuranceOptions')!=1 and 'loadoutCover' not in c['enabled']:
        c['enabled']=[*c['enabled'],'loadoutCover']
    c['insuranceOptions']=1
    c['fieldOptions']=1
    c['fitOptions']=1
    c['logOptions']=1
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

def phrase(text,cfg,words):
    # Whole phrases only. Keep unknown letters, numbers and negatives out of commands.
    text=re.sub(r'[\s，。！？、,.!?]','',text)
    if cfg['trigger']==0 and cfg['wake']=='星桥' and text.startswith('新桥'):
        text='星桥'+text[2:]
    intent=words.get(text)
    return (text,intent) if intent else None

def verify_speaker(model,profile,data):
    if profile is None:return ''
    if len(data)<8000:return '口令太短，请说完整句'
    if pm.similarity(profile,model.embed(data))<.51:return '声纹不匹配'
    return ''

class DecodeFailure(Exception):
    pass

def recognize(model,profile,event,cfg,words,audio):
    if not model or not model.asr:
        hit=accepted(event,words,cfg['threshold'])
        if hit and profile is not None:
            return hit,verify_speaker(model,profile,pm.waveform(event.get('wav','')))
        return hit,''
    sample=event.get('wav')
    if not sample:return None,'音频缺失'
    try:data=pm.waveform(sample)
    except (ValueError,EOFError):return None,''
    try:text=model.transcribe(data)
    except (ValueError,OSError,RuntimeError) as exc:raise DecodeFailure() from exc
    hit=phrase(text,cfg,words)
    if not hit:return None,''
    reason=verify_speaker(model,profile,data)
    if reason:return None,reason
    if hit[1].key in DANGER or hit[1].kind=='confirm':
        # Independent constrained-grammar check on the same audio before either step.
        secondary=accepted(audio.review(sample),words,cfg['threshold'])
        if secondary!=hit:return None,'应急口令未通过 Windows 复核'
    return hit,''

class Voice:
    def __init__(self,hub):
        self.hub=hub
        self.audio=None
        self.history=[]
        self.status='已关闭'
        self.stop=None
        self.preview=None
        self.window=None
        self.worker_lock=threading.Lock()
        self.apply(read_settings())
    def note(self,msg):
        self.history=([time.strftime('%H:%M:%S')+'   '+msg]+self.history)[:10]
    def close(self):
        if self.stop:self.stop.set()
        if self.audio:self.audio.close()
        self.audio=None
        self.stop=None
        self.preview=None
        self.testing=False
        self.status='已关闭'
    def apply(self,cfg,test=''):
        cfg=checked(cfg)
        self.close()
        self.testing=bool(test)
        if not test:
            self.cfg=cfg
            self.retry_recordings=False
        if not (cfg['mode'] or cfg['alerts'] or test):return
        self.status='启动中'
        self.stop=threading.Event()
        threading.Thread(target=self.work,args=(self.stop,cfg,test),daemon=True).start()
    def preview_line(self,txt,cfg):
        if not self.testing and (self.audio or self.status=='启动中'):
            self.preview=(txt,cfg)
        else:
            self.apply(dict(cfg,mode=0,alerts=False),txt)
    def work(self,stop,cfg,test):
        with self.worker_lock:
            if not stop.is_set():self.session(stop,cfg,test)

    def session(self,stop,cfg,test):
        words=dictionary(cfg)
        pilot=Pilot(self.hub)
        alerts=Alerts()
        audio=None
        ready=False
        speaking=False
        prev=None
        recent_scene=None
        stable_since=0
        cooldown=0
        started=time.monotonic()
        model=profile=mic=None
        try:
            # A saved offline/verified setup may outlive the optional package.
            # Fail closed for commands, including Windows commands with speaker
            # verification. Preserve both the saved preferences and independent alerts.
            blocked=''
            if words and (cfg['auth'] or cfg['enhanced']):
                if not pm.available():
                    blocked='请导入语音包'
                elif cfg['auth']:
                    try:profile=pm.read_signature()
                    except Exception:profile=None
                    if profile is None:blocked='请重新录入声纹'
                if not blocked:
                    try:model=pm.Models(cfg['enhanced'],cfg['auth'],cfg['engine'])
                    except (OSError,ValueError,RuntimeError):blocked='请检查语音包'
                if blocked:
                    words={}
                    profile=None
                    if not (cfg['alerts'] or test):
                        if not stop.is_set():
                            self.status='指令暂停 · '+blocked
                            self.note(self.status)
                        return
            ctrl=cfg['trigger']==1 and bool(words)
            listening=bool(words) and not ctrl
            offline=bool(model and model.asr)
            def update_status():
                self.status=(MODES[cfg['mode']] if words else '仅提醒') if not test else '试听中'
                if blocked:self.status+=' · 指令暂停，'+blocked
                if profile is not None:self.status+=' · 声纹验证中'
                if offline:
                    self.status+=' · '+pm.ENGINES[model.engine]+' / CPU'
                    if model.fallback:self.status+='（备用）'
                elif words:self.status+=' · Windows'

            if stop.is_set():return
            audio=Audio(dict(words=list(words),offline=offline,listen=listening and not offline,
                             voice=cfg['voice'],volume=cfg['volume'],rate=cfg['rate'],audio=bool(model),
                             allowRecorded=isinstance(test,bytes) or custom_voice.status()[0]))
            if stop.is_set():return
            self.audio=audio
            while not stop.wait(.045):
                now=time.monotonic()
                if now-started>15 and not ready:raise TimeoutError()
                if ready and ctrl:
                    pressed=bool(ctypes.windll.user32.GetAsyncKeyState(0xA3)&0x8000)
                    if listening!=pressed:
                        listening=pressed
                        if not offline:audio.send(listen=pressed)
                line=''
                try:stamp,event=audio.events.get_nowait()
                except queue.Empty:event={}
                if event.get('error'):
                    self.status=event['error']
                    if not test and cfg['alerts'] and not cfg['mode'] and self.status=='缺少 Windows 中文朗读语音':
                        self.retry_recordings=True
                    self.note(self.status)
                    return
                if 'ready' in event:
                    ready=True
                    if event.get('recordedOnly'):
                        # Keep the existing command lockout if emergency confirmations cannot be read.
                        if words:blocked='缺少 Windows 中文朗读'
                        words={}
                        ctrl=listening=offline=False
                        if not (cfg['alerts'] or test):
                            self.status='指令暂停 · '+blocked
                            self.note(self.status)
                            return
                    update_status()
                    if event.get('recordedOnly'):self.status+=' · 缺句静音'
                    self.note(self.status+' · '+event['ready'])
                    if test:line=test
                if not ready:continue
                if 'done' in event:
                    speaking=False
                    if event.get('missing'):
                        self.note('无对应录音，缺少 Windows 中文朗读')
                    if test and not (cfg['mode'] or cfg['alerts']):
                        self.status='无录音，缺少中文朗读' if event.get('missing') else '已关闭'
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
                if offline and not speaking and not line:
                    if listening and mic is None:
                        try:mic=Microphone()
                        except OSError:
                            self.status='请检查默认麦克风和录音权限'
                            self.note(self.status)
                            return
                    sample=mic.poll() if mic else None
                    if not listening and mic:
                        sample=sample or mic.endpoint.finish()
                        mic.close()
                        mic=None
                    if sample:
                        stamp=time.monotonic()
                        event={'wav':sample}
                    sample=None
                received='wav' in event if offline else 'heard' in event
                if words and received and not speaking and now-stamp<.9 and not stop.is_set():
                    try:
                        hit,reason=recognize(model,profile,event,cfg,words,audio)
                    except DecodeFailure:
                        pilot.pending=None
                        if not offline or model.engine!='sensevoice':raise
                        if mic:mic.close();mic=None
                        model.use_backup()
                        update_status()
                        self.note('SenseVoice 异常，已切换至 Paraformer，请重说')
                        continue
                    finally:event.clear()
                    if reason or time.monotonic()-stamp>1.8:
                        pilot.pending=None
                        self.note((reason or '口令已过期')+'，未执行')
                        continue
                    if hit:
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
                        if not offline or cfg['trigger']!=0:self.note('没有匹配完整口令，未执行')
                if not speaking and not line and self.preview and not pilot.pending:
                    (line,preview),self.preview=self.preview,None
                    if mic:mic.close();mic=None
                    speaking=True
                    audio.send(say=line,preview={k:preview[k] for k in ('volume','voice','rate')})
                    continue
                if cfg['alerts'] and scene and not (mic and mic.endpoint.active):
                    flags=cfg['enabled']
                    if hasattr(getattr(self.hub,'log_reader',None),'rec'):
                        flags=[k for k in flags if k!='qt']
                    notice=alerts.tick(mfd.encode(snap,0),flags,now,
                              not line and not speaking and not pilot.pending and now>=cooldown)
                    if not (notice or line or speaking or pilot.pending) and now>=cooldown:
                        reader=getattr(self.hub,'log_reader',None)
                        if reader is not None and snap['latest'].game.state==3:
                            notice=reader.next_voice(cfg['enabled'],now,started)
                    if notice:
                        line=notice
                        self.note('提醒 · '+line)
                if line and not stop.is_set():
                    if mic:mic.close();mic=None
                    speaking=True
                    cooldown=now+1.2
                    audio.send(say=line)
        except Exception as exc:
            if not stop.is_set():
                self.status='语音暂停 · '+('检查本地语音资源' if isinstance(exc,(OSError,ValueError)) else type(exc).__name__)
                self.note(self.status)
        finally:
            if mic:mic.close()
            if model:model.close()
            if audio:
                if self.audio is audio:self.audio=None
                audio.close()
