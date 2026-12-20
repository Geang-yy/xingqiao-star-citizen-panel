"""On-demand local Windows OCR. Only fixed landmark ids may leave this module."""
import base64, os, re, subprocess, threading, time
from pathlib import Path

# No screen access or paths supplied by the browser. BGRA pixels via stdin only.
_SCRIPT = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.DataWriter,Windows.Storage.Streams,ContentType=WindowsRuntime]
$as=([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
 $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
 $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation§1'
})[0].MakeGenericMethod([Windows.Media.Ocr.OcrResult])
$lang=[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Sort-Object {if($_.LanguageTag -like 'zh-Hans*'){0}elseif($_.LanguageTag -like 'en*'){1}else{2}} | Select-Object -First 1
$ocr=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
if(!$ocr){exit 2}
while($line=[Console]::ReadLine()){
 $writer=[Windows.Storage.Streams.DataWriter]::new()
 $bitmap=[Windows.Graphics.Imaging.SoftwareBitmap]::new([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,768,384,[Windows.Graphics.Imaging.BitmapAlphaMode]::Ignore)
 try {
  $writer.WriteBytes([Convert]::FromBase64String($line))
  [Windows.Graphics.Imaging.SoftwareBitmap].GetMethod("CopyFromBuffer").Invoke($bitmap,@($writer.DetachBuffer()))
  $job=$as.Invoke($null,@($ocr.RecognizeAsync($bitmap)))
  $result=$job.GetAwaiter().GetResult()
  $big=@()
  foreach($row in $result.Lines){
   $x0=768;$x1=0;$y0=384;$y1=0
   foreach($word in $row.Words){
    $r=$word.BoundingRect
    $x0=[Math]::Min([double]$x0,[double]$r.X);$x1=[Math]::Max([double]$x1,[double]($r.X+$r.Width))
    $y0=[Math]::Min([double]$y0,[double]$r.Y);$y1=[Math]::Max([double]$y1,[double]($r.Y+$r.Height))
   }
   if(($x1-$x0) -ge 175 -and ($y1-$y0) -ge 30 -and [Math]::Abs(($x0+$x1)/2-384) -lt 146 -and $y1 -lt 325){
    $big+=$row.Text
   }
  }
  $text=($big -join '|')+[char]10+$result.Text
  $big=$null;$row=$null;$word=$null;$result=$null
  [Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
 }finally{$bitmap.Dispose();$writer.Dispose();$text=$null;$job=$null;$line=$null}
}
""".replace('§',chr(96))

SIGNS = {'bay1':'BAY0?1(?![0-9])','bay2':'BAY0?2(?![0-9])','bay3':'BAY0?3(?![0-9])',
         'med':'MEDICALBAY|MEDBAY|INFIRMARY','capt':'CAPTAIN(S)?QUARTERS','mess':'MESSHALL',
         'bunk':'CREWQUARTERS|SLEEPINGQUARTERS','reactor':'ENGINEROOM|ENGINEERING',
         'pilot':'BRIDGE','rent':'TRAVELER(RENTALS)?|SHIPRENTALS','garage':'GARAGES',
         'eat':'WHAMMERS?','coffee':'ELLROYS','asop':'ASOP|FLEETMANAGER|VEHICLERETRIEVAL',
         'lift':'HANGARS','flight':'INTERSTELLARFLIGHTS|INTERNATIONALFLIGHTS','transit':'SKYWAY|SKYTRANSIT'}
def landmark(text):
    token=re.sub('[^A-Z0-9一-鿿]','',text.upper())
    chinese={'汉堡店':'eat','惠默汉堡':'eat','医疗舱':'med','医疗室':'med','舰长室':'capt','船员餐厅':'mess','船员宿舍':'bunk','轮机舱':'reactor',
             '舰桥':'pilot','载具租赁':'rent','车库电梯':'garage','载具管理':'asop','舰队管理':'asop','机库电梯':'lift',
             '一号泊位':'bay1','二号泊位':'bay2','三号泊位':'bay3'}
    hits={name for name,pattern in SIGNS.items() if re.search(pattern,token)}
    hits.update(v for k,v in chinese.items() if k in token)
    hits=list(hits)
    return hits[0] if len(hits)==1 else ''

def sign_result(data):
    prominent,_,text=data.partition('\n')
    mark=landmark(text)
    # Require the entire large, central line to be a store name. Small
    # direction markers and conflicting signs must never reset position.
    if mark=='eat' and any(re.fullmatch(r'WHAMMERS|汉堡店|惠默汉堡',re.sub(r"['’\\s]","",line.upper()))
                           for line in prominent.split('|')):
        return 'eat-close'
    return mark

class Reader:
    def __init__(self):
        self.guard=threading.Lock()
        self.process=None
        self.last=0
        self.idle=None
    def close(self):
        with self.guard:
            if self.idle:self.idle.cancel()
            if self.process:
                self.process.kill()
                self.process=None
    def scan(self,pixels):
        if len(pixels)!=768*384*4 or not self.guard.acquire(False):return ''
        try:
            if time.monotonic()-self.last<1:return ''
            self.last=time.monotonic()
            if self.process is None or self.process.poll() is not None:
                path=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
                self.process=subprocess.Popen([str(path),'-NoLogo','-NonInteractive','-NoProfile','-Command',_SCRIPT],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            p=self.process
            if self.idle:self.idle.cancel()
            self.idle=threading.Timer(20,self.close)
            self.idle.daemon=True
            self.idle.start()
            watchdog=threading.Timer(5,p.kill)
            watchdog.daemon=True
            watchdog.start()
            try:
                p.stdin.write(base64.b64encode(pixels)+b'\n')
                p.stdin.flush()
                line=p.stdout.readline(32768)
                if not line:return None
                return sign_result(base64.b64decode(line).decode('utf8'))
            finally:watchdog.cancel()
        except (OSError,ValueError,KeyError):return None
        finally:self.guard.release()
