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
import hub_style as ui

REPO='Geang-yy/xingqiao-star-citizen-panel'
HOME='https://github.com/'+REPO
LATEST='https://api.github.com/repos/'+REPO+'/releases/latest'
BASE='v2.6.0'
QQ='1141956528'
NOTICE=USER_DIR/'free-notice-v1'
CHECK=USER_DIR/'release-check-v1'
QR=Path(__file__).with_name('sponsor.jpg')
QR_SHA='2ee0088bf24dc796c4a1cb5bb9773f81a4bad5e7bafbae888c3ae78d714abcdd'
BG=ui.BG
DIM=ui.DIM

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

def panel(root,title,icon='mark'):
    ui.install(root)
    w=tk.Toplevel(root,bg=BG)
    w.withdraw()
    w.title('星桥 · '+title)
    if root.winfo_viewable():w.transient(root)
    w.area=ui.Scroll(w)
    w.area.outer.pack(fill='both',expand=True)
    inner=w.area.body
    pad=ui.px(w,22)
    w.body=body=tk.Frame(inner,bg=BG)
    body.pack(fill='x',padx=pad,pady=pad)
    brand=tk.Frame(body,bg=BG)
    brand.pack(fill='x',pady=(0,ui.px(w,18)))
    ui.label(brand,image=ui.icon(w,icon,28,ui.AMBER)).pack(side='left',padx=(0,10))
    ui.label(brand,'星桥   /   '+title,size=15,bold=True,color=ui.DIM).pack(side='left')
    ui.label(brand,BASE,size=13,color=ui.MUTED).pack(side='right')
    return w

def present(w,width,height):
    ui.place(w,w.master,width,height,minimum=(510,350))
    w.deiconify()
    w.lift()
    w.grab_set()
    w.focus_set()

def confirm(root):
    if setting() in ('free-v1:auto','free-v1:manual'):return True
    win=panel(root,'首次使用须知')
    body=win.body
    ui.label(body,'星桥完全免费',color=ui.AMBER,size=28,bold=True).pack(anchor='w')
    ui.flow(body,'所有功能均可免费使用，没有任何收费项目。',size=17,bold=True).pack(fill='x',pady=(4,16))
    box=ui.card(body,16)
    box.pack(fill='x')
    ui.flow(box.panel,'无需购买、激活或付费解锁。如果有人向你售卖星桥，请停止付款，保留交易记录，并加入 QQ 群 '+QQ+' 联系管理员。').pack(fill='x')
    ui.rule(box.panel).pack(fill='x',pady=12)
    ui.flow(box.panel,'赞助完全自愿，仅用于维持后续开发。是否赞助都不影响任何功能。',color=DIM).pack(fill='x')
    auto=tk.BooleanVar(win,True)
    ui.switch(body,auto,None,'启动后检查 GitHub 新版本，每天最多一次').pack(anchor='w',pady=(19,20))
    accepted=False
    def accept():
        nonlocal accepted
        try:save(NOTICE,'free-v1:auto' if auto.get() else 'free-v1:manual')
        except OSError:
            messagebox.showerror('星桥','无法保存确认记录，请检查用户目录的写入权限。',parent=win)
            return
        accepted=True
        win.destroy()
    row=tk.Frame(body,bg=BG)
    row.pack(fill='x')
    ui.btn(row,'退出',win.destroy).pack(side='left')
    ui.btn(row,'我已完全了解，星桥没有任何付费项目',accept,'Primary').pack(side='right')
    win.bind('<Escape>',lambda e:win.destroy())
    present(win,558,406)
    root.wait_window(win)
    return accepted

