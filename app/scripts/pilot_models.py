"""Offline speech verification. Exact binary/model pins, no automatic downloads."""
import array
import base64
import ctypes as C
import hashlib
import io
import math
import os
import struct
import tempfile
import wave
from pathlib import Path

from connection_code import USER_DIR, _protect
from pilot_abi import OfflineRecognizerConfig, SpeakerEmbeddingExtractorConfig

ROOT=Path(USER_DIR)/'speech-v1'
TEMPLATE=Path(USER_DIR)/'pilot-signature.dat'
PINS={
'model.int8.onnx':'f36a0433bcf096bd6d6f11b80a3ac8bed110bdca632fe0d731df8d1a84475945',
'onnxruntime.dll':'7f66f939a881baf4f46a2216496798edf4a1429878b646d12674aa62f27d8a25',
'sherpa-onnx-c-api.dll':'7e68a48e07aec932f19193e9a6e11edf3b7de6ee80b5275c61ae2e1a59df99f6',
'speaker.onnx':'f682b514c05d947ee3fa91cd6ec6c5c7543479a128373fa29b1faedccd21fd11',
'tokens.txt':'59aba8873a2ed1e122c25fee421e25f283b63290efbde85c1f01a853d83cb6e6',
}
ENROLL=('星桥准备出发请检查飞船状态','今天由我驾驶飞船返回空间站','请帮我检查护盾和剩余燃料','正在接近停机坪准备放下起落架','星桥导航正常我们准备返航')
BUNDLE=Path(__file__).resolve().parents[1]/'speech-v1'
PINS.update({
    'sensevoice/model.int8.onnx':'c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51',
    'sensevoice/tokens.txt':'f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc'
})
ENGINES={'sensevoice':'SenseVoice Small','paraformer':'Paraformer'}
def _local_folder(p):
    return p.is_dir() and not p.is_symlink() and not p.is_junction()

def _complete(folder):
    if not _local_folder(folder) or not _local_folder(folder/'sensevoice'):
        return False
    return all((folder/name).is_file() and not (folder/name).is_symlink() for name in PINS)

def assets():
    # Prefer the portable copy if complete. Loading still verifies each model and DLL.
    return BUNDLE if _complete(BUNDLE) else ROOT

def available():
    return _complete(BUNDLE) or _complete(ROOT)

def install_voice_pack(filename):
    """Install only the seven pinned resources. Never extract archive-supplied paths."""
    import zipfile, stat
    src=Path(filename)
    if not src.is_absolute() or not src.is_file() or src.is_symlink() or src.suffix.lower()!='.zip':
        raise ValueError('请选择完整的星桥离线语音包 ZIP。')
    if src.stat().st_size>600*1024**2:
        raise ValueError('语音包大小异常，请重新选择。')
    prefix='app/speech-v1/'
    allowed={prefix+n:n for n in PINS}
    docs={'许可与来源/离线识别/'+n for n in (
        '说明.txt','FunASR-MODEL_LICENSE.txt','onnxruntime-LICENSE.txt',
        'onnxruntime-ThirdPartyNotices.txt','sherpa-onnx-LICENSE.txt')}
    if available():
        raise ValueError('已检测到语音包，无需重复安装。')
    if ROOT.is_symlink() or ROOT.is_junction() or ROOT.exists():
        raise ValueError('本机语音资源目录已有文件，已保留原目录。请检查资源是否齐全。')
    try:
        ROOT.parent.mkdir(parents=True,exist_ok=True)
        if not _local_folder(ROOT.parent):
            raise ValueError('本机语音目录不可用。')
        with zipfile.ZipFile(src,'r') as z, tempfile.TemporaryDirectory(prefix='xq-voice-',dir=ROOT.parent) as work:
            pending=Path(work)/'verified'
            (pending/'sensevoice').mkdir(parents=True)
            seen=set()
            entries=z.infolist()
            if len(entries)>len(allowed)+len(docs) or sum(i.file_size for i in entries)>570*1024**2:
                raise ValueError('语音包内容异常。')
            for info in entries:
                p=info.filename
                if (p in seen or info.orig_filename!=p or p not in allowed and p not in docs or
                    stat.S_ISLNK(info.external_attr>>16) or info.flag_bits&1 or
                    info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                    raise ValueError('此文件与星桥语音包清单不一致。')
                seen.add(p)
                if p in docs:continue
                name=allowed[p]
                if not 0<info.file_size<=256*1024**2:
                    raise ValueError('模型文件大小异常。')
                digest=hashlib.sha256()
                with z.open(info) as part,(pending/name).open('xb') as f:
                    while chunk:=part.read(1024**2):
                        digest.update(chunk)
                        f.write(chunk)
                if digest.hexdigest()!=PINS[name]:
                    raise ValueError('语音资源校验失败，请重新获取完整语音包。')
            if not set(allowed)<=seen or not _complete(pending):
                raise ValueError('语音包不完整，请重新获取。')
            # The per-user directory and temporary directory are on the same volume.
            # On Windows rename refuses an existing target, including a concurrent install.
            if ROOT.exists() or ROOT.is_symlink() or ROOT.is_junction():
                raise ValueError('已有语音资源，已保留原目录。')
            pending.rename(ROOT)
    except (EOFError,RuntimeError,zipfile.BadZipFile,zipfile.LargeZipFile) as exc:
        raise ValueError('无法读取语音包，请检查 ZIP 是否完整。') from exc
    except OSError as exc:
        raise ValueError('写入失败，请确认本机权限和剩余空间。') from exc


def validated(folder,name):
    path=folder/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size>256*1024**2:
        raise ValueError('本地语音资源缺失')
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=PINS[name]:
            raise ValueError('本地语音资源校验失败')
    return str(path).encode('utf8')

def unit(vec):
    norm=math.sqrt(sum(x*x for x in vec))
    if len(vec)!=192 or not math.isfinite(norm) or norm<1e-6:raise ValueError('声纹无效')
    return tuple(x/norm for x in vec)

def similarity(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))

