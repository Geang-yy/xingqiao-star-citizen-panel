"""Read-only multi-function display, hosted by the existing StarBridge process."""
import hashlib, json, math, time, os, threading, secrets, subprocess, http.server, ctypes, re
from pathlib import Path
from ctypes import wintypes as W
from mfd_lan import Share
import nav_store
import visual_media
from ship_book import weapon_name
import outfit
ROOT=Path(__file__).resolve().parent
ASSETS=ROOT/'mfd-web' if (ROOT/'mfd-web').is_dir() else ROOT/'web'

def field(obj,name):
    if obj is None:return None
    try:
        if not obj.HasField(name):return None
    except ValueError:pass
    return getattr(obj,name,None)
def f(x,name):
    v=field(x,name)
    if isinstance(v,float):return round(v,3) if math.isfinite(v) else None
    return v
def av(s,name):return f(field(s,name),'active')
def fraction(vitals,name):
    gauge=field(vitals,name)
    a,b=f(gauge,'current'),f(gauge,'max')
    if a is None or not b or b<=0:return None
    return round(max(0,min(1,a/b)),4)
def crew(r):
    actor=field(r,'actor')
    if actor is None:return None
    state=field(actor,'state');v=field(actor,'vitals');env=field(actor,'environment')
    tracked=field(state,'tracked_contract')
    contract=field(tracked,'details')
    task={'pending':True} if tracked is not None else None
    if contract is not None:
        objective=f(field(contract,'current_objective'),'text') or ''
        task=dict(title=contract.title[:140],description=objective[:520],
                  done=contract.objectives_completed,total=contract.objectives_total)
    return dict(movement=f(state,'locomotion'),role=f(state,'crew_role'),
                vitals=[fraction(v,k) for k in ('health','oxygen','hunger','thirst')],
                temp=f(field(v,'body_temperature'),'current'),heart=f(v,'heart_rate'),
                pressure=f(v,'pressure'),gravity=f(v,'gravity'),
                outside=f(env,'external_temperature'),air=f(env,'breathable_atmosphere'),
                radiation=f(env,'ambient_radiation_rate'),crime=f(state,'crime_stat'),task=task)

def model_key(s):
    s=s.strip().lower().removeprefix('entityclassdefinition.')
    return s if re.fullmatch('[a-z0-9][a-z0-9_]{1,95}',s) else ''

def is_f8c(key,name):
    # Class names are stable across localizations. Do not map F8A or other F8 variants.
    if re.fullmatch(r'anvl_(?:lightning_)?f8c(?:_[a-z0-9_]+)?',key):
        return True
    if re.match(r'anvl_(?:lightning_)?f8a(?:_|$)',key):
        return False
    return key in ('f8c','f8c_lightning') or any(
        re.fullmatch(r'(?:anvil(?: aerospace)? |铁砧(?:航天)? )?f8c\s*(?:lightning|闪电)(?:\s*(?:executive(?: edition)?|行政版))?',
                     re.sub(r'^\d+\s*[-–—]\s*','',line.strip().casefold()))
        for line in name.splitlines())

def load_atlas():
    """Index only approved drawings. Unmapped models stay blank."""
    root=ASSETS/'atlas'
    index=root/'index.tsv'
    model_map={}
    files={}
    if not index.is_file() or root.is_symlink() or index.is_symlink() or index.stat().st_size>524288:
        return {},{}
    for row in visual_media.atlas_index(root).splitlines():
        name,_,digest=row.partition('\t')
        if not model_key(name) or not re.fullmatch('[a-f0-9]{64}',digest):continue
        if digest not in files:
            path=root/(digest+visual_media.ATLAS_SUFFIX)
            if path.is_symlink() or not path.is_file():continue
            files[digest]=path
        model_map[model_key(name)]=digest
    return model_map,files

def simple_name(text):
    return re.sub(r'[ _.-]+','',text.casefold())

def name_map(atlas):
    # A short name is usable only if every matching class shares a hull.
    names={}
    for key,digest in atlas.items():
        for label in (key,key.partition('_')[2]):
            norm=simple_name(label)
            if len(norm)<3:continue
            if names.setdefault(norm,digest)!=digest:names[norm]=None
    return names

def hull_digest(atlas,names,key,label):
    if key in atlas:return atlas[key]
    # Entity instances may append a numerical identifier to their class.
    base=re.sub(r'_\d{8,}$','',key)
    if base in atlas:return atlas[base]
    if key and simple_name(base) in names:return names[simple_name(base)]
    # Display-name fallback is deliberately strict and never a substring match.
    if is_f8c(key,label):return atlas.get('anvl_lightning_f8c')
    if key and key not in ('unknown','vehicle','spaceship'):return None
    for line in label.splitlines():
        text=re.sub(r'^\d+\s*[-–—]\s*','',line.strip()).casefold()
        text=re.sub(r'^(?:origin(?: jumpworks)?|起源(?:跃动)?|anvil(?: aerospace)?|铁砧(?:航天)?|aegis(?: dynamics)?|圣盾(?:动力)?)\s*','',text)
        value=names.get(simple_name(text))
        if value:return value
    return None

def fleet():
    index=ASSETS/'ships.json'
    if not index.exists():return {}
    if index.stat().st_size>262144:raise ValueError('fleet index too large')
    records=json.loads(index.read_bytes())
    if not isinstance(records,dict):return {}
    folder=ASSETS/'ships'
    if folder.is_symlink() or not folder.is_dir():return {}
    available={p.stem for p in folder.glob('*.png') if not p.is_symlink() and p.is_file()}
    return {model_key(k):v for k,v in records.items() if model_key(k) and isinstance(v,str)
            and re.fullmatch('[a-f0-9]{64}',v) and v in available}
