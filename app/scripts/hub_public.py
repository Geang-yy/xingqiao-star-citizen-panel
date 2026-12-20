"""Free distribution notice, voluntary support and release notifications."""
import hashlib
import json
import os
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path
import webbrowser
from connection_code import USER_DIR

REPO='Geang-yy/xingqiao-star-citizen-panel'
HOME='https://github.com/'+REPO
LATEST='https://api.github.com/repos/'+REPO+'/releases/latest'
BASE='v1.2.0'
QQ='344716567'
NOTICE=USER_DIR/'free-notice-v1'
CHECK=USER_DIR/'release-check-v1'
QR=Path(__file__).with_name('sponsor.jpg')
QR_SHA='2ee0088bf24dc796c4a1cb5bb9773f81a4bad5e7bafbae888c3ae78d714abcdd'
BG='#0b1622'
AQUA='#67e5cd'
TEXT='#edf6ff'
DIM='#adcadc'
FONT='Microsoft YaHei UI'

def save(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
    temp.write_text(text,encoding='utf8')
    os.replace(temp,path)

def setting():
    try:return NOTICE.read_text('utf8')
    except (OSError,UnicodeError):return ''

def fit_desktop(root):
    # Fit the design to the available desktop, including small high-DPI laptops.
    scale=float(root.tk.call('tk','scaling'))
    limit=min(root.winfo_screenwidth()/640, root.winfo_screenheight()/455)
    root.tk.call('tk','scaling',min(scale,limit))

def panel(root,title):
    w=tk.Toplevel(root,bg=BG,padx=24,pady=20)
    w.withdraw();w.title('星桥  /  '+title)
    if root.winfo_viewable():w.transient(root)
    w.resizable(False,False)
    return w

def present(w):
    w.update_idletasks()
    x=max(0,(w.winfo_screenwidth()-w.winfo_reqwidth())//2)
    y=max(0,(w.winfo_screenheight()-w.winfo_reqheight())//2-22)
    w.geometry(f'+{x}+{y}');w.deiconify();w.lift();w.grab_set();w.focus_force()

def line(w,text,color=TEXT,size=11,bold=False):
    tk.Label(w,text=text,bg=BG,fg=color,anchor='w',justify='left',wraplength=min(475,w.winfo_screenwidth()-96),
             font=(FONT,size,'bold' if bold else 'normal')).pack(fill='x',pady=(0,9))

def button(w,text,command,main=False):
    return tk.Button(w,text=text,command=command,relief='flat',borderwidth=0,padx=14,pady=8,cursor='hand2',
        bg=AQUA if main else '#203951',fg=BG if main else TEXT,activebackground='#a4f2e2',activeforeground=BG,
        font=(FONT,10,'bold' if main else 'normal'))

def confirm(root):
    if setting() in ('free-v1:auto','free-v1:manual'):return True
    win=panel(root,'首次使用须知')
    line(win,'星桥完全免费',AQUA,19,True)
    line(win,'所有功能均可免费使用，没有任何收费项目。',TEXT,12,True)
    line(win,'无需购买、激活或付费解锁。如果有人向你售卖星桥，请停止付款，保留交易记录并联系 QQ '+QQ+'。',DIM)
    line(win,'赞助完全自愿，仅用于维持后续开发。是否赞助都不影响任何功能。')
    auto=tk.BooleanVar(win,True)
    tk.Checkbutton(win,text='启动后检查 GitHub 新版本（每天最多一次）',variable=auto,
        font=(FONT,10),fg=DIM,bg=BG,selectcolor=BG,activebackground=BG,activeforeground=TEXT).pack(anchor='w',pady=(0,16))
    accepted=False
    def accept():
        nonlocal accepted
        try:save(NOTICE,'free-v1:auto' if auto.get() else 'free-v1:manual')
        except OSError:
            messagebox.showerror('星桥','无法保存确认记录，请检查用户目录的写入权限。',parent=win)
            return
        accepted=True
        win.destroy()
    row=tk.Frame(win,bg=BG);row.pack(fill='x')
    button(row,'退出',win.destroy).pack(side='left')
    button(row,'我已完全了解，星桥没有任何付费项目',accept,True).pack(side='right',padx=(12,0))
    win.bind('<Escape>',lambda e:win.destroy())
    present(win);root.wait_window(win)
    return accepted

def sponsor(root):
    from PIL import Image,ImageTk
    from io import BytesIO
    try:
        data=QR.read_bytes()
        if hashlib.sha256(data).hexdigest()!=QR_SHA:raise ValueError()
        image=Image.open(BytesIO(data))
        image.thumbnail((360,max(220,min(530,root.winfo_screenheight()-285))),Image.Resampling.LANCZOS)
    except (ValueError,OSError):
        messagebox.showerror('星桥','赞助图片缺失或校验失败。请从项目发布页重新获取完整版本。',parent=root)
        return
    win=panel(root,'自愿赞助')
    line(win,'支持星桥后续开发',AQUA,16,True)
    line(win,'星桥完全免费。赞助完全自愿，仅用于维持后续开发。',TEXT,10)
    line(win,'不赞助也能使用全部功能。请在支付宝中核对收款方。',DIM,10)
    win.update_idletasks()
    available=max(160,win.winfo_screenheight()-win.winfo_reqheight()-202)
    image.thumbnail((360,available),Image.Resampling.LANCZOS)
    win.photo=ImageTk.PhotoImage(image,master=win)
    tk.Label(win,image=win.photo,bg=BG,bd=0).pack(pady=(3,12))
    button(win,'关闭',win.destroy).pack(fill='x')
    win.bind('<Escape>',lambda e:win.destroy())
    present(win)

def version(tag):
    if not isinstance(tag,str) or not re.fullmatch(r'v?\d{1,5}\.\d{1,5}\.\d{1,5}',tag):raise ValueError('version')
    return tuple(map(int,tag.lstrip('v').split('.')))

def latest():
    import urllib.request
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    request=urllib.request.Request(LATEST,headers={'User-Agent':'XingQiao-Update','Accept':'application/vnd.github+json'})
    with urllib.request.build_opener(NoRedirect).open(request,timeout=6) as response:
        data=json.loads(response.read(131072))
    if data.get('draft') or data.get('prerelease'):raise ValueError('not stable')
    tag=data['tag_name']
    version(tag)
    return tag

class Footer:
    def __init__(self,root):
        self.root=root
        self.pending=False
        row=ttk.Frame(root);row.pack(side='bottom',fill='x',padx=12,pady=(2,10))
        self.msg=tk.StringVar(root,'星桥  ·  免费版')
        style=ttk.Style(root)
        style.configure('Foot.TButton',font=(FONT,-14),padding=(9,7),width=0)
        style.configure('Update.Foot.TButton',foreground=BG,background=AQUA)
        style.map('Update.Foot.TButton',background=[('active','#a4f2e2')])
        style.configure('Foot.TCheckbutton',font=(FONT,-14))
        self.copy=ttk.Button(row,style='Foot.TButton',text='联系 QQ  '+QQ+'  ·  复制',command=self.copy_qq)
        self.copy.pack(side='left')
        ttk.Button(row,style='Foot.TButton',text='自愿赞助',command=lambda:sponsor(root)).pack(side='right')
        ttk.Button(row,style='Foot.TButton',text='GitHub 项目',command=lambda:webbrowser.open(HOME)).pack(side='right',padx=6)
        self.check=ttk.Button(row,style='Foot.TButton',text='检查更新',command=self.manual)
        self.check.pack(side='right')
        self.auto=tk.BooleanVar(root,setting()=='free-v1:auto')
        ttk.Checkbutton(row,style='Foot.TCheckbutton',text='自动检查',variable=self.auto,command=self.toggle).pack(side='right',padx=6)
        ttk.Label(row,textvariable=self.msg,font=(FONT,-14),foreground=AQUA).pack(side='left',padx=8)
        root.after(2400,self.startup)
    def toggle(self):
        try:save(NOTICE,'free-v1:auto' if self.auto.get() else 'free-v1:manual')
        except OSError:
            self.auto.set(not self.auto.get());self.msg.set('设置未保存')
            return
        if self.auto.get():self.startup()
    def copy_qq(self):
        self.root.clipboard_clear();self.root.clipboard_append(QQ)
        self.copy.configure(text='已复制 QQ  '+QQ)
        self.root.after(1800,lambda:self.copy.configure(text='联系 QQ  '+QQ+'  ·  复制'))
    def startup(self):
        if not self.auto.get() or self.pending:return
        try:
            stamp,tag=CHECK.read_text('utf8').split('|')
            if 0<=time.time()-int(stamp)<86400:
                if tag:self.show(tag,False)
                return
        except (OSError,ValueError):pass
        self.run(False)
    def manual(self):self.run(True)
    def run(self,manual):
        if self.pending:return
        self.pending=True
        self.check.configure(state='disabled',text='正在检查')
        out=queue.Queue()
        def query():
            try:tag=latest()
            except Exception:tag=''
            out.put(tag)
        def finish():
            try:tag=out.get_nowait()
            except queue.Empty:
                self.root.after(180,finish);return
            self.pending=False
            self.check.configure(state='normal',text='检查更新')
            try:save(CHECK,str(int(time.time()))+'|'+tag)
            except OSError:pass
            self.show(tag,manual)
        threading.Thread(target=query,name='release-check',daemon=True).start()
        self.root.after(180,finish)
    def show(self,tag,manual):
        newer=bool(tag) and version(tag)>version(BASE)
        self.msg.set('有新版本 '+tag if newer else '公开版 '+tag if tag else '更新检查不可用')
        if newer:
            self.check.configure(text='查看新版',style='Update.Foot.TButton',command=lambda:webbrowser.open(HOME+'/releases'))
        if manual:
            note=('发现新版本 '+tag+'。' if newer else '暂未发现更新的正式版。' if tag else '暂时无法连接 GitHub，请稍后重试。')
            if messagebox.askyesno('星桥 · 检查更新',note+'\n当前版本为 '+BASE+'。打开 GitHub 发布页吗？',parent=self.root):
                webbrowser.open(HOME+'/releases')