def mean(samples):
    return unit([sum(part) for part in zip(*samples,strict=True)])

def save_signature(samples):
    if len(samples)!=len(ENROLL) or any(similarity(a,b)<.43 for a in samples for b in samples):
        raise ValueError('各句声纹差异过大，请重新录制')
    sealed=_protect(b'SC-CAM1'+struct.pack('<192f',*mean(samples)))
    TEMPLATE.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=TEMPLATE.parent,delete=False) as f:f.write(sealed)
    try:os.replace(f.name,TEMPLATE)
    finally:Path(f.name).unlink(missing_ok=True)

def read_signature():
    if TEMPLATE.stat().st_size>8192:raise ValueError('声纹无效')
    raw=_protect(TEMPLATE.read_bytes(),True)
    if len(raw)!=775 or raw[:7]!=b'SC-CAM1':raise ValueError('声纹无效')
    return unit(struct.unpack('<192f',raw[7:]))

def waveform(wav):
    if isinstance(wav,str):
        if len(wav)>1800000:raise ValueError('音频过长')
        wav=base64.b64decode(wav,validate=True)
    with wave.open(io.BytesIO(wav),'rb') as f:
        sr=f.getframerate()
        if f.getnchannels()!=1 or f.getsampwidth()!=2 or not 8000<=sr<=48000:raise ValueError('不支持的录音格式')
        a=array.array('h',f.readframes(9*sr))
    if not .22*sr<=len(a)<=8*sr:raise ValueError('时长不合适')
    if sr==16000:
        data=[v/32768 for v in a]
    else:
        data=[a[int(i*sr/16000)]/32768 for i in range(len(a)*16000//sr)]
    if max(map(abs,data))<.004:raise ValueError('音量过小')
    return (C.c_float*len(data))(*data)

class Models:
    def __init__(self,asr=True,verify=True,engine='sensevoice'):
        self.spk=self.asr=None
        self.engine=''
        self.fallback=False
        if engine not in ENGINES:raise ValueError('识别模型无效')
        self.folder=folder=assets()
        for name in ('onnxruntime.dll','sherpa-onnx-c-api.dll'):
            validated(folder,name)
        self.runtime=C.CDLL(str(folder/'onnxruntime.dll'))
        self.lib=C.CDLL(str(folder/'sherpa-onnx-c-api.dll'))
        p=C.c_void_p
        i=C.c_int32
        def bind(name,ret,*args):
            f=getattr(self.lib,'SherpaOnnx'+name)
            f.argtypes=args;f.restype=ret
            setattr(self,name,f)
        if verify:
            bind('CreateSpeakerEmbeddingExtractor',p,C.POINTER(SpeakerEmbeddingExtractorConfig))
            bind('DestroySpeakerEmbeddingExtractor',None,p)
            bind('SpeakerEmbeddingExtractorDim',i,p)
            bind('SpeakerEmbeddingExtractorCreateStream',p,p)
            bind('OnlineStreamAcceptWaveform',None,p,i,p,i)
            bind('OnlineStreamInputFinished',None,p)
            bind('SpeakerEmbeddingExtractorIsReady',i,p,p)
            bind('SpeakerEmbeddingExtractorComputeEmbedding',p,p,p)
            bind('SpeakerEmbeddingExtractorDestroyEmbedding',None,p)
            bind('DestroyOnlineStream',None,p)
            cfg=SpeakerEmbeddingExtractorConfig(validated(folder,'speaker.onnx'),2,0,b'cpu')
            self.spk=self.CreateSpeakerEmbeddingExtractor(C.byref(cfg))
            if not self.spk or self.SpeakerEmbeddingExtractorDim(self.spk)!=192:raise ValueError('声纹模型不可用')
        if asr:
            bind('CreateOfflineRecognizer',p,C.POINTER(OfflineRecognizerConfig))
            bind('DestroyOfflineRecognizer',None,p)
            bind('CreateOfflineStream',p,p)
            bind('AcceptWaveformOffline',None,p,i,p,i)
            bind('DecodeOfflineStream',None,p,p)
            bind('GetOfflineStreamResult',p,p)
            bind('DestroyOfflineRecognizerResult',None,p)
            bind('DestroyOfflineStream',None,p)
            try:self.load_asr(engine)
            except (ValueError,OSError):
                if engine!='sensevoice':raise
                self.use_backup()

    def load_asr(self,engine):
        cfg=OfflineRecognizerConfig()
        cfg.feat_config.sample_rate=16000
        cfg.feat_config.feature_dim=80
        model=cfg.model_config
        prefix='sensevoice/' if engine=='sensevoice' else ''
        path=validated(self.folder,prefix+'model.int8.onnx')
        model.tokens=validated(self.folder,prefix+'tokens.txt')
        if engine=='sensevoice':
            model.sense_voice.model=path
            model.sense_voice.language=b'zh'
            model.sense_voice.use_itn=0
            model.model_type=b'sense_voice'
        else:
            model.paraformer.model=path
            model.model_type=b'paraformer'
        model.num_threads=3
        model.provider=b'cpu'
        cfg.decoding_method=b'greedy_search'
        self.asr=self.CreateOfflineRecognizer(C.byref(cfg))
        if not self.asr:raise ValueError('中文模型不可用')
        self.engine=engine

    def use_backup(self):
        if self.asr:
            self.DestroyOfflineRecognizer(self.asr)
            self.asr=None
        self.load_asr('paraformer')
        self.fallback=True

    def embed(self,data):
        if not self.spk:raise ValueError('声纹引擎未启动')
        stream=self.SpeakerEmbeddingExtractorCreateStream(self.spk)
        if not stream:raise ValueError()
        try:
            self.OnlineStreamAcceptWaveform(stream,16000,data,len(data))
            self.OnlineStreamInputFinished(stream)
            if not self.SpeakerEmbeddingExtractorIsReady(self.spk,stream):raise ValueError('请说完整口令')
            out=self.SpeakerEmbeddingExtractorComputeEmbedding(self.spk,stream)
            if not out:raise ValueError()
            try:return unit(struct.unpack('<192f',C.string_at(out,192*4)))
            finally:self.SpeakerEmbeddingExtractorDestroyEmbedding(out)
        finally:self.DestroyOnlineStream(stream)
    def transcribe(self,data):
        if not self.asr:raise ValueError('中文识别未启动')
        stream=self.CreateOfflineStream(self.asr)
        if not stream:raise ValueError()
        try:
            self.AcceptWaveformOffline(stream,16000,data,len(data))
            self.DecodeOfflineStream(self.asr,stream)
            out=self.GetOfflineStreamResult(stream)
            if not out:raise ValueError()
            try:return (C.cast(out,C.POINTER(C.c_char_p))[0] or b'').decode('utf8').strip()
            finally:self.DestroyOfflineRecognizerResult(out)
        finally:self.DestroyOfflineStream(stream)
    def close(self):
        if self.spk:self.DestroySpeakerEmbeddingExtractor(self.spk);self.spk=None
        if self.asr:self.DestroyOfflineRecognizer(self.asr);self.asr=None
    def __del__(self):self.close()