def sponsor(root):
    from PIL import Image,ImageTk
    from io import BytesIO
    try:
        data=QR.read_bytes()
        if hashlib.sha256(data).hexdigest()!=QR_SHA:raise ValueError()
        image=Image.open(BytesIO(data))
        image.thumbnail((ui.px(root,300),max(230,min(ui.px(root,438),root.winfo_screenheight()-ui.px(root,410)))),
                        Image.Resampling.LANCZOS)
    except (ValueError,OSError):
        messagebox.showerror('星桥','赞助图片缺失或校验失败。请从项目发布页重新获取完整版本。',parent=root)
        return
    win=panel(root,'自愿赞助','heart')
    body=win.body
    ui.label(body,'支持星桥后续开发',size=23,bold=True).pack(anchor='w')
    ui.flow(body,'星桥完全免费。赞助完全自愿，仅用于维持后续开发。').pack(fill='x',pady=(6,4))
    ui.flow(body,'不赞助也能使用全部功能。请在支付宝中核对收款方。',color=DIM).pack(fill='x')
    win.photo=ImageTk.PhotoImage(image,master=win)
    ui.label(body,image=win.photo).pack(pady=(14,16))
    ui.btn(body,'关闭',win.destroy).pack(fill='x')
    win.bind('<Escape>',lambda e:win.destroy())
    present(win,505,round(image.height/root._xq_scale)+306)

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
    def __init__(self,root,parent=None):
        self.root=root
        self.pending=False
        ui.install(root)
        self.box=box=tk.Frame(parent or root,bg=BG)
        box.pack(fill='x',pady=(0,ui.px(root,14)))
        ui.rule(box).pack(fill='x',pady=(0,ui.px(root,8)))
        self.left=left=tk.Frame(box,bg=BG)
        self.right=right=tk.Frame(box,bg=BG)
        self.msg=tk.StringVar(root,'免费版  '+BASE)
        ui.label(left,var=self.msg,size=13,color=ui.DIM).pack(side='left',padx=(0,ui.px(root,12)))
        self.check=ui.btn(left,'检查更新',self.manual,'Plain')
        self.check.pack(side='left',padx=(0,ui.px(root,12)))
        self.auto=tk.BooleanVar(root,setting()=='free-v1:auto')
        ui.switch(left,self.auto,self.toggle,'自动检查').pack(side='left')
        self.copy=ui.btn(right,'QQ群 '+QQ,self.copy_qq,'Plain','copy')
        self.copy.pack(side='left')
        ui.btn(right,'GitHub 项目',lambda:webbrowser.open(HOME),'Plain','external').pack(side='left',padx=4)
        ui.btn(right,'自愿赞助',lambda:sponsor(root),'Plain','heart').pack(side='left')
        self._mode=None
        box.bind('<Configure>',self.layout)
        root.after(2400,self.startup)

    def layout(self,event):
        horizontal=event.width>=ui.px(self.root,925)
        if horizontal==self._mode:return
        self._mode=horizontal
        self.left.pack_forget()
        self.right.pack_forget()
        # The top border remains full width when the groups sit side by side.
        self.left.pack(side='left' if horizontal else 'top',anchor='w')
        self.right.pack(side='right' if horizontal else 'top',anchor='w')

    def toggle(self):
        try:save(NOTICE,'free-v1:auto' if self.auto.get() else 'free-v1:manual')
        except OSError:
            self.auto.set(not self.auto.get());self.msg.set('设置未保存')
            return
        if self.auto.get():self.startup()
    def copy_qq(self):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(QQ)
        except tk.TclError:
            messagebox.showwarning('星桥','剪贴板暂时不可用，请手动复制 QQ 群号 '+QQ+'。',parent=self.root)
            return
        self.copy.configure(text='  已复制群号')
        self.root.after(1800,lambda:self.copy.configure(text='  QQ群 '+QQ))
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
        try:newer=bool(tag) and version(tag)>version(BASE)
        except ValueError:
            tag=''
            newer=False
        self.msg.set('有新版本 '+tag if newer else '免费版  '+BASE if tag else '更新检查不可用')
        if newer:
            self.check.configure(text='查看新版',style='Secondary.TButton',command=lambda:webbrowser.open(HOME+'/releases'))
        else:
            self.check.configure(text='检查更新',style='Plain.TButton',command=self.manual)
        if manual:
            note=('发现新版本 '+tag+'。' if newer else '暂未发现更新的正式版。' if tag else '暂时无法连接 GitHub，请稍后重试。')
            if messagebox.askyesno('星桥 · 检查更新',note+'\n当前版本为 '+BASE+'。打开 GitHub 发布页吗？',parent=self.root):
                webbrowser.open(HOME+'/releases')
