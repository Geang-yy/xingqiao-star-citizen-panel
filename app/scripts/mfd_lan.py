"""Optional local network view. Pairing is independent of game and desktop credentials."""
import os,threading,time,json,ipaddress,secrets,subprocess,socket,http.server
from pathlib import Path
from typing import NamedTuple
from pair_qr import make_qr

PORT=29640
PRIVATE=[ipaddress.ip_network(s) for s in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')]
# The Windows networking cmdlet may omit WLAN, the hardware flag or an IPv4
# default route. Read live unicast addresses/masks independently through .NET.
# Only return ASCII, never the adapter name, MAC, SSID or DNS servers.
# Keep the native and PowerShell filters in sync. A bridge owns the host
# address even when its underlying physical adapters have no IPv4 address.
_SKIP_PATTERN = (r'virtual|wi[- ]?fi direct|hosted network|loopback|hyper-v|vmware|virtualbox|'
                 r'bluetooth|wintun|wireguard|tap-windows|vpn|tailscale|zerotier|虚拟|蓝牙')
_BRIDGE_DRIVER = r'\bmultiplexor\b|\b(?:mac|network)\s+bridge\b|网桥|网络桥'
_BRIDGE_NAME = r'网桥|网络桥|(?<![a-z])bridge(?![a-z])'
QUERY=r'''
$ErrorActionPreference = 'Stop'
$adapters = @{}
$profiles = @{}
$rows = @()
try {
    foreach ($a in @(Get-NetAdapter -ErrorAction Stop)) {
        $adapters[[int]$a.ifIndex] = $a
    }
} catch {}
try {
    foreach ($p in @(Get-NetConnectionProfile -ErrorAction Stop)) {
        $profiles[[int]$p.InterfaceIndex] = [string]$p.NetworkCategory
    }
} catch {}
$skip = '__SKIP__'
$bridgeDriver = '__BRIDGE_DRIVER__'
$bridgeName = '__BRIDGE_NAME__'
foreach ($nic in [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
    if ($nic.OperationalStatus -ne 'Up' -or $nic.Description -match $skip) { continue }
    try {
        $props = $nic.GetIPProperties()
        $index = [int]$props.GetIPv4Properties().Index
        if (!$index) { continue }
        $adapter = $adapters[$index]
        $type = [int]$nic.NetworkInterfaceType
        if ($type -in 24,131) { continue }
        $bridge = ($nic.Description -match $bridgeDriver) -or ($nic.Name -match $bridgeName) -or ($adapter.Name -match $bridgeName)
        $wifi = $false
        if ($bridge) {
            if ($nic.Name -match $skip -or $adapter.Name -match $skip) { continue }
        } else {
            if ($adapter.Virtual -eq $true) { continue }
            $wifi = $type -eq 71 -or $adapter.InterfaceType -eq 71 -or $adapter.NdisPhysicalMedium -in 1,9
            if (!$wifi -and $type -in 6,62,69,117 -and $nic.Description -match 'wi[- ]?fi|wlan|802\.11|wireless (lan|network)') { $wifi = $true }
            if (!$wifi -and ($type -notin 6,62,69,117 -or !$adapter.HardwareInterface)) { continue }
        }
        $gws = @()
        try {
            $gws = @($props.GatewayAddresses | Where-Object {$_.Address.AddressFamily -eq 'InterNetwork'} | ForEach-Object {$_.Address.ToString()})
        } catch {}
        foreach ($addr in $props.UnicastAddresses) {
            if ($addr.Address.AddressFamily -ne 'InterNetwork' -or $addr.DuplicateAddressDetectionState -ne 'Preferred') { continue }
            $rows += [pscustomobject]@{
                ip = $addr.Address.ToString()
                bits = $addr.IPv4Mask.ToString()
                gw = $gws
                profile = [string]$profiles[$index]
                wifi = [bool]$wifi
                bridge = [bool]$bridge
                index = $index
            }
        }
    } catch { continue }
}
ConvertTo-Json -InputObject $rows -Depth 4 -Compress
'''.replace('__SKIP__', _SKIP_PATTERN).replace('__BRIDGE_DRIVER__', _BRIDGE_DRIVER).replace('__BRIDGE_NAME__', _BRIDGE_NAME)


class Network(NamedTuple):
    subnet: ipaddress.IPv4Network
    public: bool
    wifi: bool = False
    routed: bool = True
    profile: str = ''
    index: int = 0
    bridge: bool = False

    def option(self, ip):
        if self.profile == 'Direct':
            return dict(ip=ip, public=True, label=ip + '  ·  本机 IPv4（请核对）',
                        caution='请确认 ' + ip + ' 是电脑当前连接的可信局域网地址。')
        parts = [ip, '网桥' if self.bridge else 'WLAN' if self.wifi else '以太网']
        caution = ''
        if self.public:
            if self.profile == 'Public':
                parts.append('公用网络')
                caution = 'Windows 将此网络标记为公用。'
            else:
                parts.append('网络类型未知')
                caution = '无法确认此网络的类型。'
        return dict(ip=ip, public=self.public, label='  ·  '.join(parts), caution=caution)


class NetworkChanged(ValueError):
    pass


def _networks(items, issues=None):
    """Accept usable LAN addresses only. A wireless LAN can be entirely local."""
    result = {}
    ambiguous = set()
    for row in items if isinstance(items, list) else [items]:
        if not isinstance(row, dict):
            continue
        try:
            addr = ipaddress.IPv4Interface(f"{row['ip']}/{row['bits']}")
        except (KeyError, ValueError):
            continue
        net, ip = addr.network, addr.ip
        if (not any(net.subnet_of(p) for p in PRIVATE)
                or ip in (net.network_address, net.broadcast_address)):
            continue
        gateways = row.get('gw')
        routed = False
        for gw in gateways if isinstance(gateways, list) else [gateways]:
            try:
                router = ipaddress.IPv4Address(str(gw))
            except ValueError:
                continue
            if router in net and router not in (net.network_address, net.broadcast_address, ip):
                routed = True
                break
        bridge = row.get('bridge') is True
        wifi = not bridge and row.get('wifi') is True
        if not (wifi or routed):
            if issues is not None: issues.add("gateway")
            continue
        profile = row.get('profile') or ''
        warning = profile not in ('Private','DomainAuthenticated')
        option = Network(net, warning, wifi, routed, profile, row.get('index', 0), bridge)
        key = str(ip)
        if key in result and result[key] != option:
            ambiguous.add(key)
        result[key] = option
    for key in ambiguous:
        if issues is not None: issues.add("ambiguous")
        del result[key]
    return dict(sorted(result.items(), key=lambda x: (x[1].public, not x[1].routed, not x[1].wifi)))


# The system IP Helper API reports a physical WLAN's unicast prefix even
# without a default route. No WLAN scan, SSID or location permission required.
import ctypes as _c
import re as _re

_U32 = _c.c_uint32
_PTR = _c.c_void_p
_SKIP = _re.compile(_SKIP_PATTERN, _re.I)
_BRIDGE_DESC = _re.compile(_BRIDGE_DRIVER, _re.I)
_BRIDGE_ALIAS = _re.compile(_BRIDGE_NAME, _re.I)
_WLAN = _re.compile(r'\b(?:wi[- ]?fi|wlan|802\.11|wireless (?:lan|network|ac|n))|无线网', _re.I)


class _Adapter(_c.Structure):
    # IP_ADAPTER_ADDRESSES_LH, through FirstGatewayAddress.
    _fields_ = [('length', _U32), ('index', _U32), ('next', _PTR), ('name', _PTR),
                ('unicast', _PTR), ('unused', _PTR * 4), ('description', _PTR),
                ('friendly', _PTR), ('physical', _c.c_byte * 8), ('physical_size', _U32),
                ('flags', _U32), ('mtu', _U32), ('kind', _U32), ('state', _U32),
                ('ipv6index', _U32), ('zones', _U32 * 16), ('prefix', _PTR),
                ('tx', _c.c_uint64), ('rx', _c.c_uint64), ('wins', _PTR), ('gateway', _PTR)]


class _SocketAddress(_c.Structure):
    _fields_ = [('data', _PTR), ('length', _c.c_int)]


class _Address(_c.Structure):
    _fields_ = [('length', _U32), ('flags', _U32), ('next', _PTR), ('address', _SocketAddress)]


class _Unicast(_Address):
    _fields_ = [('origin', _U32), ('suffix', _U32), ('dad', _U32),
                ('valid', _U32), ('preferred', _U32), ('lease', _U32), ('bits', _c.c_ubyte)]


class _Interface(_c.Structure):
    # MIB_IF_ROW2. Only the hardware flags and media type are needed.
    _fields_ = [('luid', _c.c_uint64), ('index', _U32), ('guid', _c.c_byte * 16),
                ('strings', _c.c_uint16 * (257 * 2)), ('size', _U32),
                ('physical', _c.c_byte * 64), ('mtu', _U32), ('kind', _U32),
                ('tunnel', _U32), ('medium', _U32), ('physical_medium', _U32),
                ('access', _U32), ('direction', _U32), ('flags', _c.c_ubyte),
                ('status', _U32 * 3), ('network', _c.c_byte * 16), ('connection', _U32),
                ('counters', _c.c_uint64 * 20)]


def _adapter_rows(buffer, get_media, issues):
    start, end = _c.addressof(buffer), _c.addressof(buffer) + _c.sizeof(buffer)

    def inside(ptr, length):
        return ptr and start <= ptr <= end - length

    def walk(cls, ptr):
        visited = set()
        while ptr and ptr not in visited and inside(ptr, _c.sizeof(cls)):
            visited.add(ptr)
            node = cls.from_buffer(buffer, ptr - start)
            if node.length < _c.sizeof(cls) or not inside(ptr, node.length):
                break
            yield node
            ptr = node.next

    def address(entry):
        p = entry.address.data
        if entry.address.length >= 16 and inside(p, 16):
            raw = _c.string_at(p, 8)
            if int.from_bytes(raw[:2], 'little') == socket.AF_INET:
                return socket.inet_ntoa(raw[4:8])

    def text(ptr):
        if not inside(ptr, 2):
            return ''
        raw = _c.string_at(ptr, min(end - ptr, 1024))
        return raw.decode('utf-16-le', 'ignore').split('\0', 1)[0]

    rows = []
    for card in walk(_Adapter, start):
        if not card.index or card.state != 1 or card.kind in (24, 131):
            issues.add(('ignore', card.index))
            continue
        desc, alias = text(card.description), text(card.friendly)
        bridge = bool(_BRIDGE_DESC.search(desc) or _BRIDGE_ALIAS.search(alias))
        if _SKIP.search(desc) or (bridge and _SKIP.search(alias)):
            issues.add(('ignore', card.index))
            continue
        if not desc and not bridge:
            continue
        wifi = False
        if not bridge:
            hardware, medium = get_media(card.index)
            wifi = card.kind == 71 or medium in (1, 9)
            if not wifi and card.kind in (6, 62, 69, 117):
                wifi = bool(_WLAN.search(desc))
            if not wifi and (card.kind not in (6, 62, 69, 117) or not hardware):
                issues.add(('virtual', card.index))
                continue
        issues.add('up')
        gateways = [ip for e in walk(_Address, card.gateway) if (ip := address(e))]
        for entry in walk(_Unicast, card.unicast):
            ip = address(entry)
            if not ip:
                continue
            if entry.dad != 4:  # IpDadStatePreferred
                issues.add('dad')
                issues.add(('dad', card.index, ip))
                continue
            rows.append(dict(ip=ip, bits=int(entry.bits), gw=gateways,
                             index=int(card.index), wifi=wifi, bridge=bridge))
    return rows


def _native(issues):
    api = _c.WinDLL('iphlpapi.dll', winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    query = api.GetAdaptersAddresses
    query.argtypes = [_U32, _U32, _PTR, _PTR, _c.POINTER(_U32)]
    query.restype = _U32
    interface = api.GetIfEntry2
    interface.argtypes = [_c.POINTER(_Interface)]
    interface.restype = _U32

    def media(index):
        row = _Interface(index=index)
        if interface(_c.byref(row)):
            return False, 0
        return bool(row.flags & 1), int(row.physical_medium)

    # Skip anycast, multicast and DNS. Include IPv4 gateways for wired adapters.
    size = _U32(15 * 1024)
    for attempt in range(3):
        if not 0 < size.value <= 16 * 1024 * 1024:
            break
        buf = _c.create_string_buffer(size.value)
        rc = query(socket.AF_INET, 0x8e, None, buf, _c.byref(size))
        if not rc:
            return _adapter_rows(buf, media, issues)
        if rc == 232:  # ERROR_NO_DATA
            return []
        if rc != 111:  # ERROR_BUFFER_OVERFLOW
            raise OSError(rc, 'GetAdaptersAddresses')
    raise OSError('IPv4 adapter table changed during refresh')


class _Choices(dict):
    reason = ''


def _shell_rows():
    exe = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    out = subprocess.run([str(exe), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', QUERY],
                         capture_output=True, check=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
    data = json.loads(out.stdout or b'[]')
    return data if isinstance(data, list) else [data]


# Fallback for machines where adapter enumeration returns no usable interface.
# Query the OS address table independently from driver type/status. A successful
# bind is required. No probe packet leaves the computer.
def _address_table():
    import struct
    api = _c.WinDLL('iphlpapi.dll', winmode=0x800)
    query = api.GetIpAddrTable
    query.argtypes = [_PTR, _c.POINTER(_U32), _c.c_int]
    query.restype = _U32
    size = _U32(16 * 1024)
    for _ in range(3):
        if not 4 <= size.value <= 4 * 1024**2:
            break
        raw = _c.create_string_buffer(size.value)
        rc = query(raw, _c.byref(size), False)
        if rc == 122:  # ERROR_INSUFFICIENT_BUFFER
            continue
        if rc:
            raise OSError(rc, 'GetIpAddrTable')
        count, = struct.unpack_from('<I', raw)
        row = struct.Struct('<4sI4sIIHH')  # MIB_IPADDRROW
        if 4 + count * row.size > len(raw):
            break
        result = []
        for i in range(count):
            host, index, mask, _, _, _, flags = row.unpack_from(raw, 4+i*row.size)
            if index and not flags & 0x48:  # Ignore deleted and disconnected addresses
                result.append((socket.inet_ntoa(host), socket.inet_ntoa(mask), index))
        return result
    raise OSError('IPv4 address table unavailable')


def _lan_host(text):
    try:
        ip = ipaddress.IPv4Address(text)
    except (ValueError, TypeError):
        return False
    return str(ip) == text and any(ip in net and ip not in (net.network_address,net.broadcast_address)
                                    for net in PRIVATE)


def _bind_local(ip):
    if not _lan_host(ip):
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind((ip, 0))
            return probe.getsockname()[0] == ip
    except OSError:
        return False


def _direct_subnet(ip, mask):
    try:
        subnet = ipaddress.IPv4Network((ip, mask), strict=False)
    except ValueError:
        return None
    if (any(subnet.subnet_of(p) for p in PRIVATE) and subnet.prefixlen <= 30
            and ipaddress.IPv4Address(ip) not in (subnet.network_address, subnet.broadcast_address)):
        return subnet


class _OnLink(NamedTuple):
    """Only used if Windows can bind a typed local address but cannot list its mask."""
    host: str

    def __contains__(self, peer):
        dest = str(peer)
        if not _lan_host(dest) or dest == self.host:
            return False
        try:
            query = _c.WinDLL('iphlpapi.dll', winmode=0x800).GetBestRoute
            query.argtypes = [_U32, _U32, _PTR]
            query.restype = _U32
            route = (_U32 * 14)()  # MIB_IPFORWARDROW
            addr = lambda s: int.from_bytes(socket.inet_aton(s), 'little')
            if query(addr(dest), addr(self.host), route) or route[5] != 3:
                return False  # never forward via a gateway
            mask = socket.inet_ntoa(route[1].to_bytes(4, 'little'))
            subnet = _direct_subnet(self.host, mask)
            return bool(subnet and peer in subnet and peer not in
                        (subnet.network_address, subnet.broadcast_address)
                        and addr(str(subnet.network_address)) == route[0])
        except (OSError, ValueError, AttributeError, _c.ArgumentError):
            return False


class LocalAddressError(ValueError):
    pass


def _verified_addresses(requested='', issues=None):
    manual = issues is None
    if manual and not _lan_host(requested):
        raise LocalAddressError()
    if issues is None:
        issues = set()
    try:
        entries = _address_table()
    except (OSError, ValueError, AttributeError, _c.ArgumentError):
        entries = []
    found = {}
    for ip, mask, index in entries:
        if not _lan_host(ip) or (manual and ip != requested):
            continue
        found.setdefault(ip, set()).add((mask, index))
    if manual and requested not in found:
        found[requested] = {(None, 0)}
    options = {}
    for ip, values in found.items():
        if len(values) != 1:
            issues.add('ambiguous')
            continue
        mask, index = next(iter(values))
        if (('ignore',index) in issues or ('dad',index,ip) in issues
                or ('virtual',index) in issues):
            continue
        net = _direct_subnet(ip, mask) if mask else _OnLink(ip)
        if net and _bind_local(ip):
            options[ip] = Network(net, True, False, False, 'Direct', index)
    if manual and not options:
        raise LocalAddressError()
    return options


def networks():
    issues = set()
    try:
        native = _native(issues)
    except (OSError, ValueError, AttributeError, _c.ArgumentError):
        native = []
        issues.add('native')
    try:
        shell = _shell_rows()
    except (OSError, ValueError, subprocess.SubprocessError, KeyError):
        shell = []
        issues.add('shell')
    # Prefer Windows' actual on-link prefix. Keep the existing provider as
    # fallback for missing interfaces and to identify trusted network profiles.
    rows = {(r['index'], r['ip']): r for r in native}
    for item in shell:
        if not isinstance(item, dict) or not isinstance(item.get('index'), int) or not isinstance(item.get('ip'), str):
            continue
        key = item['index'], item['ip']
        if ('ignore', key[0]) in issues or ('dad', *key) in issues:
            continue
        if key not in rows:
            rows[key] = item
        else:
            row = rows[key]
            row['profile'] = item.get('profile')
            if not row['gw']:
                row['gw'] = item.get('gw')
            if not 1 <= row['bits'] <= 32:
                row['bits'] = item.get('bits')
            if item.get('bridge') is True:
                row['bridge'] = True
            if item.get('wifi') is True:
                row['wifi'] = True
    result = _Choices(_networks(list(rows.values()), issues))
    if not result and not rows and 'ambiguous' not in issues:
        result.update(_verified_addresses(issues=issues))
    if not result:
        if 'ambiguous' in issues:
            result.reason = 'W3-06 · 多张网卡使用同一 IPv4 地址，请检查网络配置。'
        elif 'gateway' in issues:
            result.reason = 'W3-05 · 有线或网桥地址缺少同网段 IPv4 网关。可点「手填 IP」核对本机地址。'
        elif rows:
            result.reason = 'W3-04 · 未检测到有效的私有 IPv4 地址和子网掩码。'
        elif 'dad' in issues:
            result.reason = 'W3-03 · IPv4 地址尚未就绪或存在冲突，请稍后刷新。'
        elif 'up' in issues:
            result.reason = 'W3-02 · 已连接网卡，尚未分配 IPv4 地址。'
        elif 'native' in issues and 'shell' in issues:
            result.reason = 'W3-01 · Windows 无法查询 IPv4 网卡，请稍后刷新。'
        else:
            result.reason = 'W3-07 · 未自动识别网卡。点「手填 IP」输入电脑的 IPv4 地址。'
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
                    networkNote=getattr(self.interfaces,'reason',''),
                    options=[Network(*v).option(k) for k,v in self.interfaces.items()],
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
            manual = op == 'manual'
            previous = self.interfaces.get(arg)
            direct = op == 'open' and getattr(previous, 'profile', '') == 'Direct'
            if manual or direct:
                if self.listener:raise ValueError()
                choices = _verified_addresses(arg)
            else:
                choices = networks() if refresh else None
            with self.lock:
                if self.closed or (cancel and cancel.is_set()):raise ValueError()
                if refresh or manual:
                    if op == 'open' and (arg not in choices or self.interfaces.get(arg) != choices[arg]):
                        raise NetworkChanged()
                    self.interfaces=choices
                self.prune()
                if op in ('open', 'manual'):
                    if arg not in self.interfaces or self.listener:raise ValueError()
                    self.start(arg,self.interfaces[arg][0])
                    try:
                        self.new()
                    except Exception:
                        self.stop()
                        raise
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
