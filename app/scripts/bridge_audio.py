"""Windows desktop speech, isolated stdio only. No downloaded code, no cloud calls."""
import json, os, queue, subprocess, threading, time
from pathlib import Path

# All variable data travels through JSON on stdin, never in the command source.
SCRIPT=r"""
$ErrorActionPreference='Stop'
$utf=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=$utf
$reader=[IO.StreamReader]::new([Console]::OpenStandardInput(),$utf)
function Emit($o){ [Console]::WriteLine((ConvertTo-Json -InputObject $o -Compress -Depth 3)) }
try {
    Add-Type -AssemblyName System.Speech
    $cfg=ConvertFrom-Json $reader.ReadLine()
    $tts=New-Object System.Speech.Synthesis.SpeechSynthesizer
    $voices=@($tts.GetInstalledVoices() | Where-Object {$_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh-*'} | ForEach-Object {$_.VoiceInfo.Name})
    $rec=[System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | Where-Object {$_.Culture.Name -eq 'zh-CN'} | Select-Object -First 1
    if($cfg.probe){ Emit @{voices=$voices;asr=[bool]$rec};exit }
    if($voices.Count -lt 1){Emit @{error='缺少 Windows 中文朗读语音'};exit}
    $name=$voices[0]
    if($voices -contains $cfg.voice){$name=$cfg.voice}
    $tts.SelectVoice($name)
    $tts.Volume=[int]$cfg.volume
    $tts.Rate=[int]$cfg.rate
    if($cfg.words.Count){
        if(!$rec){Emit @{error='缺少 Windows 简体中文语音识别'};exit}
        $engine=[System.Speech.Recognition.SpeechRecognitionEngine]::new($rec)
        $g=[System.Speech.Recognition.GrammarBuilder]::new()
        $g.Culture=$rec.Culture
        $choices=[System.Speech.Recognition.Choices]::new([string[]]$cfg.words)
        $g.Append($choices)
        $engine.LoadGrammar([System.Speech.Recognition.Grammar]::new($g))
        $engine.EndSilenceTimeout=[TimeSpan]::FromMilliseconds(230)
        $engine.EndSilenceTimeoutAmbiguous=[TimeSpan]::FromMilliseconds(420)
        $engine.BabbleTimeout=[TimeSpan]::FromSeconds(3)
    }
    if($cfg.check){
        foreach($line in $cfg.check){
            $s=[IO.MemoryStream]::new()
            $tts.SetOutputToWaveStream($s)
            $tts.Speak([string]$line)
            $tts.SetOutputToNull()
            $s.Position=0
            $engine.SetInputToWaveStream($s)
            $result=$engine.Recognize()
            Emit @{heard=$result.Text;score=$result.Confidence;size=$s.Length}
            $engine.SetInputToNull()
            $s.Dispose()
        }
        exit
    }
    $tts.SetOutputToDefaultAudioDevice()
    $next=$reader.ReadLineAsync()
    $open=$false
    $listen=$cfg.listen
    Emit @{ready=$name}
    while($true){
        if($next.IsCompleted){
            $line=$next.Result
            if($null -eq $line){break}
            $cmd=ConvertFrom-Json $line
            $next=$reader.ReadLineAsync()
            if($cmd.stop){break}
            if($null -ne $cmd.listen){$listen=$cmd.listen}
            if($open){$engine.SetInputToNull();$open=$false}
            if($cmd.say){
                if($cmd.preview){
                    $tts.Volume=[int]$cmd.preview.volume
                    $tts.Rate=[int]$cmd.preview.rate
                    $voice=$voices[0]
                    if($voices -contains $cmd.preview.voice){$voice=$cmd.preview.voice}
                    $tts.SelectVoice($voice)
                }
                $tts.Speak([string]$cmd.say)
                if($cmd.preview){
                    $tts.SelectVoice($name)
                    $tts.Volume=[int]$cfg.volume
                    $tts.Rate=[int]$cfg.rate
                }
                Start-Sleep -Milliseconds 180
                Emit @{done=$true}
            }
            continue
        }
        if(!$listen){Start-Sleep -Milliseconds 35;continue}
        if(!$open){$engine.SetInputToDefaultAudioDevice();$open=$true}
        $result=$engine.Recognize([TimeSpan]::FromMilliseconds(300))
        if($result -and $result.Text){Emit @{heard=$result.Text;score=$result.Confidence}}
    }
} catch { Emit @{error='语音引擎不可用，请检查中文语音包、默认音频设备及麦克风权限';detail=$_.Exception.GetType().Name;line=$_.InvocationInfo.ScriptLineNumber} }
finally {if($engine){$engine.Dispose()};if($tts){$tts.Dispose()}}
"""

def launch():
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    return subprocess.Popen([str(exe),'-NoProfile','-NonInteractive','-NoLogo','-Command',SCRIPT],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        cwd=exe.parent,creationflags=subprocess.CREATE_NO_WINDOW,text=True,encoding='utf8')

def probe(config):
    p=launch()
    try:
        data,_=p.communicate(json.dumps(config)+'\n',timeout=30)
        return [json.loads(x) for x in data.splitlines()]
    finally:
        if p.poll() is None:p.kill();p.wait()

class Audio:
    def __init__(self,config):
        self.events=queue.Queue(maxsize=24)
        self.proc=launch()
        self.send(**config)
        threading.Thread(target=self.read,daemon=True).start()
    def read(self):
        try:
            for line in self.proc.stdout:
                event=json.loads(line)
                self.events.put_nowait((time.monotonic(),event))
        except (ValueError,OSError,queue.Full):pass
        finally:
            try:self.events.put_nowait((time.monotonic(),{'error':'语音服务已停止'}))
            except queue.Full:pass
    def send(self,**data):
        self.proc.stdin.write(json.dumps(data)+'\n')
        self.proc.stdin.flush()
    def close(self):
        if self.proc.poll() is None:
            try:self.proc.terminate()
            except OSError:pass
        try:self.proc.stdin.close()
        except OSError:pass
        threading.Thread(target=self.proc.wait,daemon=True).start()
