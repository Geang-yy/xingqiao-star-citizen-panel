"""Bounded local equipment names and last observed player ports. Never read character files."""
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parent
INDEX=ROOT/'mfd-web'/'gear'
CODE=re.compile(r'^[A-Za-z0-9_]{1,134}$')
PORTS={'armor_helmet':'helmet','armor_torso':'core','armor_arms':'arms','armor_legs':'legs',
       'armor_undersuit':'suit','backpack':'pack','wep_sidearm':'side','wep_stocked_1':'w1',
       'wep_stocked_2':'w2','wep_stocked_3':'w3','utility_attach_1':'tool','utility_attach_2':'tool2'}
def table(path):
    try:
        return {a:b for line in path.read_text('utf8').splitlines()
          for a,_,b in [line.partition('\t')] if CODE.fullmatch(a) and CODE.fullmatch(b)}
    except (ValueError,OSError):return {}

LINKS=table(INDEX/'labels.tsv')
MODELS=table(INDEX/'gear.tsv')
FALLBACK={
 'mxox_neutronrepeater_s1':('NDB-26 中子速射炮','NDB-26 Repeater'),
 'mxox_neutronrepeater_s2':('NDB-28 中子速射炮','NDB-28 Repeater'),
 'mxox_neutronrepeater_s3':('NDB-30 中子速射炮','NDB-30 Repeater'),
 'crlf_medgun_01':('医护宝医疗设备','ParaMed'),
 'crlf_medgun_01_msn_rwd02':('医护宝「AA 支援」','ParaMed AA Support'),
 'crlf_medgun_vial_01':('医护宝药瓶','ParaMed Refill'),
 'behr_rifle_ballistic_02_civilian':('P8-AR 步枪','P8-AR Rifle'),
 'behr_rifle_ballistic_02':('P8-ARM 步枪','P8-ARM Rifle'),
 'behr_rifle_ballistic_02_mag_civilian':('P8-AR 弹匣','P8-AR Magazine'),
 'behr_gren_frag_01':('MK-4 手雷','MK-4 Frag Grenade'),
 'volt_rifle_energy_01_tint02':('视差「血红」能量突击步枪','Parallax Sanguine'),
 'volt_rifle_energy_01':('视差能量突击步枪','Parallax Rifle'),
 'volt_rifle_energy_01_mag':('视差电池','Parallax Battery'),
 'crlf_consumable_healing_01':('医疗针','Healing Pen'),
 'grin_multitool_01_white_blue01':('焦焰 RYT「微科」多功能工具','Pyro RYT microTech'),
 'grin_multitool_01_tractorbeam':('实握牵引光束附件','TruHold Tractor Beam'),
 'clda_utility_heavy_backpack_02_01_12':('彭布罗克背包 RSI 石墨黑','Pembroke RSI Graphite'),
 'cds_undersuit_01_03_01':('TCS-4 基底服 生命力','TCS-4 Lifeforce')}
for _part,_label in [('helmet','头盔'),('arms','臂甲'),('legs','腿甲'),('core','胸甲')]:
    FALLBACK['qrt_specialist_heavy_'+_part+'_01_01_10']=('安腾 '+_label+' 风暴','Antium '+_part+' Storm')
_names={}
_loaded=None
def load_names(log):
    global _names,_loaded
    if log==_loaded:return
    new={}
    try:
        root=log.parent
        for folder in ('chinese_(simplified)','english'):
            path=root/'Data'/'Localization'/folder/'global.ini'
            if not path.is_file() or path.resolve()!=path or path.stat().st_size>32*1024**2:continue
            with path.open('r',encoding='utf-8-sig',errors='replace') as fp:
                for line in fp:
                    if len(line)>10000 or not line[:9].lower() in ('item_name','item_desc'):continue
                    key,sep,value=line.partition('=')
                    if not sep or not CODE.fullmatch(key):continue
                    key=key.lower()
                    val=re.sub(r'<[^>]{0,90}>','',value[:640])
                    bits=[' '.join(s.split())[:130] for s in val.split('\\n') if s.strip()]
                    if not bits:continue
                    if key.startswith('item_desc'):
                        new.setdefault(key,' · '.join(bits[:5])[:210])
                    else:
                        zh,en=new.get(key,('',''))
                        if re.search('[一-龥]',bits[0]):zh=bits[0]
                        en=en or next((s for s in bits[:2] if re.search('[a-zA-Z]',s) and not re.search('[一-龥]',s)),'')
                        new[key]=(zh,en)
    except (OSError,ValueError,RuntimeError):pass
    _names=new
    _loaded=log

def describe(code,detail=False):
    if not isinstance(code,str) or not CODE.fullmatch(code):return {}
    c=code.lower()
    key=LINKS.get(c,'item_name'+c)
    if key not in _names:key=next((s for s in ('item_name'+c,'item_name_'+c) if s in _names),key)
    zh,en=_names.get(key,('',''))
    a,b=FALLBACK.get(c,('',''))
    zh=zh or a
    en=en or b
    if not (zh or en):
        for token,label in [('neutronrepeater','中子速射炮'),('lasercannon','激光炮'),('laserrepeater','激光速射炮'),('ballisticgatling','实弹加特林'),('ballisticcannon','实弹炮')]:
            if token in c:
                zh=code.split('_')[0]+' '+label
                break
    if not (zh or en or detail):return {}
    obj={'zh':zh or en or code.replace('_',' '),'en':en or zh or code.replace('_',' ')}
    if detail:
        obj.update(code=code,desc=_names.get('item_desc'+key[9:],''))
        if c in MODELS:obj['art']=MODELS[c]
    return obj

def book_labels(result):
    keys=set()
    for field in ('actual','expected','observed','target'):keys.update(result.get(field,[]))
    for e in result.get('history',[]):
        for row in e['parts']:keys.update(row[1:3])
    result['labels']={k:d for k in sorted(keys)[:640] if (d:=describe(k))}

class Outfit:
    def __init__(self):
        self.slots={}
        self.changed=0
    def observe(self,port,obj,code,ts):
        port=port.lower()
        if port=='body_itemport':
            self.slots.clear()
            self.changed=ts
        for k in list(self.slots):
            if self.slots[k][0]==obj:
                del self.slots[k]
                self.changed=ts
        slot=PORTS.get(port)
        if slot and CODE.fullmatch(code) and code.lower() not in ('none','null'):
            self.slots[slot]=(obj,code,int(ts))
            self.changed=ts
    def public(self):
        return {k:dict(describe(code,True),time=ts) for k,(_,code,ts) in self.slots.items()}
