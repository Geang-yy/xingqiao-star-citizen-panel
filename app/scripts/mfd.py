"""Read-only multi-function display, hosted by the existing StarBridge process."""
import json, math, time, os, threading, secrets, subprocess, http.server, ctypes, re
from pathlib import Path
from ctypes import wintypes as W
from mfd_lan import Share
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
                radiation=f(env,'ambient_radiation_rate'),task=task)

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

def fleet():
    index=ASSETS/'ships.json'
    if not index.exists():return {}
    if index.stat().st_size>262144:raise ValueError('fleet index too large')
    records=json.loads(index.read_bytes())
    return {model_key(k):v for k,v in records.items() if model_key(k) and isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v)}
def encode(s,hz):
    ready=s['fresh'] and s['status']=='CONNECTED'
    result=dict(status='STALE' if s['status']=='CONNECTED' and not ready else s['status'],hz=hz if ready else None)
    if not ready:return result
    r=s['latest']
    game=field(r,'game');debug=field(game,'debug')
    location=field(field(field(r,'actor'),'state'),'location')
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
    result.update(ship=v.name or v.class_name or '未识别载具',maker=v.manufacturer,model=v.class_name,mode=f(mode,'mode'),
        gear=f(state,'gear'),vtol=f(state,'vtol'),coupled=av(settings,'ifcs_coupled'),cruise=av(settings,'ifcs_cruise_mode'),
        hp=f(v,'health'),shield=f(shield,'level'),faces=[round(t,3) if math.isfinite(t) else None for t in shield.faces[:4]] if shield else [],
        speed=f(inst,'speed'),alt=f(inst,'altitude'),radar=f(inst,'radar_altitude'),vs=f(inst,'vertical_speed_indicator'),
        head=f(inst,'heading'),g=f(field(inst,'g_meter'),'current'),boost=f(field(inst,'boost'),'reserves'),
        h2=f(inst,'hydrogen_fuel'),qf=f(inst,'quantum_fuel'),decoy=cm.get(1),noise=cm.get(2),
        systems=[f(ann,k) for k in ('pwr','wpn','thr','shld','cool','qdrv','radr','hit','misl','prox')],
        power=[f(power,k) for k in ('powerplants','engines','weapons','coolers','life_support','gravity_generators','sensors','shield_generators','shield_emitters')],
        weapons=[dict(name=w.name,on=w.is_powered,ready=w.ready_to_fire) for w in arms.weapons] if arms else None,
        quantum=f(qt,'state'),target=f(field(qt,'destination'),'display_name'),spool=f(qt,'spool_ratio'),cal=f(qt,'calibration_ratio'),
        dist=f(qt,'remaining_distance_m'),eta=f(qt,'eta_seconds'))
    return result

class Host(http.server.ThreadingHTTPServer):
    daemon_threads=True
    def handle_error(self,*a):pass
class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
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
    def do_POST(self):
        if not self.safe(True) or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Length','0')!='0':
            self.close_connection=True;return self.send_error(403)
        if self.path in ('/deck/state','/deck/tap','/deck/cancel','/deck/layout'):
            if not self.allowed():return self.send_error(403)
            if self.remote and self.path=='/deck/layout':return self.send_error(403)
            app=self.server.app
            def permission():
                if not self.remote:return ('desktop','local')
                return self.server.share.permission(self.server,self.client_address[0],self.headers.get('X-Bridge',''))
            with app.lock:
                if app.cockpit is None:
                    from cockpit import Cockpit
                    app.cockpit=Cockpit(app.hub)
            result=app.cockpit.handle(self.path[6:],self.headers,permission)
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
        app=self.server.app
        if self.path=='/frame':
            if not self.allowed():return self.send_error(403)
            data=app.frame();typ='application/json'
        elif self.path in app.files:
            typ,data=app.files[self.path]
            if self.remote and typ.startswith('image/') and not self.allowed():return self.send_error(403)
            if self.remote and self.path=='/':data=data.replace(b'<html ',b'<html data-lan="true" ',1)
        elif re.fullmatch(r'/ships/[0-9a-f]{64}\.png',self.path):
            if self.remote and not self.allowed():return self.send_error(403)
            if self.path[7:-4] not in app.fleet.values():return self.send_error(404)
            img=ASSETS/self.path[1:]
            if not img.is_file() or img.is_symlink() or img.stat().st_size>4194304:return self.send_error(404)
            data=img.read_bytes();typ='image/png'
        else:return self.send_error(404)
        self.reply(typ,data)
    def reply(self,typ,data,status=200):
        self.send_response(status)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type',typ)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Content-Security-Policy',"default-src 'none'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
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
        self.key=secrets.token_hex(24)
        self.files={}
        for name,t in [('index.html','text/html; charset=utf-8'),('mfd.css','text/css'),('mfd.js','text/javascript'),('fighter.svg','image/svg+xml'),('f8c.svg','image/svg+xml'),('instruments.js','text/javascript'),('lan.js','text/javascript'),('mobile.css','text/css')]:
            self.files['/' if name=='index.html' else '/'+name]=(t,(ASSETS/name).read_bytes())
        self.files['/cockpit.js']=('text/javascript',(ASSETS/'cockpit.js').read_bytes())
        self.files['/cockpit.css']=('text/css',(ASSETS/'cockpit.css').read_bytes())
        self.rate=self.sample=self.sequence=None
        self.progress=self.next_check=0
        self.fleet={}
        self.lock=threading.Lock()
        self.share=Share(self,Handler)
        self.server=Host(('127.0.0.1',0),Handler)
        self.server.app=self
        threading.Thread(target=self.server.serve_forever,args=(.15,),daemon=True,name='mfd-local').start()
        self.url='http://127.0.0.1:%d/#%s'%(self.server.server_port,self.key)
    def frame(self):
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
                    return b'{"status":"STALE"}'
                now=snap['last_frame']
                if self.sample is None or seq<self.sample[0]:
                    self.sample=seq,now;self.rate=None
                elif now-self.sample[1]>=1:
                    self.rate=round((seq-self.sample[0])/(now-self.sample[1]),1)
                    self.sample=seq,now
            else:self.sample=self.rate=self.sequence=None
            d=encode(snap,self.rate)
            if d.get('ship') and snap.get('recent'):
                d['recent']=snap['recent']
            k=model_key(d.get('model',''))
            if k and k in self.fleet:d['art']='ships/'+self.fleet[k]+'.png'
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
        self.share.stop()
        self.server.shutdown();self.server.server_close()