def fuel_ready(d):
    # Engine power is independent of the quantum drive and of throttle position.
    switches=d.get('power') or []
    lamps=d.get('systems') or []
    engine=switches[1] if len(switches)>1 else None
    thr=lamps[2] if len(lamps)>2 else None
    return bool(d.get('ship')) and thr!=2 and (engine is True or (engine is None and thr==1))

def terrain_clearance(inst, qt):
    # The SDK only supplies altitude near a celestial body. Radar altitude is
    # a proto3 scalar: an absent reading decodes to zero even in open space.
    if f(inst,'altitude') is None or f(qt,'state') == 4:  # quantum travel
        return None
    radar=f(inst,'radar_altitude')
    return radar if radar is not None and radar > 0 else None

def encode(s,hz):
    ready=s['fresh'] and s['status']=='CONNECTED'
    result=dict(status='STALE' if s['status']=='CONNECTED' and not ready else s['status'],hz=hz if ready else None)
    if not ready:return result
    r=s['latest']
    game=field(r,'game');debug=field(game,'debug')
    location=field(field(field(r,'actor'),'state'),'location')
    # Forward a system enum, never the player's full hierarchy.
    systems=set()
    for n in (location.hierarchy if location else []):
        for name,zh in [('stanton','斯坦顿'),('pyro','派罗'),('nyx','尼克斯')]:
            if any(re.search(r'(?<![a-z])'+name+r'(?![a-z])',v.lower()) or zh in v for v in (str(n.id or ''),n.display_name or '')):
                systems.add(name)
    result['solar']=next(iter(systems)) if len(systems)==1 else ''
    result.update(game=f(game,'state'),fps=f(debug,'fps'),server=f(field(debug,'server'),'fps'),ping=f(field(debug,'network'),'ping_ms'),
                  place=' · '.join((n.display_name or n.id) for n in location.hierarchy[-2:]) if location else '',
                  law=f(field(location,'jurisdiction'),'display_name'),safe=f(location,'armistice_zone'))
    result.update(crew=crew(r),loss=f(field(debug,'network'),'packet_loss_percent'),
                  gpu=f(debug,'gpu_ms'),frameMs=f(debug,'frame_time_ms'))
    v=field(field(r,'vehicle'),'state')
    if v is None:return result
    flight=field(v,'flight');settings=field(flight,'settings');state=field(flight,'state')
    inst=field(flight,'instruments');shield=field(v,'shields');ann=field(v,'annunciators');mode=field(v,'master_mode')
    qt=field(v,'quantum_travel');arms=field(r,'weapons');power=field(v,'power')
    cm={a.type:a.amount for a in arms.countermeasures} if arms else {}
    boost=field(inst,'boost')
    result.update(spooled=f(mode,'spooled'),lights=f(v,'lights_enabled'),landed=f(state,'is_landed'),
        door=f(field(v,'doors'),'open_state'),lock=f(field(v,'doors'),'lock_state'),
        assists=[av(settings,k) for k in ('ifcs_g_safe','ifcs_esp','ifcs_speed_limiter','ifcs_gravity_compensation','ifcs_proximity_assist','ifcs_stability')],
        peak=f(field(inst,'g_meter'),'max'),density=f(inst,'atmospheric_density'),
        engaged=f(boost,'engaged'),critical=f(boost,'critical'),thrust=f(boost,'output'))
    result.update(vehicleType=f(v,'type'),ship=v.name or v.class_name or '未识别载具',maker=v.manufacturer,model=v.class_name,mode=f(mode,'mode'),
        gear=f(state,'gear'),vtol=f(state,'vtol'),coupled=av(settings,'ifcs_coupled'),cruise=av(settings,'ifcs_cruise_mode'),
        hp=f(v,'health'),shield=f(shield,'level'),faces=[round(t,3) if math.isfinite(t) else None for t in shield.faces[:4]] if shield else [],
        speed=f(inst,'speed'),alt=f(inst,'altitude'),radar=terrain_clearance(inst,qt),vs=f(inst,'vertical_speed_indicator'),
        head=f(inst,'heading'),g=f(field(inst,'g_meter'),'current'),boost=f(field(inst,'boost'),'reserves'),
        h2=f(inst,'hydrogen_fuel'),qf=f(inst,'quantum_fuel'),decoy=cm.get(1),noise=cm.get(2),
        systems=[f(ann,k) for k in ('pwr','wpn','thr','shld','cool','qdrv','radr','hit','misl','prox')],
        power=[f(power,k) for k in ('powerplants','engines','weapons','coolers','life_support','gravity_generators','sensors','shield_generators','shield_emitters')],
        weapons=[dict(name=weapon_name(w.name),on=w.is_powered,ready=w.ready_to_fire) for w in arms.weapons] if arms else None,
        quantum=f(qt,'state'),target=f(field(qt,'destination'),'display_name'),spool=f(qt,'spool_ratio'),cal=f(qt,'calibration_ratio'),
        dist=f(qt,'remaining_distance_m'),eta=f(qt,'eta_seconds'))
    result['fuelReady']=fuel_ready(result)
    # A missing non-optional instrument decodes as zero with engines off.
    if not result['fuelReady']:
        for key in ('h2','qf'):
            if result[key]==0:result[key]=None
    return result

