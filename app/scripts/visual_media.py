"""Read MFD artwork after the HTTP handler checks its session.

The ordinary working tree contains PNG and BIN files. A compact build uses the
same URL keys but stores WebP and BIN payloads by their exact byte digest.
The optional table contains no paths used directly on the filesystem.
"""
from __future__ import annotations
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import re
import stat

MEDIA_SHA256 = None
INDEX='visual_media.tsv'
INDEX_LIMIT=524288
DIGEST=re.compile(r'[0-9a-f]{64}')
ORDNANCE=re.compile(r'/ordnance/([a-z0-9_]{3,96}\.bin)')
GEAR=re.compile(r'/gear/([a-z0-9]{2,16}-[fb]\.png)')
DEVICE=re.compile(r'(?:con|prn|aux|nul|com[0-9]|lpt[0-9])\.bin')


def logical(url):
    """Return a fixed resource class and a single safe path component."""
    match=GEAR.fullmatch(url)
    if match:return 'gear',match[1],1_000_000
    match=ORDNANCE.fullmatch(url)
    if match and not DEVICE.fullmatch(match[1]):return 'ordnance',match[1],65536
    raise ValueError('invalid visual resource name')


def _inspect(path,folder=False):
    info=path.lstat()
    reparse=getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
    accepted=stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode)
    if not accepted or reparse:raise ValueError('invalid resource type')
    return info


def _load(folder,name,limit):
    # Only internal constants, the checked single basename, or a validated
    # digest with a fixed extension reach here. Reject links and replacements.
    _inspect(folder,True)
    path=folder/name
    info=_inspect(path)
    if not 0<info.st_size<=limit or path.resolve(strict=True)!=path:
        raise ValueError('invalid resource path or size')
    with path.open('rb') as src:
        if not os.path.samestat(info,os.fstat(src.fileno())):raise ValueError('resource changed')
        data=src.read(limit+1)
    if len(data)!=info.st_size:raise ValueError('resource changed')
    return data


@lru_cache(maxsize=2)
def _index(root,expected):
    raw=_load(root,INDEX,INDEX_LIMIT)
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('visual index digest mismatch')
    result={}
    for line in raw.decode('ascii').splitlines():
        url,_,digest=line.partition('\t')
        logical(url)
        if url in result or not DIGEST.fullmatch(digest):raise ValueError('invalid visual index')
        result[url]=digest
    if not result:raise ValueError('empty visual index')
    return result


@lru_cache(maxsize=12)
def _png(webp):
    # Edge rounds translucent WebP and PNG edges differently. Recreate the
    # original PNG representation, including transparent RGB, prior to display.
    from io import BytesIO
    from PIL import Image
    if webp[:4]!=b'RIFF' or webp[8:12]!=b'WEBP':raise ValueError('invalid WebP')
    with Image.open(BytesIO(webp),formats=('WEBP',)) as img:
        if img.size!=(480,600) or img.n_frames!=1:raise ValueError('invalid equipment image')
        buf=BytesIO()
        img.convert('RGBA').save(buf,format='PNG',compress_level=6)
        data=buf.getvalue()
    if len(data)>1_000_000:raise ValueError('oversized equipment image')
    return data


def read(web,url):
    """Return (HTTP content type, bytes). Raise OSError or ValueError on failure."""
    group,filename,limit=logical(url)
    root=Path(web)
    _inspect(root,True)
    root=root.resolve(strict=True)
    packed=MEDIA_SHA256 is not None
    if packed:
        digest=_index(root,MEDIA_SHA256).get(url)
        if digest is None:raise ValueError('unknown visual resource')
        filename=digest+('.webp' if group=='gear' else '.bin')
    data=_load(root/group,filename,limit)
    if packed and hashlib.sha256(data).hexdigest()!=digest:raise ValueError('visual asset digest mismatch')
    if group=='ordnance':return 'application/octet-stream',data
    if packed:return 'image/png',_png(data)
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('invalid PNG')
    return 'image/png',data

# Optional indexed fleet artwork. Keep original PNG digests as logical IDs.
ATLAS_SHA256 = None
ATLAS_SUFFIX='.xqa' if ATLAS_SHA256 is not None else '.png'


@lru_cache(maxsize=2)
def _atlas_table(folder,expected):
    raw=_load(folder,'compact.tsv',INDEX_LIMIT)
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('atlas table digest mismatch')
    result={}
    for row in raw.decode('ascii').splitlines():
        name,_,pin=row.partition('\t')
        if ((name!='index.tsv' and not DIGEST.fullmatch(name)) or name in result or
                not DIGEST.fullmatch(pin)):
            raise ValueError('invalid atlas map')
        result[name]=pin
    if 'index.tsv' not in result or len(result)<2:raise ValueError('incomplete atlas map')
    return result


def atlas_index(folder):
    raw=_load(folder,'index.tsv',INDEX_LIMIT)
    if ATLAS_SHA256 is not None:
        pins=_atlas_table(folder,ATLAS_SHA256)
        if pins['index.tsv']!=hashlib.sha256(raw).hexdigest():raise ValueError('atlas index digest mismatch')
    return raw.decode('ascii')


@lru_cache(maxsize=8)
def _atlas_png(data):
    # A transparent palette slot plus all 256 RGB entries, then exact indices.
    from io import BytesIO
    from PIL import Image
    if (data[:4]!=b'XQA1' or data[773:777]!=b'RIFF' or data[781:789]!=b'WEBPVP8L'):
        raise ValueError('invalid packed atlas image')
    with Image.open(BytesIO(data[773:]),formats=('WEBP',)) as im:
        if im.size!=(704,704) or im.mode!='RGB' or im.n_frames!=1:raise ValueError('atlas shape')
        ids=im.getchannel('R').tobytes()
    out=BytesIO()
    with Image.frombytes('P',(704,704),ids) as img:
        img.putpalette(data[5:773],rawmode='RGB')
        img.info['transparency']=data[4]
        img.save(out,format='PNG',compress_level=9)
    return out.getvalue()


def read_atlas(folder,digest):
    if ATLAS_SHA256 is None or not DIGEST.fullmatch(digest):raise ValueError('invalid atlas request')
    pin=_atlas_table(folder,ATLAS_SHA256).get(digest)
    if pin is None:raise ValueError('unindexed atlas image')
    data=_load(folder,digest+'.xqa',1_000_000)
    if hashlib.sha256(data).hexdigest()!=pin:raise ValueError('atlas payload digest mismatch')
    raw=_atlas_png(data)
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('atlas PNG reconstruction mismatch')
    return raw
