"""On-demand enrollment from this application's own mic session only."""
import queue
import random
import threading
import time
from bridge_audio import Audio
import pilot_models as pm

class Enrollment:
    def __init__(self):
        self.messages=queue.Queue()
        self.stop=threading.Event()
        self.samples=[]
        self.done=False
        self.audio=None
        self.order=list(pm.ENROLL)
        random.SystemRandom().shuffle(self.order)
        threading.Thread(target=self.run,daemon=True).start()
    def cancel(self):
        self.stop.set()
        self.samples.clear()
        if self.audio:self.audio.close()
    def run(self):
        model=audio=None
        try:
            model=pm.Models(False,True)
            if self.stop.is_set():return
            audio=Audio(dict(words=self.order,listen=False,audio=True,voice='',volume=65,rate=1))
            self.audio=audio
            deadline=time.monotonic()+100
            def prompt(prefix='请朗读'):
                self.messages.put(('active',prefix+'  '+str(len(self.samples)+1)+'/5    '+self.order[len(self.samples)]))
            while not self.stop.is_set():
                if time.monotonic()>deadline:raise TimeoutError()
                try:_,evt=audio.events.get(timeout=.2)
                except queue.Empty:continue
                if self.stop.is_set():break
                if 'error' in evt:raise RuntimeError()
                if 'ready' in evt:
                    prompt();audio.send(listen=True);continue
                index=len(self.samples)
                if evt.get('heard','').replace(' ','')!=self.order[index] or evt.get('score',0)<.68:
                    prompt('请再读一次');continue
                try:
                    x=pm.waveform(evt['wav'])
                    if len(x)<16000:raise ValueError()
                    vec=model.embed(x)
                except (KeyError,ValueError,EOFError):
                    prompt('请放慢重读');continue
                if self.stop.is_set():break
                if any(pm.similarity(vec,v)<.43 for v in self.samples):
                    prompt('声音不一致，请重读');continue
                self.samples.append(vec)
                if len(self.samples)==len(self.order):
                    self.done=True
                    self.messages.put(('done','五句已收齐。点「保存并应用」在本机加密保存并启用。'))
                    return
                prompt()
        except Exception:
            self.messages.put(('error','录入未完成。请检查本机语音资源和麦克风，重新录入。'))
        finally:
            if not self.done:self.samples.clear()
            if audio:audio.close()
            if model:model.close()
            self.audio=None
