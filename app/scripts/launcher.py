import os,subprocess

def existing_bridge_pids():
    if os.name != 'nt':
        return []
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
          "Where-Object { $_.CommandLine -match 'scripts[\\\\/](bridge|bridge_multi)\\.py' } | "
          "Select-Object -ExpandProperty ProcessId")
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-Command', ps],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='ignore', timeout=8,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return [int(x) for x in (r.stdout or '').split() if x.strip().isdigit()]
    except Exception:
        return []