class OrbitSurvey:
    # Keep only the fitted radii, never a pilot position or the original observations.
    def __init__(self):
        self.path=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'XingQiaoPanel'/'om-v1.json'
        self.lock=threading.Lock()
        self.snapshot=[0,{}]
        try:
            if self.path.stat().st_size>4096:return
            data=json.loads(self.path.read_text('utf8'))
            if isinstance(data,dict):
                self.snapshot=[0,{k:v for k,v in data.items() if self.valid(k,v)}]
        except (OSError,ValueError,RecursionError):pass
    @staticmethod
    def valid(k,v):
        return bool(re.fullmatch(r'nyx1|pyro(?:[1-6]|5[a-f])',k) and isinstance(v,list) and len(v)==2
                    and all(type(t) is int for t in v) and 0<v[0]<v[1]<=v[0]*2.5<=25000000)
    def save(self,k,v):
        if not self.valid(k,v) and not (v==[0,0] and self.valid(k,[1,2])):return 400
        with self.lock:
            version,old=self.snapshot
            data=old.copy()
            if v[0]:data[k]=v
            else:data.pop(k,None)
            tmp=self.path.with_suffix('.'+secrets.token_hex(8)+'.tmp')
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                tmp.write_text(json.dumps(data),'utf8')
                tmp.replace(self.path)
            except OSError:
                try:tmp.unlink(missing_ok=True)
                except OSError:pass
                return 500
            self.snapshot=[version+1,data]
            return 200

class Host(http.server.ThreadingHTTPServer):
    daemon_threads=True
    def handle_error(self,*a):pass
