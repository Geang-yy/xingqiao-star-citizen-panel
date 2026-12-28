"""Portable navigation archive. The offline reader necessarily carries its own key."""
import ctypes as C
import hashlib
from pathlib import Path
import sys
import zipfile

PACK = 'navigation.xq'
BUILD_KEY = None
MAX_ASSET = 8 * 1024 * 1024
SCRIPTS = frozenset((
    'nav_plans stations station_core planets relief planet_ui nav_hud space_data space_core nav_voice course '
    'nyx_catalog nyx_geo nyx_terrain nyx_models nyx_flight '
    'space_ui metro chart_lines walk station3d navigator'
).split())

def protected(name):
    return name in ('squad_index.json','squad.js','squad.css') or name.startswith(('stations/','nyx/')) or name.endswith('.js') and name[:-3] in SCRIPTS

def _api():
    # Use exactly the OpenSSL 3 DLL from the packaged Python runtime.
    lib=C.CDLL(str(Path(sys.base_prefix)/'DLLs'/'libcrypto-3-x64.dll'))
    p,i=C.c_void_p,C.c_int
    def bind(name,ret,*args):
        func=getattr(lib,'EVP_'+name)
        func.argtypes=args
        func.restype=ret
    bind('CIPHER_CTX_new',p)
    bind('CIPHER_CTX_free',None,p)
    bind('aes_256_gcm',p)
    bind('CipherInit_ex',i,p,p,p,p,p,i)
    bind('CipherUpdate',i,p,p,C.POINTER(i),p,i)
    bind('CipherFinal_ex',i,p,p,C.POINTER(i))
    bind('CIPHER_CTX_ctrl',i,p,i,i,p)
    return lib

def transform(lib,key,name,payload,nonce=None):
    encrypt=nonce is not None
    if not encrypt:
        nonce,tag,payload=payload[:12],payload[12:28],payload[28:]
        if len(tag)!=16:raise ValueError('truncated navigation asset')
    if len(key)!=32 or len(nonce)!=12 or len(payload)>MAX_ASSET:raise ValueError('navigation size')
    aad=b'XQ-NAV-1/'+name.encode('utf8')
    out=C.create_string_buffer(len(payload)+32)
    size=C.c_int()
    def check(ok):
        if ok!=1:raise ValueError('navigation authentication failed')
    ctx=lib.EVP_CIPHER_CTX_new()
    if not ctx:raise MemoryError()
    try:
        check(lib.EVP_CipherInit_ex(ctx,lib.EVP_aes_256_gcm(),None,key,nonce,int(encrypt)))
        check(lib.EVP_CipherUpdate(ctx,None,C.byref(size),aad,len(aad)))
        check(lib.EVP_CipherUpdate(ctx,out,C.byref(size),payload,len(payload)))
        used=size.value
        if not encrypt:check(lib.EVP_CIPHER_CTX_ctrl(ctx,0x11,16,tag)) # EVP_CTRL_AEAD_SET_TAG
        check(lib.EVP_CipherFinal_ex(ctx,C.byref(out,used),C.byref(size)))
        data=out.raw[:used+size.value]
        if not encrypt:return data
        tag=C.create_string_buffer(16)
        check(lib.EVP_CIPHER_CTX_ctrl(ctx,0x10,16,tag)) # EVP_CTRL_AEAD_GET_TAG
        return nonce+tag.raw+data
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)

def entry(name):
    return hashlib.sha256(name.encode('utf8')).hexdigest()

class Assets:
    def __init__(self,web):
        self.web=web
        if BUILD_KEY is not None:
            self.lib=_api()
            archive=web.parent.parent/PACK
            if archive.is_symlink():raise ValueError('navigation archive')
            self.archive=zipfile.ZipFile(archive)
    def read(self,name):
        if BUILD_KEY is not None and protected(name):
            try:
                info=self.archive.getinfo(entry(name))
                if info.compress_type!=zipfile.ZIP_STORED or info.file_size>MAX_ASSET+28:raise ValueError('asset size')
                data=self.archive.read(info)
            except (KeyError,zipfile.BadZipFile) as exc:
                raise ValueError('navigation archive') from exc
            return transform(self.lib,BUILD_KEY,name,data)
        file=self.web/name
        if file.is_symlink() or file.parent.is_symlink() or file.parent.is_junction():raise ValueError('asset')
        size=file.stat().st_size
        if size>MAX_ASSET:raise ValueError('asset size')
        with file.open('rb') as stream:data=stream.read(size+1)
        if len(data)!=size:raise ValueError('asset changed')
        return data
    def close(self):
        if BUILD_KEY is not None:self.archive.close()
