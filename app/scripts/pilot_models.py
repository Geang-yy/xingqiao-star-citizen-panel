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

# Only the released navigation clips are importable. Keep them separate from
# personal speech-v1 banks, live recognition DLLs and custom WAV overrides.
NAV_ROOT=Path(USER_DIR)/'navigation-voice-v1'
NAV_PINS={
    'daisy.xqv':'42f9c70826fd0c7c89c784fecaeb77addfe0528d9acd00c06936791437a28ac4',
    'blue.xqv':'1fa63dec558d1b1bdfe6d782e872ae04c76e83016303bab4d089040613cded38',
    'ground_prompts.xqv':'f473d4d19af3d00b82eed6e65e0c28e5858e07d27e3b39fe7e50a92349df24a6',
}
_PACK_DOCS={'许可与来源/离线识别/'+name for name in (
    '说明.txt','FunASR-MODEL_LICENSE.txt','onnxruntime-LICENSE.txt',
    'onnxruntime-ThirdPartyNotices.txt','sherpa-onnx-LICENSE.txt')}
_COMBINED_NOTE='安装说明-双人导航与离线识别.txt'


def navigation_file(name):
    """Resolve only fixed names. Old manual installs keep working."""
    if name not in NAV_PINS:
        raise ValueError('未知导航录音。')
    if _local_folder(NAV_ROOT):
        path=NAV_ROOT/name
        if path.is_file() and not path.is_symlink():
            return path
    folder=Path(__file__).parent if name=='ground_prompts.xqv' else BUNDLE
    return folder/name


def navigation_available():
    for name in NAV_PINS:
        path=navigation_file(name)
        if not _local_folder(path.parent) or path.is_symlink() or not path.is_file():
            return False
    return True


def _needs_navigation():
    if NAV_ROOT.is_symlink() or NAV_ROOT.is_junction() or NAV_ROOT.exists():
        if not _local_folder(NAV_ROOT):
            raise ValueError('本机导航录音目录不可用。')
        for name in NAV_PINS:
            validated(NAV_ROOT,name,NAV_PINS)
        return False
    # Users who merged the combined ZIP with the app already own these clips.
    if navigation_available():
        try:
            for name in NAV_PINS:
                validated(navigation_file(name).parent,name,NAV_PINS)
        except (ValueError,OSError):
            return True  # Keep nonstandard portable files, install a verified copy.
        return False
    return True


def _pack_entries(z):
    """Validate both layouts before writing. No member name becomes a destination."""
    import stat,zipfile
    models={'app/speech-v1/'+n:n for n in PINS}
    prompts={('app/scripts/' if n=='ground_prompts.xqv' else 'app/speech-v1/')+n:n
             for n in NAV_PINS}
    allowed=models|prompts
    seen=set()
    entries=z.infolist()
    if len(entries)>len(allowed)+len(_PACK_DOCS)+1 or sum(i.file_size for i in entries)>570*1024**2:
        raise ValueError('语音包内容异常。')
    for item in entries:
        key=item.filename
        if (key in seen or item.orig_filename!=key or
                (key not in allowed and key not in _PACK_DOCS and key!=_COMBINED_NOTE) or
                stat.S_IFMT(item.external_attr>>16) not in (0,stat.S_IFREG) or
                item.flag_bits&1 or item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
            raise ValueError('此文件与星桥语音包清单不一致。')
        seen.add(key)
        limit=256 if key in models else 26 if key in prompts else 1
        if not 0<item.file_size<=limit*1024**2:
            raise ValueError('语音包内的文件大小异常。')
    if not models.keys()<=seen:
        raise ValueError('语音包缺少识别文件，请选择完整的星桥语音包 ZIP。')
    combined=bool(prompts.keys() & seen or _COMBINED_NOTE in seen)
    if combined and not prompts.keys()<=seen:
        raise ValueError('双人导航录音不完整，请重新下载语音包。')
    return models,(prompts if combined else {})


def _stage_pack(z,entries,pins,folder):
    # Check the incoming bytes even when reusing an installed model.
    if folder is not None:
        folder.mkdir()
    for key,name in entries.items():
        with z.open(key) as part:
            if folder is None:
                digest=hashlib.file_digest(part,'sha256').hexdigest()
            else:
                path=folder/name
                path.parent.mkdir(exist_ok=True)
                h=hashlib.sha256()
                with path.open('xb') as f:
                    while chunk:=part.read(1024**2):
                        h.update(chunk)
                        f.write(chunk)
                digest=h.hexdigest()
            if digest!=pins[name]:
                raise ValueError('语音资源校验失败，请重新获取完整语音包。')


def _publish_pack(pending):
    # Same volume: an upgrade publishes all three clips with one directory rename.
    # A clean install additionally publishes the models. Undo only our new directory
    # if the second rename fails. Never rename an existing user directory.
    moved=[]
    try:
        for source,target in pending:
            if target.is_symlink() or target.is_junction() or target.exists():
                raise ValueError('语音目录已变化，已保留原文件。请重新导入。')
            source.rename(target)
            moved.append((source,target))
    except (OSError,ValueError):
        for source,target in reversed(moved):
            target.rename(source)
        raise


def install_voice_pack(filename):
    """Return (added models, added navigation). An older ZIP never removes clips."""
    import zipfile
    src=Path(filename)
    if not src.is_absolute() or not src.is_file() or src.is_symlink() or src.suffix.lower()!='.zip':
        raise ValueError('请选择完整的星桥离线语音包 ZIP。')
    if src.stat().st_size>600*1024**2:
        raise ValueError('语音包大小异常，请重新选择。')
    try:
        ROOT.parent.mkdir(parents=True,exist_ok=True)
        if not _local_folder(ROOT.parent):
            raise ValueError('本机语音目录不可用。')
        with zipfile.ZipFile(src) as z, tempfile.TemporaryDirectory(prefix='xq-voice-',dir=ROOT.parent) as work:
            models,prompts=_pack_entries(z)
            add_models=not available()
            if add_models and (ROOT.exists() or ROOT.is_symlink() or ROOT.is_junction()):
                raise ValueError('已有识别目录不完整，已保留原文件。请检查本机语音资源。')
            if not add_models:
                current=assets()
                for name in PINS:
                    validated(current,name)
            add_nav=bool(prompts) and _needs_navigation()
            pending=[]
            for entries,pins,target,needed in ((models,PINS,ROOT,add_models),
                                                (prompts,NAV_PINS,NAV_ROOT,add_nav)):
                folder=Path(work)/target.name if needed else None
                _stage_pack(z,entries,pins,folder)
                if needed:
                    pending.append((folder,target))
            _publish_pack(pending)
            return add_models,add_nav
    except (EOFError,RuntimeError,zipfile.BadZipFile,zipfile.LargeZipFile) as exc:
        raise ValueError('无法读取语音包，请检查 ZIP 是否完整。') from exc
    except OSError as exc:
        raise ValueError('导入失败，请检查语音包、剩余空间和当前用户目录的写入权限。') from exc


def validated(folder,name,pins=None):
    if pins is None:pins=PINS
    path=folder/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size>256*1024**2:
        raise ValueError('本地语音资源缺失')
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=pins[name]:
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
