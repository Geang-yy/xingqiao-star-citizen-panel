"""Local WGC session. Enumerate window owners only, no game process handles."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import hashlib, secrets, subprocess, threading, time

# The dashboard can be throttled in the background, and a busy frame can
# briefly delay the next poll.  Explicit stop and process exit are immediate;
# this timeout only reclaims an orphaned capture helper.
IDLE_STOP_SECONDS=120

class Entry(C.Structure):
    _fields_=[('size',W.DWORD),('cnt',W.DWORD),('pid',W.DWORD),('heap',C.c_size_t),
              ('module',W.DWORD),('threads',W.DWORD),('parent',W.DWORD),
              ('priority',W.LONG),('flags',W.DWORD),('name',W.WCHAR*260)]

def processes():
    k=C.WinDLL('kernel32')
    k.CreateToolhelp32Snapshot.restype=W.HANDLE
    snap=k.CreateToolhelp32Snapshot(2,0)
    if not snap or snap==C.c_void_p(-1).value:return set()
    out=set()
    try:
        row=Entry();row.size=C.sizeof(row)
        snap=W.HANDLE(snap)
        more=k.Process32FirstW(snap,C.byref(row))
        while more:
            if row.name.casefold()=='starcitizen.exe':out.add(row.pid)
            more=k.Process32NextW(snap,C.byref(row))
    finally:k.CloseHandle(snap)
    return out

def windows():
    owners=processes()
    user=C.WinDLL('user32')
    found={}
    @C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def visit(hwnd,_):
        pid=W.DWORD()
        h=W.HWND(hwnd)
        user.GetWindowThreadProcessId(h,C.byref(pid))
        if pid.value not in owners or not user.IsWindowVisible(h):return True
        title=C.create_unicode_buffer(256)
        if user.GetWindowTextW(h,title,256) and title.value.strip().casefold()=='star citizen':
            box=W.RECT()
            user.GetClientRect(h,C.byref(box))
            label='Star Citizen  ·  PID '+str(pid.value)
            if user.IsIconic(h):label+='  ·  已最小化'
            else:label+='  ·  %d×%d'%(box.right,box.bottom)
            found[(hwnd,pid.value)]=label
        return True
    user.EnumWindows(visit,0)
    return found

class Capture:
    def __init__(self):
        self.lock=threading.Lock()
        self.hud_on=False
        self.selected=None
        self.packet=None
        self.samples={}
        self.serial=0
        self.proc=None
        self.token=''
        self.data=None
        self.fault=''
        self.last=0
        self.frame_at=0
    def start(self,selected):
        self.stop()
        if selected not in windows():raise ValueError('window unavailable')
        exe=Path(__file__).with_name('GameWindow.exe')
        if hashlib.sha256(exe.read_bytes()).hexdigest()!='1f45580c75c9b0c07acf3a0b0223dfa75c3991eaee8adf30655bec1f54f195ca':raise ValueError('capture helper changed')
        proc=subprocess.Popen([str(exe),*map(str,selected)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        key=secrets.token_hex(16)
        with self.lock:
            self.selected=selected
            self.proc=proc
            self.token=key
            self.last=time.monotonic()
            self.data=None
            self.frame_at=0
            self.fault=''
        threading.Thread(target=self._read,args=(proc,),daemon=True).start()
        threading.Thread(target=self._watch,args=(proc,),daemon=True).start()
        return key
    def _watch(self,proc):
        while proc.poll() is None:
            time.sleep(.5)
            with self.lock:
                if proc is not self.proc:return
                expired=time.monotonic()-self.last>IDLE_STOP_SECONDS
            if expired:
                self.stop(proc,'仪表连接中断，已停止随动')
                return
    def _read(self,proc):
        try:
            with proc.stdout as pipe:
                while True:
                    block=pipe.read(680*400)
                    if len(block)!=680*400:break
                    with self.lock:
                        if proc is not self.proc:return
                        self.data=block
                        self.frame_at=time.monotonic()
        finally:self.stop(proc,'游戏窗口已关闭或无法读取，请还原游戏或改用浏览器选窗')
    def enable_hud(self,on):
        with self.lock:
            self.hud_on=bool(on)
            self.packet=None
            self.samples.clear()

    def hud_packet(self):
        with self.lock:
            if not self.hud_on or not self.proc:return None,None
            p=self.packet
            return self.selected,p[2] if p and time.monotonic()-p[1]<.48 else None

    def update_hud(self,token,seq,data):
        with self.lock:
            if not self.proc or not secrets.compare_digest(token,self.token):return False
            t=self.samples.pop(seq,None)
            if t and self.hud_on and time.monotonic()-t<.44 and (not self.packet or seq>self.packet[0]):
                self.packet=(seq,t,data)
            return True

    def take(self,token,meta=None):
        with self.lock:
            if not self.proc or not secrets.compare_digest(self.token,token):return None
            self.last=time.monotonic()
            data=self.data if self.last-self.frame_at<.65 else None
            self.data=None
            if data and self.hud_on and meta is not None:
                self.serial+=1
                self.samples[self.serial]=self.frame_at
                self.samples.pop(self.serial-10,None)
                meta['X-Hud-Frame']=str(self.serial)
            return data or b''
    @staticmethod
    def _close(proc):
        try:proc.stdin.close()
        except OSError:pass
        try:proc.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait()
    def stop(self,expected=None,note=''):
        with self.lock:
            if expected is not None and self.proc is not expected:return
            proc=self.proc
            self.token=''
            self.data=None
            self.proc=None
            self.selected=None
            self.packet=None
            self.samples.clear()
            self.fault=note
        if proc:
            threading.Thread(target=self._close,args=(proc,),daemon=True).start()