class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    NYX_SUN='X-Nyx-Subsolar-Mdeg'
    PLANET_SUN='X-Planet-Subsolar-Mdeg'
    def setup(self):
        super().setup();self.connection.settimeout(6)
        self.remote=hasattr(self.server,'share')
        self.authority='%s:%s'%self.server.server_address[:2]
    def log_message(self,*a):pass
    def safe(self,post=False):
        if self.headers.get('Host')!=self.authority or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):return False
        if self.remote and self.server.share.listener is not self.server:return False
        origin=self.headers.get('Origin')
        return (not post and origin is None) or origin=='http://'+self.authority
    def allowed(self,leave=False):
        value=self.headers.get('X-Bridge','')
        if self.remote:return self.server.share.valid(self.server,self.client_address[0],value,leave)
        return secrets.compare_digest(value.encode(),self.server.app.key.encode())
    def squad_control(self):
        if not self.remote:return True
        _,grant=self.server.share.permission(self.server,self.client_address[0],self.headers.get('X-Bridge',''))
        return bool(grant)
    def do_POST(self):
        if not self.safe(True) or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Length','0')!='0':
            self.close_connection=True;return self.send_error(403)
        if self.path=='/squad/control':
            if (len(self.headers.get_all('X-Bridge',[]))!=1 or
                    not self.allowed() or not self.squad_control()):return self.send_error(403)
            from urllib.parse import unquote
            items=self.headers.get_all('X-Squad-Command',[])
            client=self.server.app.squad
            if client is None or len(items)!=1 or not 1<=len(items[0])<=512:
                return self.send_error(400)
            try:packet=json.loads(unquote(items[0],errors='strict'))
            except (UnicodeError,ValueError,RecursionError):return self.send_error(400)
            try:result=client.panel(packet)
            except ValueError as exc:result=dict(ok=False,message=str(exc))
            return self.reply('application/json',json.dumps(result,ensure_ascii=False).encode())
        if self.path=='/squad/hud':
            if self.remote or not self.allowed():return self.send_error(403)
            client=self.server.app.squad
            items=self.headers.get_all('X-Squad-HUD',[])
            if client is None or len(items)!=1 or not re.fullmatch('[01][01]',items[0]):
                return self.send_error(400)
            client.set_hud(items[0][0]=='1',items[0][1]=='1')
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/hud':
            if self.remote or not self.allowed():return self.send_error(403)
            token=self.headers.get('X-Window-Session','')
            if not re.fullmatch('[a-f0-9]{32}',token):return self.send_error(403)
            from quantum_hud import parse
            try:seq,packet=parse(self.headers.get('X-Hud',''))
            except (ValueError,TypeError,OverflowError,RecursionError):return self.send_error(400)
            if not self.server.app.game_capture.update_hud(token,seq,packet):return self.send_error(403)
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/marks':
            if self.remote or not self.allowed():return self.send_error(403)
            values=self.headers.get_all('X-Surface-Marks',[])
            if len(values)!=1:return self.send_error(400)
            try:self.server.app.marks.write(values[0])
            except (ValueError,TypeError,OverflowError,RecursionError):return self.send_error(400)
            except OSError:return self.send_error(503)
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/voice-pref':
            if self.remote or not self.allowed():return self.send_error(403)
            app=self.server.app
            value=self.headers.get('X-Nav-Voice','')
            if not re.fullmatch(r'(?:on|off)-(?:duo|daisy|blue|system)',value):return self.send_error(400)
            with app.nav_lock:
                app.nav_pref=value
                try:
                    app.voice_file.parent.mkdir(parents=True,exist_ok=True)
                    tmp=app.voice_file.with_suffix('.tmp')
                    tmp.write_text(value,'ascii')
                    tmp.replace(app.voice_file)
                except OSError:return self.send_error(500)
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/om':
            if self.remote or not self.allowed():return self.send_error(403)
            row=self.headers.get('X-OM','')
            if not re.fullmatch(r'[a-z0-9]{4,6},[0-9]{1,8},[0-9]{1,8}',row):return self.send_error(400)
            name,body,r=row.split(',')
            result=self.server.app.om.save(name,[int(body),int(r)])
            if result!=200:return self.send_error(result)
            return self.reply('application/json',json.dumps(self.server.app.om.snapshot).encode())
        if self.path=='/navigation/status':
            if self.remote or not self.allowed():return self.send_error(403)
            state=self.headers.get('X-Nav-State','')
            if state not in ('choosing','confirm','starting','playing','calibrate','following','low_detail','coords','coords_view',
                             'stalled','drift','denied','inactive','unreadable','missing','constraints','picker_error',
                             'hidden','ended','timeout','play_error','frame_error','not_window','unknown_surface',
                             'wrong_title','expired','stopped'):return self.send_error(400)
            choice=self.headers.get('X-Nav-Choice','')
            if state=='confirm' and (len(choice)!=36 or any(c not in 'abcdef0123456789-' for c in choice)):
                return self.send_error(400)
            with self.server.app.nav_lock:
                self.server.app.nav_status=(time.monotonic(),state)
                self.server.app.nav_choice=choice if state=='confirm' else ''
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/space':
            if self.remote or not self.allowed():return self.send_error(403)
            raw=self.headers.get('X-Position','')
            if raw:
                if not re.fullmatch(r'[012],[01](?:,-?(?:0|[1-9][0-9]{0,11})){3}',raw):return self.send_error(400)
                if any(abs(int(v))>300000000000 for v in raw.split(',')[2:]):return self.send_error(400)
            self.server.app.space_fix=(time.monotonic(),('['+raw+']').encode())
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/planet':
            if self.remote or not self.allowed():return self.send_error(403)
            raw=self.headers.get('X-Position','')
            if raw:
                if not re.fullmatch(r'\d{1,2}(?:,-?(?:0|[1-9]\d{0,8})){2}',raw,re.ASCII):return self.send_error(400)
                i,lon,lat=map(int,raw.split(','))
                if i>=32 or abs(lon)>180000000 or abs(lat)>90000000:return self.send_error(400)
                raw=f'{i},{lon},{lat}'
            # Keep NYX I (slot 28) compatible with existing paired readers. Slots
            # 0..27 have known axes. Never combine angles from different fixes.
            nyx=self.headers.get_all(self.NYX_SUN,[])
            other=self.headers.get_all(self.PLANET_SUN,[])
            sun=nyx+other
            if sun and (len(sun)!=1 or not raw or (i!=28 if nyx else i>=28) or len(self.headers.get_all('X-Position'))!=1
                        or not re.fullmatch(r'0|-?[1-9][0-9]{0,5}',sun[0]) or abs(int(sun[0]))>180000):
                return self.send_error(400)
            self.server.app.planet_fix=(time.monotonic(),('['+raw+']').encode(),*sun)
            return self.reply('application/json',b'{}')
        if self.path=='/navigation/fix':
            if self.remote or not self.allowed():return self.send_error(403)
            raw=self.headers.get('X-Position','')
            if raw and not re.fullmatch(r'(?:0|[1-9][0-9]{0,3})(?:,-?(?:0|[1-9][0-9]{0,6})){2}(?:,-?(?:0|[1-9][0-9]{0,3})){3}',raw):return self.send_error(400)
            # Match height to the same sample. Never reuse an older deck's Z.
            z=self.headers.get('X-Chart-Height','')
            if z:
                if not raw or not re.fullmatch(r'-?(?:0|[1-9][0-9]{0,6})',z,re.ASCII):return self.send_error(400)
                raw+=','+z
            self.server.app.nav_fix=(time.monotonic(),('['+raw+']').encode())
            return self.reply('application/json',b'{}')
        if self.path=='/inventory':
            if not self.allowed():return self.send_error(403)
            rec=getattr(getattr(self.server.app.hub,'log_reader',None),'rec',None)
            if rec is None:return self.send_error(503)
            return self.reply('application/json',rec.pack_view())
        if self.path=='/sorties':
            if self.remote or not self.allowed():return self.send_error(403)
            rec=getattr(getattr(self.server.app.hub,'log_reader',None),'rec',None)
            if rec is None:return self.send_error(503)
            try:data=rec.panel(self.headers.get('X-Record','view'))
            except ValueError:return self.send_error(400)
            return self.reply('application/json',data)
        if self.path=='/book':
            if not self.allowed():return self.send_error(403)
            reader=getattr(self.server.app.hub,'log_reader',None)
            book=getattr(reader,'book',None)
            if book is None:return self.reply('application/json',b'{}',503)
            raw=self.headers.get('X-Fit','')
            if len(raw)>20000:return self.send_error(400)
            try:
                from urllib.parse import unquote
                req=json.loads(unquote(raw)) if raw else {}
                if not isinstance(req,dict):return self.send_error(400)
                if self.remote:
                    if req.get('op','view')!='view':return self.send_error(403)
                    result=book.view(remote=True)
                else:
                    result=book.action(req,reader.path)
            except (ValueError,TypeError,KeyError,RecursionError,OSError) as exc:
                message=str(exc)[:80] if type(exc) is ValueError else '档案请求无效'
                return self.reply('application/json',json.dumps(dict(error=message)).encode(),409)
            outfit.book_labels(result)
            return self.reply('application/json',json.dumps(result).encode())
        if self.path=='/deck/launch':
            # Consume only a recent request made by this desktop's native UI.
            if self.remote or not self.allowed():return self.send_error(403)
            app=self.server.app
            with app.lock:
                flight=app.flight_until>time.monotonic()
                app.flight_until=0.
            return self.reply('application/json',json.dumps(dict(flight=flight)).encode())
        if self.path=='/deck/guide':
            # A local guide request can only raise the desktop dialog. There
            # is deliberately no HTTP endpoint for Setup or Windows tools.
            if (self.remote or not self.allowed() or
                    self.headers.get_all('X-Flight-Guide',[])!=['open']):
                return self.send_error(403)
            tools=self.server.app.flight_tools
            if tools is None:return self.reply('application/json',b'{"ok":false}')
            tools.requested.set()
            return self.reply('application/json',b'{"ok":true}')
        if self.path in ('/deck/state','/deck/tap','/deck/cancel','/deck/layout','/deck/axis'):
            if not self.allowed():return self.send_error(403)
            if self.remote and self.path=='/deck/layout':return self.send_error(403)
            if self.remote and self.path=='/deck/axis':
                ops=self.headers.get_all('X-Axis-Op',[])
                if len(ops)!=1 or ops[0] not in ('choices','configure','disable','take','set','release'):
                    return self.send_error(403)
            app=self.server.app
            # A throttle lease rechecks the original grant until release. Never
            # keep the handler, incoming headers or its socket alive for it.
            srv=self.server if self.remote else None
            addr,token=self.client_address[0],self.headers.get('X-Bridge','')
            def permission():
                if srv is None:return ('desktop','local')
                return srv.share.permission(srv,addr,token)
            if self.remote and self.path=='/deck/axis' and ops[0] in ('choices','configure','disable') and not permission()[1]:
                return self.send_error(403)
            from cockpit import for_display
            result=for_display(app).handle(self.path[6:],self.headers,permission)
            return self.reply('application/json',json.dumps(result,ensure_ascii=False).encode())
        if self.remote:
            if self.path=='/pair':
                code,token=self.server.share.pair(self.server,self.client_address[0],self.headers.get('X-Pair','').encode())
                return self.reply('application/json',json.dumps(dict(token=token)).encode(),code)
            if self.path=='/leave' and self.allowed(True):return self.reply('application/json',b'{}')
            return self.send_error(403)
        if not self.allowed() or not self.path.startswith('/lan/'):return self.send_error(403)
        try:
            state=self.server.app.share.manage(self.path[5:],self.headers.get('X-Option',''))
            return self.reply('application/json',json.dumps(state).encode())
        except (OSError,ValueError,subprocess.SubprocessError):
            return self.reply('application/json',b'{}',409)
    def do_GET(self):
        if not self.safe():return self.send_error(403)
        if self.remote and self.path=='/navigation/scripts':
            if not self.allowed():return self.send_error(403)
            app=self.server.app
            # A short-lived, read-only script path. Never put a control token in a URL.
            ticket=secrets.token_urlsafe(24)
            with app.lock:
                now=time.monotonic()
                app.nav_grants={k:v for k,v in app.nav_grants.items() if v[0]>now}
                if len(app.nav_grants)>=24:return self.send_error(429)
                app.nav_grants[ticket]=(now+30,self.headers['X-Bridge'])
            return self.reply('application/json',json.dumps({'ticket':ticket}).encode())
        if self.remote and self.path.startswith('/navfiles/'):
            parts=self.path.split('/')
            if len(parts)!=4 or not (parts[3] in ('squad.js','squad.css') or
                    (parts[3].endswith('.js') and parts[3][:-3] in nav_store.SCRIPTS)):
                return self.send_error(404)
            app=self.server.app
            with app.lock:expiry,token=app.nav_grants.get(parts[2],(0,''))
            if time.monotonic()>expiry or not self.server.share.valid(self.server,self.client_address[0],token):
                return self.send_error(403)
            return self.reply(*app.files['/'+parts[3]])
        if self.path.startswith('/navigation/audio/'):
            if not self.allowed():return self.send_error(403)
            from nav_voice import prompt
            cue=self.path.removeprefix('/navigation/audio/')
            # Avoid speaking over desktop fuel and quantum-exit alerts.
            voice=getattr(self.server.app,'voice',None)
            alert={'fuel':'qf','drop':'qt'}.get(cue.partition('/')[2])
            if (not self.remote and alert and voice and voice.audio and voice.cfg['alerts']
                    and alert in voice.cfg['enabled']):
                return self.reply('audio/wav',b'',202)
            sound=prompt(cue)
            return self.reply('audio/wav',sound or b'',200 if sound else 204)
        app=self.server.app
        if self.path=='/navigation/marks':
            if self.remote or not self.allowed():return self.send_error(403)
            try:points=app.marks.read()
            except (OSError,ValueError,TypeError,OverflowError,RecursionError):return self.send_error(503)
            return self.reply('application/json',points)
        if self.path=='/navigation/window':
            if self.remote or not self.allowed():return self.send_error(403)
            token=self.headers.get('X-Window-Session','')
            if not re.fullmatch('[a-f0-9]{32}',token):return self.send_error(403)
            meta={}
            mask=app.game_capture.take(token,meta)
            if mask is None:return self.reply('application/octet-stream',b'',410)
            return self.reply('application/octet-stream',mask,headers=meta)
        if self.path=='/navigation/control':
            if self.remote or not self.allowed():return self.send_error(403)
            now=time.monotonic()
            active=self.headers.get('X-Follow')
            if active not in ('on','off'):return self.send_error(400)
            with app.nav_lock:
                expiry,action=app.nav_command
                if now>expiry:action=''
                if active=='on' or now-app.nav_seen>4 or not app.nav_active:
                    app.nav_seen=now
                    app.nav_active=active=='on'
                    if action=='bind' or action.startswith('native:'):app.nav_command=(0.,'')
                    if action.startswith('confirm:'):
                        if active!='on' or action!='confirm:'+app.nav_choice:action=''
                        else:app.nav_command=(0.,'')
                elif action!='stop':action=''
            return self.reply('application/json',json.dumps(action).encode())
        if self.path=='/navigation/status':
            if self.remote or not self.allowed():return self.send_error(403)
            stamp,state=app.nav_status
            return self.reply('application/json',json.dumps(dict(state=state,age=round(time.monotonic()-stamp,1))).encode())
        if self.path=='/navigation/fix':
            if not self.allowed():return self.send_error(403)
            stamp,data=app.nav_fix
            if self.headers.get('X-Chart-Dimensions')!='3' and data.count(b',')==6:
                data=data.rsplit(b',',1)[0]+b']'
            return self.reply('application/json',data if time.monotonic()-stamp<3 else b'[]')
        if self.path=='/navigation/space':
            if not self.allowed():return self.send_error(403)
            stamp,data=app.space_fix
            return self.reply('application/json',data if time.monotonic()-stamp<1.65 else b'[]')
        if self.path=='/navigation/planet':
            if not self.allowed():return self.send_error(403)
            stamp,data,*sun=app.planet_fix
            if time.monotonic()-stamp>=1.6:return self.reply('application/json',b'[]')
            field=self.NYX_SUN if data.startswith(b'[28,') else self.PLANET_SUN
            extra={field:sun[0]} if sun else {}
            extra['X-Planet-Age-Ms']=str(max(0,int((time.monotonic()-stamp)*1000)))
            return self.reply('application/json',data,headers=extra)
        if self.path=='/frame':
            if not self.allowed():return self.send_error(403)
            page=self.headers.get('X-Squad-Page')=='1'
            data=app.frame(with_squad=not self.remote,with_page=page,
                           manage=page and self.squad_control());typ='application/json'
        elif (re.fullmatch(r'/ordnance/[a-z0-9_]{3,96}\.bin',self.path) or
              re.fullmatch(r'/gear/(?:[a-z0-9]{2,16})-[fb]\.png',self.path)):
            if not self.allowed():return self.send_error(403)
            try:typ,data=visual_media.read(ASSETS,self.path)
            except (OSError,ValueError):return self.send_error(404)
        elif self.path.startswith('/nyx/'):
            if not self.allowed():return self.send_error(403)
            match=re.fullmatch(r'/nyx/([0-9a-f]{64})\.bin',self.path)
            # BaseHTTPRequestHandler collapses multiple leading slashes in self.path.
            if not match or self.requestline.split()[1]!=self.path:return self.send_error(404)
            try:data=app.navigation.read(self.path[1:])
            except (OSError,ValueError):return self.send_error(404)
            if not 0<len(data)<=nav_store.MAX_ASSET or hashlib.sha256(data).hexdigest()!=match[1]:
                return self.send_error(404)
            typ='application/octet-stream'
        elif re.fullmatch(r'/stations/[0-9a-f]{64}\.(?:png|webp)',self.path):
            if not self.allowed():return self.send_error(403)
            try:data=app.navigation.read(self.path[1:])
            except (OSError,ValueError):return self.send_error(404)
            if len(data)>1000000 or hashlib.sha256(data).hexdigest()!=self.path[10:74]:return self.send_error(404)
            if self.path.endswith('.webp'):
                if data[:4]!=b'RIFF' or data[8:12]!=b'WEBP':return self.send_error(404)
                typ='image/webp'
            else:
                if not data.startswith(b'\x89PNG\r\n\x1a\n'):return self.send_error(404)
                typ='image/png'
        elif self.path in app.files:
            typ,data=app.files[self.path]
            if self.remote and typ.startswith('image/') and not self.allowed():return self.send_error(403)
            if self.remote and nav_store.protected(self.path[1:]):return self.send_error(403)
            if not self.remote and self.path=='/':
                data=data.replace(b'</head>',b'<link rel="stylesheet" href="squad.css"></head>',1)
                data=data.replace(b'</body>',b'<script src="squad.js"></script></body>',1)
            if not self.remote and self.path=='/' and app.nav_pref:
                data=data.replace(b'<html ',b'<html data-nav-voice="'+app.nav_pref.encode('ascii')+b'" ',1)
            if self.remote and self.path=='/':
                data=data.replace(b'<html ',b'<html data-lan="true" ',1)
                data=data.replace(b'</body>',b'<script data-nav="squad.js"></script></body>',1)
                for script in nav_store.SCRIPTS:
                    data=data.replace(('src="'+script+'.js"').encode(),('data-nav="'+script+'.js"').encode())
        elif re.fullmatch(r'/ships/[0-9a-f]{64}\.png',self.path):
            if self.remote and not self.allowed():return self.send_error(403)
            digest=self.path[7:-4]
            img=app.atlas_files.get(digest)
            if img is None:
                if digest not in app.fleet.values():return self.send_error(404)
                img=ASSETS/self.path[1:]
            if img.suffix=='.xqa':
                try:data=visual_media.read_atlas(img.parent,digest)
                except (OSError,ValueError):return self.send_error(404)
            else:
                if not img.is_file() or img.is_symlink() or img.stat().st_size>4194304:return self.send_error(404)
                data=img.read_bytes()
            typ='image/png'
            if hashlib.sha256(data).hexdigest()!=digest:return self.send_error(404)
        else:return self.send_error(404)
        self.reply(typ,data)
    def reply(self,typ,data,status=200,headers=None):
        self.send_response(status)
        for name,value in (headers or {}).items():self.send_header(name,value)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type',typ)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Content-Security-Policy',"default-src 'none'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers();self.wfile.write(data)
