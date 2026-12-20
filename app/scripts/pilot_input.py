"""Default Windows input only. 20 ms mono PCM blocks, endpointing in memory."""
import ctypes as C
import io
import math
import wave
from collections import deque

U32=C.c_uint32
U16=C.c_uint16
PTR=C.c_void_p
class Format(C.Structure):
    _pack_=1
    _fields_=[('tag',U16),('channels',U16),('hz',U32),('rate',U32),
              ('align',U16),('bits',U16),('extra',U16)]

class Header(C.Structure):
    _fields_=[('data',PTR),('size',U32),('used',U32),('user',PTR),
              ('flags',U32),('loops',U32),('next',PTR),('reserved',PTR)]

def wav(pcm):
    stream=io.BytesIO()
    with wave.open(stream,'wb') as writer:
        writer.setparams((1,2,16000,0,'NONE','not compressed'))
        writer.writeframes(pcm)
    return stream.getvalue()

class Endpoint:
    def __init__(self):
        self.floor=65
        self.reset()
    def reset(self):
        self.lead=deque(maxlen=10)
        self.active=[]
        self.voiced=self.quiet=self.run=0
        self.overlong=False
    def finish(self):
        audio=None
        if self.active and self.voiced>=8 and not self.overlong:
            audio=wav(b''.join(self.active))
        self.reset()
        return audio
    def feed(self,block):
        if len(block)!=640:
            self.reset()
            return
        pcm=memoryview(block).cast('h')
        vol=math.sqrt(sum(x*x for x in pcm)/320)
        loud=vol>max(125,self.floor*(2.0 if self.active else 3.0))
        self.quiet=0 if loud else self.quiet+1
        if self.overlong:
            if self.quiet>=18:self.reset()
            return
        if not self.active:
            self.lead.append(block)
            self.run=self.run+1 if loud else 0
            if not loud:self.floor=.96*self.floor+.04*min(vol,600)
            if self.run>=2:
                self.active=list(self.lead)
                self.voiced=self.run
            return
        self.active.append(block)
        if loud:self.voiced+=1
        if len(self.active)>395:
            # Never execute a command parsed from the tail of an overlong utterance.
            self.active=[]
            self.overlong=True
        elif self.quiet>=18:return self.finish()

class Microphone:
    """All calls including close are made by the voice worker, never by the UI."""
    def __init__(self):
        self.lib=C.WinDLL('winmm.dll',winmode=0x800)
        self.handle=PTR()
        self.buffers=[]
        self.index=0
        self.endpoint=Endpoint()
        for name,args in [('Open',[C.POINTER(PTR),U32,C.POINTER(Format),PTR,PTR,U32]),
                          ('PrepareHeader',[PTR,C.POINTER(Header),U32]),
                          ('AddBuffer',[PTR,C.POINTER(Header),U32]),
                          ('Start',[PTR]),('Reset',[PTR]),
                          ('UnprepareHeader',[PTR,C.POINTER(Header),U32]),('Close',[PTR])]:
            fn=getattr(self.lib,'waveIn'+name)
            fn.argtypes=args
            fn.restype=U32
            setattr(self,name,fn)
        fmt=Format(1,1,16000,32000,2,16,0)
        self.check(self.Open(C.byref(self.handle),0xffffffff,C.byref(fmt),None,None,0))
        try:
            for _ in range(40):
                block=C.create_string_buffer(640)
                h=Header(C.addressof(block),640)
                self.check(self.PrepareHeader(self.handle,C.byref(h),C.sizeof(h)))
                self.buffers.append((h,block))
                self.check(self.AddBuffer(self.handle,C.byref(h),C.sizeof(h)))
            self.check(self.Start(self.handle))
        except BaseException:
            self.close()
            raise
    @staticmethod
    def check(code):
        if code:raise OSError(code,'请检查默认麦克风与录音权限')
    def poll(self):
        if all(h.flags&1 for h,_ in self.buffers):
            # A backlog can contain old or truncated instructions. Discard it.
            self.endpoint.reset()
            for off in range(len(self.buffers)):
                h,_=self.buffers[(self.index+off)%len(self.buffers)]
                self.check(self.AddBuffer(self.handle,C.byref(h),C.sizeof(h)))
            return
        for _ in self.buffers:
            h,block=self.buffers[self.index]
            if not h.flags&1:break
            data=block.raw[:h.used]
            self.check(self.AddBuffer(self.handle,C.byref(h),C.sizeof(h)))
            self.index=(self.index+1)%len(self.buffers)
            audio=self.endpoint.feed(data)
            if audio:return audio
    def close(self):
        if self.handle:
            self.Reset(self.handle)
            for h,_ in self.buffers:
                self.UnprepareHeader(self.handle,C.byref(h),C.sizeof(h))
            self.Close(self.handle)
            self.handle=None
            self.buffers.clear()
            self.endpoint.reset()
