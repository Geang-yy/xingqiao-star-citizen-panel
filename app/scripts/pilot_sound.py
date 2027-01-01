"""Offline companion voices. Each local pack contains only 24 kHz mono PCM phrases."""
from zipfile import BadZipFile
import array, base64, io, re, wave, zipfile
import pilot_models as models

PACKS={'黛丝':'daisy.xqv','蓝菲':'blue.xqv'}
DUO='黛丝 + 蓝菲'
def pack_file(name):
    path=models.ROOT/PACKS[name]
    return path if path.is_file() else models.navigation_file(PACKS[name])

def voices():
    found=[name for name in PACKS if pack_file(name).is_file()]
    return ([DUO] if len(found)==2 else [])+found

def speaker(name,line):
    if name!=DUO:return name
    warning=re.search('不足|过低|过高|告警|受损|不符|失败|摧毁|倒地|中断|请检查|警告|危险|未收到|死亡|碰撞|来袭|锁定',line)
    return '蓝菲' if warning else '黛丝'


def chinese(m):
    n=m[0]
    if len(n)>4:return ''.join('零一二三四五六七八九'[int(k)] for k in n)
    word=''
    zero=False
    for index,x in enumerate(n):
        if x=='0':
            zero=True;continue
        if zero and word:word+='零'
        zero=False
        word+='零一二三四五六七八九'[int(x)]+('','十','百','千')[len(n)-1-index]
    if word.startswith('一十'):word=word[1:]
    return word or '零'

class Clips:
    def __init__(self,voice,path=None):
        self.voice=voice
        path=pack_file(voice) if path is None else path
        if path.parent==models.NAV_ROOT:
            models.validated(models.NAV_ROOT,PACKS[voice],models.NAV_PINS)
        with zipfile.ZipFile(path) as z:
            if len(z.infolist())>350 or sum(f.file_size for f in z.infolist())>32*1024*1024:
                raise ValueError('无效语音包')
            self.bank={i.filename:z.read(i) for i in z.infolist() if i.filename and 1000<=i.file_size<=300000 and not i.file_size%2}
        self.keys=sorted(self.bank,key=len,reverse=True)
    def audio(self,text,volume,rate):
        t=re.sub('[，。！？、 ]','',text).replace('-','负')
        if t not in self.bank:t=re.sub(r'[0-9]+',chinese,t)
        data=bytearray()
        while t:
            word=next((k for k in self.keys if t.startswith(k)),None)
            if not word:return None
            if data:data.extend(bytes(900))
            data.extend(self.bank[word])
            t=t[len(word):]
            if len(data)>24_000*2*22:return None
        if not data:return None
        if volume!=100:
            try:
                import audioop
                data=audioop.mul(data,2,volume/100)
            except ImportError:
                data=array.array('h',(round(s*volume/100) for s in array.array('h',data))).tobytes()
        b=io.BytesIO()
        with wave.open(b,'wb') as w:
            w.setparams((1,2,round(24000*(1+.03*(rate-1))),0,'NONE','not compressed'))
            w.writeframes(data)
        return base64.b64encode(b.getvalue()).decode('ascii')
