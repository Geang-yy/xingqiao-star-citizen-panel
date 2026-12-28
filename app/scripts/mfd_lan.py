"""Optional local network view. Pairing is independent of game and desktop credentials."""
import os,threading,time,json,ipaddress,secrets,subprocess,socket,http.server
from pathlib import Path
from pair_qr import make_qr

PORT=29640
PRIVATE=[ipaddress.ip_network(s) for s in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')]
QUERY=r'''$ErrorActionPreference="Stop";Get-NetIPConfiguration |Where-Object {$_.NetAdapter.Status -eq "Up" -and $_.NetAdapter.HardwareInterface}| ForEach-Object {$x=$_;foreach($ip in $x.IPv4Address){[pscustomobject]@{ip=$ip.IPAddress;bits=$ip.PrefixLength;gw=@($x.IPv4DefaultGateway.NextHop);profile=[string]$x.NetProfile.NetworkCategory}}}|ConvertTo-Json -Compress'''
def networks():
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    out=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-Command',QUERY],capture_output=True,check=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    items=json.loads(out.stdout or b'[]')
    result={}
    for entry in items if isinstance(items,list) else [items]:
        net=ipaddress.ip_interface(str(entry['ip'])+'/'+str(entry['bits']))
        if not any(net.network.subnet_of(private) for private in PRIVATE):continue
        try:
            if not any(ipaddress.ip_address(gw) in net.network for gw in entry['gw'] if gw):continue
        except ValueError:continue
        result[str(net.ip)]=(net.network,entry['profile']=='Public')
    return result

class Listener(http.server.ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    request_queue_size=24
    def __init__(self,ip,net,share,port):
        self.share=share;self.net=net;self.app=share.app
        self.slots=threading.BoundedSemaphore(36)
        super().__init__((ip,port),share.handler)
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        self.socket.bind(self.server_address)
        self.server_address=self.socket.getsockname()
        self.server_name,self.server_port=self.server_address[:2]
    def verify_request(self,request,addr):
        return ipaddress.ip_address(addr[0]) in self.net
    def process_request(self,request,addr):
        if not self.slots.acquire(False):
            self.shutdown_request(request);return
        try:super().process_request(request,addr)
        except Exception:self.slots.release();raise
    def process_request_thread(self,*a):
        try:super().process_request_thread(*a)
        finally:self.slots.release()
    def handle_error(self,*a):pass

class Share:
    def __init__(self,app,handler):
        self.app=app;self.handler=handler
        self.lock=threading.RLock();self.control=threading.Lock()
        self.listener=None;self.clients={};self.interfaces={};self.fails={}
        self.closed=False
        self.clear()
    def clear(self):
        self.pin=self.ticket='';self.expiry=0;self.qr=[];self.fails.clear()
    def start(self,ip,net,port=PORT):
        srv=Listener(ip,net,self,port)
        self.listener=srv
        self.address='http://'+ip+':'+str(srv.server_port)+'/'
        self.last=time.monotonic()
        threading.Thread(target=srv.serve_forever,args=(.2,),daemon=True,name='mfd-view').start()
        threading.Thread(target=self.idle,args=(srv,),daemon=True,name='mfd-expiry').start()
    def idle(self,srv):
        while True:
            time.sleep(10)
            with self.lock:
                if srv is not self.listener:return
                self.prune()
                if self.clients or time.monotonic()-self.last<600:continue
                self.stop()
                return
    def stop(self):
        with self.lock:
            srv=self.listener;self.listener=None
            self.clients.clear();self.clear()
            if srv:
                srv.shutdown();srv.server_close()
    def prune(self):
        now=time.monotonic()
        if self.expiry<=now:self.clear()
        for token,c in list(self.clients.items()):
            if c['expiry']<=now or now-c['seen']>600:self.clients.pop(token)
    def new(self):
        self.clear()
        self.ticket=secrets.token_urlsafe(20)
        self.pin=str(secrets.randbelow(1000000)).zfill(6)
        self.qr=make_qr(self.address+'#join='+self.ticket)
        self.last=time.monotonic();self.expiry=self.last+120
    def pair(self,srv,ip,provided):
        with self.lock:
            self.prune()
            if srv is not self.listener or not self.ticket:return 410,None
            if len(self.clients)>=6:return 409,None
            if self.fails.get(ip,0)>=6 or sum(self.fails.values())>=24:return 429,None
            if not (secrets.compare_digest(provided,self.ticket.encode()) or secrets.compare_digest(provided,self.pin.encode())):
                self.fails[ip]=self.fails.get(ip,0)+1
                return 403,None
            token=secrets.token_urlsafe(32)
            self.last=time.monotonic()
            self.clients[token]=dict(ip=ip,seen=self.last,expiry=self.last+21600,id=secrets.token_hex(8),grant='')
            self.clear();return 200,token
    def valid(self,srv,ip,token,leave=False):
        with self.lock:
            self.prune()
            c=self.clients.get(token)
            if self.listener is not srv or not c or c['ip']!=ip:return False
            c['seen']=self.last=time.monotonic()
            if leave:del self.clients[token]
            return True
    def permission(self,srv,ip,token):
        with self.lock:
            self.prune()
            c=self.clients.get(token)
            if not c or self.listener is not srv or c['ip']!=ip:return None,None
            return c['id'],c['grant']
    def close(self):
        # An outstanding adapter query must not start a listener after application exit.
        with self.lock:
            self.closed=True
            self.stop()

    def _snapshot(self):
        now=time.monotonic()
        return dict(active=bool(self.listener),address=self.address if self.listener else None,
                    options=[dict(ip=k,public=v[1]) for k,v in self.interfaces.items()],
                    pin=self.pin,qr=self.qr,seconds=max(0,int(self.expiry-now)),
                    devices=[dict(ip=c['ip'],id=c['id'],control=bool(c['grant']),online=now-c['seen']<20)
                             for c in self.clients.values()])

    def poll_local(self):
        # Never stall the Tk event loop behind an adapter check or listener shutdown.
        if not self.lock.acquire(blocking=False):return None
        try:
            self.prune()
            return self._snapshot()
        finally:
            self.lock.release()

    def manage(self,op,arg,cancel=None):
        with self.control:
            refresh=op in ('info','open') and not self.listener
            choices=networks() if refresh else None
            with self.lock:
                if self.closed or (cancel and cancel.is_set()):raise ValueError()
                if refresh:self.interfaces=choices
                self.prune()
                if op=='open':
                    if arg not in self.interfaces or self.listener:raise ValueError()
                    self.start(arg,self.interfaces[arg][0])
                    self.new()
                elif op=='new':
                    if not self.listener or len(self.clients)>=6:raise ValueError()
                    self.new()
                elif op=='stop':self.stop()
                elif op in ('grant','revoke'):
                    client=next((c for c in self.clients.values() if c['id']==arg),None)
                    if not client:raise ValueError()
                    client['grant']=secrets.token_hex(12) if op=='grant' else ''
                elif op=='drop':
                    for t,c in list(self.clients.items()):
                        if c['id']==arg:self.clients.pop(t)
                elif op not in ('info','status'):raise ValueError()
                return self._snapshot()