def display():
    user=ctypes.windll.user32
    screens=[]
    @ctypes.WINFUNCTYPE(W.BOOL,W.HANDLE,W.HDC,ctypes.POINTER(W.RECT),W.LPARAM)
    def add(m,dc,r,param):
        a=r.contents
        if (a.left,a.top)!=(0,0):screens.append((a.left,a.top,a.right-a.left,a.bottom-a.top))
        return True
    user.EnumDisplayMonitors(None,None,add,0)
    if not screens:return []
    x,y,w,h=max(screens,key=lambda i:i[2]*i[3])
    return ['--window-position=%d,%d'%(x+8,y+8),'--window-size=%d,%d'%(w-16,h-60)]
class Display:
    def __init__(self,hub):
        self.hub=hub
        self.cockpit=None
        self.flight_tools=None
        self.flight_until=0.
        self.squad=None
        self.navigation=nav_store.Assets(ASSETS)
        self.om=OrbitSurvey()
        self.nav_grants={}
        self.key=secrets.token_hex(24)
        from mark_store import MarkStore
        self.marks=MarkStore()
        self.nav_lock=threading.Lock()
        from game_window import Capture
        self.game_capture=Capture()
        self.nav_seen=-100.
        self.nav_active=False
        self.nav_command=(0.,'')
        self.voice_file=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'XingQiaoPanel'/'share'/'nav-voice.txt'
        self.nav_pref=''
        try:
            value=self.voice_file.read_text('ascii').strip()
            if re.fullmatch(r'(?:on|off)-(?:duo|daisy|blue|system)',value):self.nav_pref=value
        except (OSError,UnicodeError):pass
        self.nav_status=(time.monotonic(),'idle')
        self.nav_choice=''
        self.space_fix=(0,b'[]')
        self.planet_fix=(0,b'[]')
        self.nav_fix=(0,b'{}')
        self.files={}
        for name,t in [('index.html','text/html; charset=utf-8'),('mfd.css','text/css'),('mfd.js','text/javascript'),('fighter.svg','image/svg+xml'),('f8c.svg','image/svg+xml'),('instruments.js','text/javascript'),('lan.js','text/javascript'),('mobile.css','text/css')]:
            self.files['/' if name=='index.html' else '/'+name]=(t,(ASSETS/name).read_bytes())
        # The same manifest drives local loading, LAN ticket delivery and packing.
        for script in nav_store.SCRIPTS:
            name=script+'.js'
            self.files['/'+name]=('text/javascript',self.navigation.read(name))
        for name,t in [('squad.js','text/javascript'),('squad.css','text/css')]:
            self.files['/'+name]=(t,self.navigation.read(name))
        # Small protected chart overlay. Keep access to it behind the same
        # authenticated navigator loader as the base atlas. No new script URL.
        mark_root=ROOT/'mark_data'
        if mark_root.is_dir():
            revision=nav_store.Assets(mark_root/'scripts'/'mfd-web')
            try:
                for name in ('nyx_flight.js','planet_ui.js','navigator.js'):
                    self.files['/'+name]=('text/javascript',revision.read(name))
                # Some installations predate the glare-resistant HUD reader.
                if hasattr(revision,'archive') and nav_store.entry('nav_hud.js') in revision.archive.namelist():
                    self.files['/nav_hud.js']=('text/javascript',revision.read('nav_hud.js'))
                for name,t in [('squad.js','text/javascript'),('squad.css','text/css')]:
                    if hasattr(revision,'archive') and nav_store.entry(name) in revision.archive.namelist():
                        self.files['/'+name]=(t,revision.read(name))
            finally:revision.close()
        for name,t in [
            ('course.css','text/css'),('metro.css','text/css'),('space.css','text/css'),('planets.css','text/css'),
            ('navigator.css','text/css'),('ordnance.js','text/javascript'),('mount_data.js','text/javascript'),('mounts.js','text/javascript'),
            ('mounts.css','text/css'),('kit.js','text/javascript'),('kit.css','text/css'),('tactics.js','text/javascript'),
            ('tactics.css','text/css'),('book.js','text/javascript'),('book.css','text/css'),('nyx.css','text/css'),
        ]:
            self.files['/'+name]=(t,self.navigation.read(name))
        self.files['/cockpit.js']=('text/javascript',(ASSETS/'cockpit.js').read_bytes())
        self.files['/flightdeck.js']=('text/javascript',(ASSETS/'flightdeck.js').read_bytes())
        self.files['/flightdeck.css']=('text/css',(ASSETS/'flightdeck.css').read_bytes())
        self.files['/bridge.css']=('text/css',(ASSETS/'bridge.css').read_bytes())
        self.files['/bridge.js']=('text/javascript',(ASSETS/'bridge.js').read_bytes())
        for name in ('marks.css','marks_bar.css'):
            self.files['/'+name]=('text/css',(ASSETS/name).read_bytes())
        self.files['/cockpit.css']=('text/css',(ASSETS/'cockpit.css').read_bytes())
        self.rate=self.sample=self.sequence=None
        self.progress=self.next_check=0
        self.fleet={}
        try:self.atlas,self.atlas_files=load_atlas()
        except (OSError,ValueError):self.atlas,self.atlas_files={},{}
        self.names=name_map(self.atlas)
        kind,html=self.files['/']
        for tag,model in [('gladius','aegs_gladius'),('lightning','anvl_lightning_f8c')]:
            if model in self.atlas:
                attr='data-'+tag+'="ships/'+self.atlas[model]+'.png"'
                html=html.replace(b'<html ',b'<html '+attr.encode()+b' ',1)
        self.files['/']=kind,html
        self.lock=threading.Lock()
        self.share=Share(self,Handler)
        self.server=Host(('127.0.0.1',0),Handler)
        # A custom Windows ephemeral range can include the browser-blocked
        # port 10080. Keep it reserved while requesting a different port.
        if self.server.server_port==10080:
            with self.server:
                self.server=Host(('127.0.0.1',0),Handler)
        self.server.app=self
        threading.Thread(target=self.server.serve_forever,args=(.15,),daemon=True,name='mfd-local').start()
        self.url='http://127.0.0.1:%d/#%s'%(self.server.server_port,self.key)
    def frame(self,with_squad=False,with_page=False,manage=False):
        with self.lock:
            snap=self.hub.snapshot()
            clock=time.monotonic()
            if clock>=self.next_check:
                self.next_check=clock+5
                try:self.fleet=fleet()
                except (OSError,ValueError,AttributeError):pass
            if snap['fresh'] and snap['latest'] is not None:
                seq=snap['latest'].header.sequence
                if seq!=self.sequence:
                    self.sequence=seq;self.progress=clock
                elif clock-self.progress>5:
                    self.rate=self.sample=None
                    if with_page and self.squad is not None:
                        page=self.squad.page(self,dict(snap,fresh=False),clock)
                        page['manage']=manage
                        return json.dumps(dict(status='STALE',squadPage=page),ensure_ascii=False).encode()
                    return b'{"status":"STALE"}'
                now=snap['last_frame']
                if self.sample is None or seq<self.sample[0]:
                    self.sample=seq,now;self.rate=None
                elif now-self.sample[1]>=1:
                    self.rate=round((seq-self.sample[0])/(now-self.sample[1]),1)
                    self.sample=seq,now
            else:self.sample=self.rate=self.sequence=None
            d=encode(snap,self.rate)
            if d.get('ship') and self.cockpit is not None and self.cockpit.axis.owner:
                direction=self.cockpit.axis.dial_backing(snap,clock)
                if direction is not None:d['reverseMotion']=direction
            if with_squad and self.squad is not None:
                marks=self.squad.map_marks()
                if marks:d['squad']=marks
            if with_page and self.squad is not None:
                d['squadPage']=dict(self.squad.page(self,snap,clock),manage=manage)
            d["omRings"]=self.om.snapshot
            for w in d.get('weapons') or []:
                w['title']=outfit.describe(w['name'])
            reader=getattr(self.hub,'log_reader',None)
            if reader is not None and d.get('game')==3:
                d['journal']=reader.view
                if hasattr(reader,'rec'):d['field']=reader.rec.public
                book=getattr(reader,'book',None)
                if book and d.get('ship') and book.model==d.get('model'):
                    d['fit']=book.summary
                    note=book.mount_note(book.model) if hasattr(book,'mount_note') else None
                    if note:
                        labels={c for guns in note['direct'].values() for c in guns}
                        labels.update(b for _,b,_ in note['swaps'])
                        d['refit']=dict(note,titles={c:outfit.describe(c) for c in labels})
            if d.get('ship') and snap.get('recent'):
                d['recent']=snap['recent']
            k=model_key(d.get('model',''))
            digest=self.fleet.get(k) or hull_digest(self.atlas,self.names,k,d.get('ship',''))
            if digest:d['art']='ships/'+digest+'.png'
            elif k=='aegs_gladius':d['art']='fighter.svg'
            elif is_f8c(k,d.get('ship','')):
                d['art']='f8c.svg'
            return json.dumps(d,ensure_ascii=False,allow_nan=False).encode()
    def open(self):
        for root,exe in [('ProgramFiles(x86)','Microsoft/Edge/Application/msedge.exe'),('ProgramFiles','Google/Chrome/Application/chrome.exe')]:
            path=Path(os.environ.get(root,'C:/Program Files'))/exe
            if path.is_file():
                profile=Path(os.environ['LOCALAPPDATA'])/'XingQiaoPanel'/'share'/'mfd-browser'
                subprocess.Popen([str(path),'--user-data-dir='+str(profile),'--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-sync','--disable-extensions','--app='+self.url,*display()],close_fds=True)
                return
        os.startfile(self.url)
    def close(self):
        if self.cockpit is not None:self.cockpit.close()
        self.game_capture.stop()
        self.share.close()
        self.navigation.close()
        self.server.shutdown();self.server.server_close()
