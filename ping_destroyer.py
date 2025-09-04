# ping_destroyer.py
# Premium UI + stable startup + local logging (same folder)
# © 2025 Lon Technology

import os, sys, platform, subprocess, re, statistics, threading, time, socket, random, concurrent.futures, shlex, shutil, traceback
from typing import List, Optional, Tuple, Dict, Set

# ---------- log location: next to this .py (fallback: CWD) ----------
def _script_dir() -> str:
    try:
        base = os.path.dirname(os.path.abspath(__file__))
        return base or os.getcwd()
    except Exception:
        return os.getcwd()

SCRIPT_DIR = _script_dir()
LOG_DIR = SCRIPT_DIR  # write logs right next to this file
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "ping_destroyer.log")
ERR_FILE = os.path.join(LOG_DIR, "ping_destroyer_error.log")

def log(msg: str):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        print(msg, file=sys.stderr)

def log_exc(prefix: str, ex: Exception):
    tb = traceback.format_exc()
    log(f"{prefix}: {ex}\n{tb}")
    return tb

log(f"=== Ping Destroyer starting in {SCRIPT_DIR} ===")
log(f"Python {sys.version.split()[0]} | Platform: {platform.system()} {platform.release()}")

# ---------- deps ----------
try:
    import psutil
except Exception:
    msg = "Missing dependency 'psutil'. Install with: pip install psutil"
    log(msg); print(msg); raise

try:
    from PyQt5.QtCore import (
        Qt, QTimer, QObject, pyqtSignal, QSize, QPoint, QEasingCurve,
        QPropertyAnimation, QElapsedTimer, QFileInfo, QRect, QEvent, qInstallMessageHandler, QtMsgType
    )
    from PyQt5.QtGui import (
        QIcon, QFont, QPalette, QColor, QPainter, QPixmap, QPen,
        QFontMetrics, QCloseEvent, QImage, QPainterPath
    )
    from PyQt5.QtWidgets import (
        QApplication, QMainWindow, QWidget, QLabel, QVBoxLayout, QHBoxLayout,
        QFrame, QDialog, QGridLayout, QComboBox, QSpinBox, QCheckBox,
        QSystemTrayIcon, QMenu, QAction, QToolButton, QPlainTextEdit, QProgressBar,
        QTabWidget, QTextBrowser, QMessageBox, QPushButton, QLineEdit,
        QGraphicsOpacityEffect, QGraphicsDropShadowEffect, QFileIconProvider,
        QSizePolicy
    )
except Exception:
    msg = "Missing dependency 'PyQt5'. Install with: pip install PyQt5"
    log(msg); print(msg); raise

# ---------- capture ALL Qt warnings/errors to our log ----------
def _qt_msg_handler(mode, ctx, message):
    try:
        level = {QtMsgType.QtDebugMsg:"DEBUG", QtMsgType.QtInfoMsg:"INFO",
                 QtMsgType.QtWarningMsg:"WARN", QtMsgType.QtCriticalMsg:"CRIT",
                 QtMsgType.QtFatalMsg:"FATAL"}.get(mode, "QT")
        log(f"[Qt/{level}] {message}")
    except Exception:
        pass
qInstallMessageHandler(_qt_msg_handler)

# Global exception hook (logs + tries to show dialog)
def _excepthook(exc_type, exc, tb):
    txt = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(ERR_FILE, "w", encoding="utf-8") as f:
            f.write(txt)
    except Exception:
        pass
    log(f"[UNCAUGHT] {txt}")
    try:
        QMessageBox.critical(None, "Ping Destroyer - Crash", f"An error occurred.\n\nDetails written to:\n{ERR_FILE}")
    except Exception:
        pass
    print(txt, file=sys.stderr)
sys.excepthook = _excepthook

SAFE = "--safe" in sys.argv
NO_AUTODETECT = SAFE or ("--no-autodetect" in sys.argv)
NO_TRAY = SAFE or ("--no-tray" in sys.argv)

# ---------- helpers ----------
def _screen_dpr() -> float:
    try: return float(QApplication.primaryScreen().devicePixelRatio())
    except Exception: return 1.0

def create_app_icon(accent: str = "#31f36b") -> QIcon:
    def draw(size: int) -> QPixmap:
        pm = QPixmap(size, size); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing, True); p.setRenderHint(QPainter.TextAntialiasing, True)
        bg = QColor("#0e1013"); ac = QColor(accent)
        r = size*0.18; p.setPen(Qt.NoPen); p.setBrush(bg)
        p.drawRoundedRect(int(size*0.08),int(size*0.08),int(size*0.84),int(size*0.84), r, r)
        cx, cy = size*0.5, size*0.58; dot_r = max(2, int(round(size/14)))
        p.setBrush(ac); p.drawEllipse(int(round(cx-dot_r)), int(round(cy-dot_r)), dot_r*2, dot_r*2)
        pen = QPen(ac, max(1, int(round(size/26)))); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
        p.drawArc(int(cx-size*0.22), int(cy-size*0.22), int(size*0.44), int(size*0.44), 40*16, 100*16)
        p.drawArc(int(cx-size*0.33), int(cy-size*0.33), int(size*0.66), int(size*0.66), 35*16, 110*16)
        p.end(); return pm
    icon = QIcon(); [icon.addPixmap(draw(s)) for s in (16,20,24,32,48,64,128)]
    return icon

def make_logo_pixmap(px:int, accent:str="#31f36b") -> QPixmap:
    dpr = max(1.0, _screen_dpr())
    w = int(round(px*dpr)); h = w
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing, True); p.setRenderHint(QPainter.TextAntialiasing, True)
    bg = QColor("#0e1013"); ac = QColor(accent)
    r = px*0.18*dpr; x=int(round(px*0.08*dpr)); y=x; wh=int(round(px*0.84*dpr))
    p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(x,y,wh,wh, r, r)
    cx, cy = (px*0.5*dpr), (px*0.58*dpr); dr = max(2, int(round(px/14*dpr)))
    p.setBrush(ac); p.drawEllipse(int(round(cx-dr)), int(round(cy-dr)), dr*2, dr*2)
    penw = max(1, int(round(px/26*dpr))); pen = QPen(ac, penw); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
    def arc_rect(scale):
        side = int(round(px*scale*dpr)); return int(round(cx - side/2)), int(round(cy - side/2)), side, side
    p.drawArc(*arc_rect(0.44), 40*16, 100*16)
    p.drawArc(*arc_rect(0.66), 35*16, 110*16)
    p.end()
    pm = QPixmap.fromImage(img); pm.setDevicePixelRatio(dpr); return pm

def is_admin() -> bool:
    if platform.system()!="Windows": return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception: return False

def bump_process_priority_best_effort():
    try:
        if platform.system()=="Windows": psutil.Process(os.getpid()).nice(psutil.HIGH_PRIORITY_CLASS)
        else: os.nice(-5)
    except Exception: pass

def is_private_ip(ip: str) -> bool:
    try:
        b=list(map(int, ip.split(".")))
        return b[0]==10 or (b[0]==172 and 16<=b[1]<=31) or (b[0]==192 and b[1]==168) or ip.startswith("127.") or ip=="0.0.0.0"
    except Exception: return True

def get_default_gateway() -> Optional[str]:
    try:
        if platform.system()=="Windows":
            pwsh = shutil.which("powershell")
            if not pwsh: return None
            out=subprocess.run([pwsh,"-NoProfile","-Command",
                                "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).NextHop"],
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=3).stdout.strip()
            return out if re.match(r"\d+\.\d+\.\d+\.\d+", out) else None
        out=subprocess.run(["ip","route"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=3).stdout
        m=re.search(r"default\s+via\s+(\d+\.\d+\.\d+\.\d+)",out)
        if m: return m.group(1)
        out=subprocess.run(["route","-n","get","default"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=3).stdout
        m=re.search(r"gateway:\s+(\d+\.\d+\.\d+\.\d+)",out); return m.group(1) if m else None
    except Exception: return None

# ---------- Windows helpers (QoS / Power / TCP) ----------
class WindowsQoSEnhancer:
    def __init__(self, dscp: int = 46):
        self.policy_names: List[str]=[]
        self.dscp=dscp
        self._pwsh = shutil.which("powershell")
    def _run(self, cmd: str):
        if platform.system()!="Windows" or not self._pwsh: return
        try:
            subprocess.run([self._pwsh,"-NoProfile","-ExecutionPolicy","Bypass","-Command",cmd],
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=6)
        except Exception as e:
            log(f"QoS pwsh error: {e}")
    def apply_exe(self, exe_names: List[str]):
        if platform.system()!="Windows" or not is_admin() or not self._pwsh: return
        for n in [x.strip() for x in exe_names if x.strip()]:
            patt=f"*\\{n}"; pol=f"PingDestroyer_Exe_{n}"
            self._run(f"Try {{ New-NetQosPolicy -Name '{pol}' -AppPathNameMatchCondition '{patt}' -DSCPAction {self.dscp} -NetworkProfile All -PolicyStore ActiveStore -ErrorAction Stop }} Catch {{}}")
            self.policy_names.append(pol)
    def apply_ports(self, udp_ports: List[str], tcp_ports: List[str]):
        if platform.system()!="Windows" or not is_admin() or not self._pwsh: return
        def mk(pol, proto, rng):
            self._run(f"Try {{ New-NetQosPolicy -Name '{pol}' -IPProtocolMatchCondition {proto} -DestinationPortRange {rng} -DSCPAction {self.dscp} -NetworkProfile All -PolicyStore ActiveStore -ErrorAction Stop }} Catch {{}}")
            self.policy_names.append(pol)
        for r in [x.strip() for x in udp_ports if x.strip()]: mk(f"PingDestroyer_UDP_{r}","UDP",r)
        for r in [x.strip() for x in tcp_ports if x.strip()]: mk(f"PingDestroyer_TCP_{r}","TCP",r)
    def remove_all(self):
        if platform.system()!="Windows" or not self._pwsh: self.policy_names=[]; return
        for pol in self.policy_names:
            self._run(f"Try {{ Remove-NetQosPolicy -Name '{pol}' -Confirm:$false -PolicyStore ActiveStore -ErrorAction Stop }} Catch {{}}")
        self.policy_names=[]

class WindowsPowerPlan:
    def __init__(self): self._orig: Optional[str]=None
    def _run(self, args:list)->str:
        try: return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=3).stdout
        except Exception as e: log(f"powercfg error: {e}"); return ""
    def _active(self)->Optional[str]:
        m=re.search(r"GUID:\s*([0-9a-fA-F\-]{36})", self._run(["powercfg","/GETACTIVESCHEME"])); return m.group(1) if m else None
    def _set(self,guid:str): self._run(["powercfg","/SETACTIVE",guid])
    def boost_on(self):
        if platform.system()!="Windows" or not is_admin(): return
        try:
            self._orig=self._active()
            out=self._run(["powercfg","/L"])
            ultimate="e9a42b02-d5df-448d-aa00-03f14749eb61"; high="8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
            pick=ultimate if ultimate in out else (high if high in out else None)
            if pick: self._set(pick)
        except Exception as e: log(f"power plan boost_on: {e}")
    def restore(self):
        if platform.system()!="Windows" or not is_admin(): return
        try:
            if self._orig: self._set(self._orig)
        except Exception as e: log(f"power plan restore: {e}")

class WindowsTCPOptimizer:
    def __init__(self):
        self._snapshot=None
        self._pwsh = shutil.which("powershell")
    def _ps(self,cmd)->str:
        if not self._pwsh: return ""
        try:
            return subprocess.run([self._pwsh,"-NoProfile","-ExecutionPolicy","Bypass","-Command",cmd],
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=4).stdout
        except Exception as e:
            log(f"tcpopt error: {e}"); return ""
    def apply(self):
        if platform.system()!="Windows" or not is_admin() or not self._pwsh: return
        try:
            self._snapshot=self._ps("netsh int tcp show global")
            for c in [
                "netsh int tcp set global ecncapability=disabled",
                "netsh int tcp set global timestamps=disabled",
                "netsh int tcp set global rss=enabled",
                "netsh int tcp set global rsc=disabled",
                "netsh int tcp set global autotuninglevel=normal",
            ]: self._ps(c)
        except Exception as e: log(f"tcpopt apply: {e}")
    def restore(self):
        if platform.system()!="Windows" or not is_admin() or not self._snapshot or not self._pwsh: return
        try:
            self._ps("netsh int tcp set global rss=enabled")
            self._ps("netsh int tcp set global rsc=enabled")
            self._ps("netsh int tcp set global ecncapability=default")
            self._ps("netsh int tcp set global timestamps=default")
            self._ps("netsh int tcp set global autotuninglevel=normal")
        except Exception as e: log(f"tcpopt restore: {e}")

# ---------- Fast DNS manager (Windows) ----------
class FastDNSManager:
    """
    Temporarily set fast IPv4 DNS during Boost, then restore.
    - Uses PowerShell Set-DnsClientServerAddress (Windows only).
    - Requires Administrator rights to actually change DNS.
    - On failure or non-Windows, it becomes a no-op (but logs).
    """
    def __init__(self):
        self._pwsh = shutil.which("powershell")
        self._orig = None  # type: Optional[Dict[str, List[str]]]

    def _ps(self, cmd: str, timeout: int = 8) -> str:
        if platform.system() != "Windows" or not self._pwsh:
            return ""
        try:
            cp = subprocess.run(
                [self._pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout
            )
            if cp.returncode != 0:
                log(f"FastDNS PowerShell error rc={cp.returncode}: {cp.stdout.strip()}")
            return cp.stdout or ""
        except Exception as e:
            log(f"FastDNS PowerShell run failed: {e}")
            return ""

    def enable(self):
        if platform.system() != "Windows" or not is_admin():
            log("FastDNS: enable skipped (not Windows or not admin).")
            return
        if self._orig is not None:
            log("FastDNS: already enabled; skipping.")
            return
        out = self._ps(
            "Get-DnsClientServerAddress -AddressFamily IPv4 | "
            "Select-Object InterfaceAlias,ServerAddresses | ConvertTo-Json -Depth 3"
        )
        try:
            import json
            items = json.loads(out) if out.strip() else []
            if isinstance(items, dict):
                items = [items]
            self._orig = {
                i.get("InterfaceAlias", ""): (i.get("ServerAddresses") or [])
                for i in items if i and i.get("InterfaceAlias")
            }
            log(f"FastDNS: captured originals for {len(self._orig)} interface(s).")
        except Exception as e:
            self._orig = {}
            log(f"FastDNS: failed to parse DNS snapshot: {e}")
        for alias in list(self._orig.keys()):
            try:
                self._ps(f"Set-DnsClientServerAddress -InterfaceAlias '{alias}' "
                         f"-ServerAddresses 1.1.1.1,1.0.0.1")
                log(f"FastDNS: set Cloudflare DNS on '{alias}'.")
            except Exception as e:
                log(f"FastDNS: set DNS failed on '{alias}': {e}")

    def disable(self):
        if self._orig is None:
            log("FastDNS: nothing to restore.")
            return
        if platform.system() != "Windows" or not is_admin():
            log("FastDNS: restore skipped (not Windows or not admin).")
            self._orig = None
            return
        for alias, addr_list in self._orig.items():
            try:
                if addr_list:
                    joined = ",".join(addr_list)
                    self._ps(f"Set-DnsClientServerAddress -InterfaceAlias '{alias}' "
                             f"-ServerAddresses {joined}")
                    log(f"FastDNS: restored DNS on '{alias}' to {addr_list}.")
                else:
                    self._ps(f"Set-DnsClientServerAddress -InterfaceAlias '{alias}' -ResetServerAddresses")
                    log(f"FastDNS: reset DNS on '{alias}' to DHCP.")
            except Exception as e:
                log(f"FastDNS: restore failed on '{alias}': {e}")
        self._orig = None

# ---------- net helpers ----------
def candidate_local_ipv4() -> List[str]:
    ips=[]
    try:
        for name, addrs in psutil.net_if_addrs().items():
            stats=psutil.net_if_stats().get(name)
            if not stats or not stats.isup: continue
            for a in addrs:
                if getattr(a.family,"name",str(a.family)).startswith("AF_INET"):
                    if a.address and not a.address.startswith("127."): ips.append(a.address)
    except Exception: pass
    return ips

# ---------- error dialog ----------
class ErrorDialog(QDialog):
    def __init__(self, parent, title: str, text: str):
        super().__init__(parent)
        self.setWindowTitle(title); self.resize(560, 360)
        v=QVBoxLayout(self); v.setContentsMargins(12,12,12,12); v.setSpacing(8)
        lbl=QLabel("Details:"); v.addWidget(lbl)
        box=QPlainTextEdit(); box.setReadOnly(True); box.setPlainText(text); v.addWidget(box,1)
        row=QHBoxLayout(); row.addStretch(1); ok=QPushButton("Close"); row.addWidget(ok); v.addLayout(row)
        ok.clicked.connect(self.accept)
        self.setStyleSheet("""
            QDialog { background:#0b0d0f; color:#e6e9ef; }
            QLabel { color:#e6e9ef; }
            QPlainTextEdit { background:#101215; color:#e6e9ef; border:1px solid rgba(255,255,255,24); border-radius:8px; }
            QPushButton { background:#15181d; color:#e6e9ef; border:0; border-radius:10px; padding:8px 12px; }
            QPushButton:hover { outline:1px solid #31f36b; }
        """)

# ---------- monitor ----------
def proc_net_connections(p: psutil.Process, kind: str = "inet"):
    try: return p.net_connections(kind=kind)
    except AttributeError: return p.connections(kind=kind)

class PingMonitor(QObject):
    stats_updated = pyqtSignal(float,float,float,float)
    def __init__(self, host: str, sample_window: int=50, interval_ms: int=1000, parent=None):
        super().__init__(parent)
        self.host=host; self.sample_window=max(1,sample_window); self.interval_ms=interval_ms
        self.pings: List[Optional[float]]=[]; self.ping_payload_bytes=16; self.ping_timeout_ms=900; self.bind_ip: Optional[str]=None
        self.timer=QTimer(); self.timer.setInterval(self.interval_ms); self.timer.timeout.connect(self._on_timeout)
        self._pool=concurrent.futures.ThreadPoolExecutor(max_workers=1); self._busy=False
    def set_host(self, h:str): self.host=h; self.pings.clear(); self.stats_updated.emit(0.0,0.0,0.0,0.0)
    def set_sample_window(self,w:int): self.sample_window=max(1,w); self.pings=self.pings[-self.sample_window:]
    def set_interval_ms(self,ms:int): self.interval_ms=max(150,ms); self.timer.setInterval(self.interval_ms)
    def set_bind_ip(self,ip:Optional[str]): self.bind_ip=ip
    def start(self): 
        if not self.timer.isActive(): self.timer.start()
    def stop(self):
        if self.timer.isActive(): self.timer.stop()
    def _on_timeout(self):
        if self._busy: return
        self._busy=True
        def job():
            try:
                ms,ok=self._ping_once(self.host); val=ms if ok else None
                self.pings.append(val); self.pings=self.pings[-self.sample_window:]
                valid=[p for p in self.pings if p is not None]; loss=len([p for p in self.pings if p is None]); n=len(self.pings) or 1
                cur=val if val is not None else 0.0; avg=(sum(valid)/len(valid)) if valid else 0.0; jit=statistics.stdev(valid) if len(valid)>1 else 0.0
                self.stats_updated.emit(float(cur),float(avg),float(jit),float(loss/n))
            finally: self._busy=False
        self._pool.submit(job)
    def _ping_once(self, host:str)->Tuple[float,bool]:
        try:
            sysname=platform.system(); t=str(self.ping_timeout_ms)
            if sysname=="Windows":
                args=["ping","-n","1","-w",t,"-l",str(self.ping_payload_bytes)]
                if self.bind_ip: args+=["-S",self.bind_ip]
                args.append(host)
            else:
                W=max(1,int(round(self.ping_timeout_ms/1000.0)))
                args=["ping","-c","1","-W",str(W),"-s",str(self.ping_payload_bytes)]
                if self.bind_ip:
                    if sysname=="Linux":
                        iface=None
                        for name, addrs in psutil.net_if_addrs().items():
                            for a in addrs:
                                if getattr(a.family,"name",str(a.family)).startswith("AF_INET") and a.address==self.bind_ip:
                                    iface=name; break
                            if iface: break
                        if iface: args+=["-I",iface]
                    else: args+=["-S",self.bind_ip]
                args.append(host)
            out=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=2)
            if out.returncode!=0: return 0.0,False
            m=re.search(r"time[=<]\s*([0-9.]+)\s*ms?",out.stdout,re.IGNORECASE) or re.search(r"=([0-9.]+)ms",out.stdout,re.IGNORECASE)
            return (float(m.group(1)),True) if m else (0.0,False)
        except Exception as e:
            log(f"ping_once error: {e}"); return 0.0,False
    def test_hosts(self, hosts: List[str], count_per_host:int=4)->Dict[str,dict]:
        res: Dict[str,dict]={}; lock=threading.Lock()
        def worker(h:str):
            samples=[]
            for _ in range(count_per_host):
                ms,ok=self._ping_once(h); samples.append(ms if ok else None)
            valid=[v for v in samples if v is not None]; loss=len([v for v in samples if v is None])/(count_per_host or 1)
            med=statistics.median(valid) if valid else float("inf"); jit=statistics.pstdev(valid) if len(valid)>1 else (0.0 if valid else float("inf"))
            score=med + 0.5*jit + (loss*50.0)
            with lock: res[h]={"samples":samples,"median":float(med),"jitter":float(jit),"loss":float(loss),"score":float(score)}
        ts=[threading.Thread(target=worker,args=(h,),daemon=True) for h in hosts]; [t.start() for t in ts]; [t.join(timeout=6.0) for t in ts]
        for h in hosts:
            if h not in res: res[h]={"samples":[],"median":float("inf"),"jitter":float("inf"),"loss":1.0,"score":float("inf")}
        return res

# ---------- autodetect (games) ----------
KNOWN_GAME_NAMES={"valorant.exe","cs2.exe","csgo.exe","battle.net.exe","overwatch.exe",
"fortniteclient-win64-shipping.exe","rocketleague.exe","r5apex.exe","apex.exe",
"leagueclientux.exe","leagueclient.exe","dota2.exe","minecraft.exe",
"rainbowsix.exe","rainbowsix_vulkan.exe","cod.exe","mw3.exe","warzone.exe",
"escapefromtarkov.exe","pubg.exe","paladins.exe","smite.exe","fifa.exe",}
class GameAutoDetector(QObject):
    detected = pyqtSignal(str,int,list,list)
    def __init__(self, scan_seconds:int=3, parent=None):
        super().__init__(parent); self.scan_seconds=max(2,scan_seconds)
        self.timer=QTimer(self); self.timer.setInterval(self.scan_seconds*1000); self.timer.timeout.connect(self._scan)
        self.enabled=True; self._sticky_pid:Optional[int]=None; self._pool=concurrent.futures.ThreadPoolExecutor(max_workers=1); self._busy=False
    def start(self): 
        if not self.timer.isActive(): self.timer.start()
    def stop(self):
        if self.timer.isActive(): self.timer.stop()
    def set_enabled(self,on:bool): self.enabled=on
    def _score_process(self,p:psutil.Process):
        ip_count:Dict[str,int]={}; ports:Set[int]=set(); udp_hits=0; tcp_hits=0
        try:
            name=(p.name() or '').lower(); conns=proc_net_connections(p,kind='inet')
        except Exception:
            return 0.0, (name if 'name'in locals() else ''), {}, set()
        for c in conns:
            try:
                if not c.raddr: continue
                ip=c.raddr.ip if hasattr(c.raddr,"ip") else c.raddr[0]
                port=c.raddr.port if hasattr(c.raddr,"port") else c.raddr[1]
                if not ip or is_private_ip(ip): continue
                ip_count[ip]=ip_count.get(ip,0)+1; ports.add(int(port))
                if c.type==socket.SOCK_DGRAM: udp_hits+=1
                else:
                    if getattr(c,"status","")==psutil.CONN_ESTABLISHED: tcp_hits+=1
            except Exception: continue
        bonus=2.0 if name in KNOWN_GAME_NAMES else 0.0; sticky=1.5 if self._sticky_pid and self._sticky_pid==p.pid else 0.0
        score=udp_hits*3 + tcp_hits*1 + bonus + sticky
        return score,name,ip_count,ports
    def _scan(self):
        if not self.enabled or self._busy: return
        self._busy=True
        def work():
            try:
                cands=[]
                for p in psutil.process_iter(attrs=[],ad_value=None):
                    try: score,name,ip_count,ports=self._score_process(p)
                    except Exception: continue
                    if score<=0 or not ip_count: continue
                    cands.append((score,p,ip_count,ports,name))
                if not cands: return
                score,proc,ip_count,ports,name=max(cands,key=lambda x:x[0]); top_ips=[ip for ip,_ in sorted(ip_count.items(),key=lambda kv:kv[1],reverse=True)[:6]]
                if not top_ips: return
                self._sticky_pid=proc.pid; port_list=[f"{pt}-{pt}" for pt in sorted(list(ports))][:12]
                self.detected.emit(name,int(proc.pid),top_ips,port_list)
            finally: self._busy=False
        self._pool.submit(work)

# ---------- UI primitives ----------
def set_font_quality(w:QWidget):
    f=w.font(); f.setStyleStrategy(QFont.PreferAntialias); w.setFont(f)

def rasterize_icon(icon: QIcon, px: int) -> QPixmap:
    dpr = max(1.0, _screen_dpr())
    sz = int(round(px*dpr))
    pm = QPixmap(sz, sz); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing, True)
    icon.paint(p, 0, 0, sz, sz, Qt.AlignCenter)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm

def make_unknown_glyph(px:int, accent:str="#31f36b") -> QPixmap:
    dpr=max(1.0,_screen_dpr()); w=int(round(px*dpr)); h=w
    pm=QPixmap(w,h); pm.fill(Qt.transparent)
    p=QPainter(pm); p.setRenderHint(QPainter.Antialiasing,True)
    ac=QColor(accent)
    path=QPainterPath()
    path.moveTo(w*0.45, h*0.02)
    path.lineTo(w*0.25, h*0.60)
    path.lineTo(w*0.55, h*0.60)
    path.lineTo(w*0.36, h*0.98)
    path.lineTo(w*0.76, h*0.36)
    path.lineTo(w*0.46, h*0.36)
    path.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(ac)
    p.drawPath(path)
    p.end()
    pm.setDevicePixelRatio(dpr); return pm

class AppBadge(QFrame):
    def __init__(self, accent="#31f36b", parent=None):
        super().__init__(parent); self.setObjectName("AppBadge"); self._accent=accent
        self.setFixedSize(56,56)
        self._icon_label=QLabel(self); self._icon_label.setAlignment(Qt.AlignCenter); self._icon_label.setStyleSheet("background: transparent;")
        sh=QGraphicsDropShadowEffect(self); sh.setOffset(0,3); sh.setBlurRadius(14); sh.setColor(QColor(0,0,0,160)); self.setGraphicsEffect(sh)
        self.setStyleSheet("""
            QFrame#AppBadge {
                background: rgba(16,18,21,235);
                border: 1px solid rgba(255,255,255,22);
                border-radius: 12px;
            }
        """)
        self.set_unknown()
    def resizeEvent(self, e):
        self._icon_label.setGeometry(6,6,self.width()-12,self.height()-12); super().resizeEvent(e)
    def set_unknown(self):
        self._icon_label.setPixmap(make_unknown_glyph(28, self._accent))
    def set_icon(self, icon: QIcon):
        if icon is None or icon.isNull():
            return self.set_unknown()
        self._icon_label.setPixmap(rasterize_icon(icon, 28))
    def set_pixmap(self, pix: QPixmap):
        if not isinstance(pix, QPixmap) or pix.isNull():
            return self.set_unknown()
        self._icon_label.setPixmap(pix)

class MicroToast(QWidget):
    def __init__(self, parent, accent="#31f36b"):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True); self.hide()
        self.setStyleSheet("QWidget{background:rgba(20,22,26,220); color:#e6e9ef; border:0; border-radius:10px; padding:6px 12px;}")
        self.label = QLabel(" "); self.label.setWordWrap(True); self.label.setStyleSheet("background: transparent; font-size:12px;")
        lay = QHBoxLayout(self); lay.setContentsMargins(12, 8, 12, 8); lay.addWidget(self.label)
        self._fx = QGraphicsOpacityEffect(self); self.setGraphicsEffect(self._fx); self._fx.setOpacity(0.0)
        self._fade_in = QPropertyAnimation(self._fx, b"opacity", self); self._fade_in.setDuration(220); self._fade_in.setStartValue(0.0); self._fade_in.setEndValue(1.0); self._fade_in.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_out = QPropertyAnimation(self._fx, b"opacity", self); self._fade_out.setDuration(300); self._fade_out.setStartValue(1.0); self._fade_out.setEndValue(0.0); self._fade_out.setEasingCurve(QEasingCurve.InCubic)
        self._hold_timer = QTimer(self); self._hold_timer.setSingleShot(True)
        self._fade_in.finished.connect(lambda: self._hold_timer.start(1400))
        self._hold_timer.timeout.connect(lambda: self._fade_out.start())
        self._fade_out.finished.connect(self.hide)
    def resizeEvent(self, e):
        w = min(self.parent().width() - 40, 320); x = (self.parent().width() - w) // 2; y = self.parent().height() - 70
        self.setGeometry(x, y, w, 40); super().resizeEvent(e)
    def show_msg(self, text: str, ms: int = 1400):
        try: self._hold_timer.stop(); self._fade_in.stop(); self._fade_out.stop()
        except Exception: pass
        self.label.setText(text); self._fx.setOpacity(0.0); self.show(); self.raise_(); self._fade_in.start()

class TitleBar(QWidget):
    def __init__(self, parent, accent="#31f36b"):
        super().__init__(parent); self._p=parent
        self.setFixedHeight(36); self.setObjectName("TitleBar")
        root=QHBoxLayout(self); root.setContentsMargins(10,2,10,2); root.setSpacing(8)
        left=QWidget(); left_l=QHBoxLayout(left); left_l.setContentsMargins(0,2,0,0); left_l.setSpacing(8)
        self.icon=QLabel(); self.icon.setPixmap(make_logo_pixmap(16, accent)); self.icon.setStyleSheet("background: transparent;")
        self.title=QLabel("Ping Destroyer"); self.title.setObjectName("TitleText"); self.title.setStyleSheet("background: transparent;"); set_font_quality(self.title)
        left_l.addWidget(self.icon); left_l.addWidget(self.title); root.addWidget(left); root.addStretch(1)
        right=QWidget(); rv=QVBoxLayout(right); rv.setContentsMargins(0,0,0,0); rv.setSpacing(0)
        row=QWidget(); row_l=QHBoxLayout(row); row_l.setContentsMargins(0,0,0,0); row_l.setSpacing(6)
        self.btn_min=QToolButton(self); self.btn_min.setObjectName("WindowButton"); self.btn_min.setText("–"); self.btn_min.setToolTip("Minimize"); self.btn_min.setCursor(Qt.PointingHandCursor); self.btn_min.clicked.connect(parent.showMinimized)
        self.btn_close=QToolButton(self); self.btn_close.setObjectName("CloseButton"); self.btn_close.setText("×"); self.btn_close.setToolTip("Close"); self.btn_close.setCursor(Qt.PointingHandCursor); self.btn_close.clicked.connect(parent.close)
        row_l.addWidget(self.btn_min); row_l.addWidget(self.btn_close); rv.addWidget(row,0,Qt.AlignTop | Qt.AlignRight); root.addWidget(right,0,Qt.AlignRight)

class StatCard(QFrame):
    def __init__(self,title:str,unit:str="ms",accent="#31f36b",parent=None):
        super().__init__(parent); self.setObjectName("Card")
        self.title=QLabel(title); self.title.setObjectName("Title"); set_font_quality(self.title); self.title.setStyleSheet("background: transparent;")
        self.value=QLabel("0.0"); self.value.setObjectName("Value"); set_font_quality(self.value); self.value.setStyleSheet("background: transparent;")
        self.unit=QLabel(unit); self.unit.setObjectName("Unit"); set_font_quality(self.unit); self.unit.setStyleSheet("background: transparent;")
        fm = QFontMetrics(self.value.font())
        try: minw=fm.horizontalAdvance("888.8")
        except Exception: minw=fm.width("888.8")
        minh = int(fm.height() * 1.8)  # headroom so digits never clip
        self.value.setMinimumWidth(minw); self.value.setMinimumHeight(minh)
        v=QVBoxLayout(self); v.setContentsMargins(8,8,8,10); v.setSpacing(3)
        v.addWidget(self.title)
        row=QHBoxLayout(); row.setSpacing(6); row.addWidget(self.value,0,Qt.AlignVCenter); row.addWidget(self.unit,0,Qt.AlignBottom); row.addStretch(1); v.addLayout(row)
        self.setStyleSheet("""
        QFrame#Card { background: transparent; border: 0px; }
        QLabel#Title { color: #31f36b; font-size: 12px; letter-spacing: .2px; }
        QLabel#Value { font-size: 26px; font-weight: 700; color: #ffffff; padding-bottom: 2px; }
        QLabel#Unit  { color:#9aa3af; font-size: 12px; }
        """)

# ---------- blocking overlays (auto-sized) ----------
class BaseBlockingOverlay(QWidget):
    def __init__(self, parent, accent="#31f36b", title="Loading…", detail="Preparing…"):
        super().__init__(parent)
        self.accent = accent
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)

        # Card
        self.card = QFrame(self)
        self.card.setObjectName("OverlayCard")

        # Layout (exposed for Intro footer)
        self.layout = QVBoxLayout(self.card)
        self.layout.setContentsMargins(18, 16, 18, 16)
        self.layout.setSpacing(10)

        # Title
        self.title = QLabel(title)
        self.title.setWordWrap(True)
        self.title.setStyleSheet(
            "color:#ffffff; font-size:14px; font-weight:800; letter-spacing:.4px; background: transparent;"
        )
        glow = QGraphicsDropShadowEffect(self.title)
        glow.setOffset(0, 0); glow.setBlurRadius(18); glow.setColor(QColor(255, 255, 255, 90))
        self.title.setGraphicsEffect(glow)

        # Progress
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setMinimumHeight(16)
        self.bar.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        # Detail
        self.detail = QLabel(detail)
        self.detail.setWordWrap(True)
        self.detail.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.detail.setStyleSheet(
            "color:#9aa3af; font-size:11px; font-family:'Consolas','Cascadia Code','SF Mono',monospace; background: transparent;"
        )

        # Assemble
        self.layout.addWidget(self.title)
        self.layout.addWidget(self.bar)
        self.layout.addWidget(self.detail)

        self.card.setStyleSheet(f"""
            QFrame#OverlayCard {{
                background: rgba(16,18,21,255);
                border: 1px solid rgba(49,243,107,90);
                border-radius: 16px;
            }}
            QProgressBar {{
                background:#0f1115; border:0; border-radius: 10px; height: 16px;
            }}
            QProgressBar::chunk {{
                border-radius: 10px;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0   rgba(49,243,107,255),
                            stop:0.5 rgba(140,255,205,255),
                            stop:1   rgba(49,243,107,255));
            }}
        """)

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setOffset(0, 8); shadow.setBlurRadius(28); shadow.setColor(QColor(0, 0, 0, 180))
        self.card.setGraphicsEffect(shadow)

        # Animation & timing
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick)
        self._elapsed = QElapsedTimer()
        self._duration_ms = 2600
        self._target = 0
        self._stops = []
        self._msgs: List[str] = []

    def paintEvent(self, e):
        # Full scrim covers the whole window (prevents “peeking”)
        p = QPainter(self); p.fillRect(self.rect(), QColor("#101215")); p.end()

    def _resize_card(self):
        pw = max(320, self.parent().width())
        ph = max(220, self.parent().height())
        w = min(pw - 40, 520); w = max(340, w)
        self.card.setFixedWidth(w)
        self.card.adjustSize()
        hint_h = self.card.sizeHint().height()
        h = min(max(170, hint_h), ph - 40)
        x = (pw - w) // 2; y = (ph - h) // 2
        self.card.setGeometry(x, y, w, h)
        self.setGeometry(0, 0, pw, ph)

    def resizeEvent(self, e):
        self._resize_card()
        super().resizeEvent(e)

    def start(self, title: Optional[str] = None, msgs: Optional[List[str]] = None, duration_scale: float = 1.0):
        if title: self.title.setText(title)
        self._msgs = msgs[:] if msgs else ["> loading…"]
        self.detail.setText(self._msgs[0])

        base = random.randint(2300, 3000)
        self._duration_ms = int(base * max(0.5, min(duration_scale, 4.0)))

        self._stops = sorted({random.randint(18, 32), random.randint(45, 60), random.randint(72, 88)})

        self.bar.setValue(0); self._target = 0
        self._resize_card()
        self.show(); self.raise_(); self.activateWindow()
        self._elapsed.restart()
        self._timer.start(16)

        # Auto-complete near end of planned duration
        QTimer.singleShot(self._duration_ms + 120, self.complete)

    def set_step(self, text: str):
        self.detail.setText(text)
        self._resize_card()  # re-measure if text length changes a lot

    def _tick(self):
        t = min(1.0, self._elapsed.elapsed() / max(1.0, self._duration_ms))
        eased = 3 * t * t - 2 * t * t * t
        target = int(eased * 100)
        if any(abs(target - s) <= 1 for s in self._stops) and random.random() < 0.6:
            target = max(self._target, target - 1)
        if target > self._target:
            self._target = target
            self.bar.setValue(self._target)
            if self._msgs:
                if self._target >= 80 and len(self._msgs) >= 5: self.detail.setText(self._msgs[4])
                elif self._target >= 65 and len(self._msgs) >= 4: self.detail.setText(self._msgs[3])
                elif self._target >= 45 and len(self._msgs) >= 3: self.detail.setText(self._msgs[2])
                elif self._target >= 25 and len(self._msgs) >= 2: self.detail.setText(self._msgs[1])
        if self._target >= 100:
            self._timer.stop()

    def complete(self):
        def fill():
            v = self.bar.value()
            if v >= 100:
                self._timer.stop(); self.hide(); return
            self.bar.setValue(min(100, v + 2))
            QTimer.singleShot(10, fill)
        fill()

class IntroOverlay(BaseBlockingOverlay):
    def __init__(self, parent, accent="#31f36b"):
        super().__init__(parent, accent,
            title="WELCOME TO PING DESTROYER",
            detail="> initializing subsystems…")
        footer = QLabel("© 2025 Lon Technology")
        footer.setStyleSheet("color:#6b7280; font-size:11px; background: transparent;")
        self.layout.addWidget(footer, 0, Qt.AlignHCenter)

class BoostOverlay(BaseBlockingOverlay):
    pass

# ---------- Scrim ----------
class Scrim(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._fx = QGraphicsOpacityEffect(self); self.setGraphicsEffect(self._fx); self._fx.setOpacity(0.0)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self); self._anim.setDuration(160); self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.hide()
    def paintEvent(self, e):
        p=QPainter(self); p.fillRect(self.rect(), QColor(0,0,0,140)); p.end()
    def show_scrim(self):
        self.setGeometry(0,0,self.parent().width(),self.parent().height()); self.show(); self.raise_()
        self._anim.stop(); self._anim.setStartValue(0.0); self._anim.setEndValue(1.0); self._anim.start()
    def hide_scrim(self):
        self._anim.stop(); self.hide()

# ---------- Settings ----------
class ModernSettings(QDialog):
    def __init__(self, parent, state: dict, local_ips: List[str], accent="#31f36b"):
        super().__init__(parent)
        self.setModal(True)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setObjectName("ModernSettings")
        self.accent = accent
        self._dragging = False
        self._drag_offset = QPoint()
        self.resize(480, 420)

        self.card = QFrame(self); self.card.setObjectName("SettingsCard")
        self.card.setStyleSheet(f"""
            QFrame#SettingsCard {{
                background: #0b0d0f;
                border-radius: 12px;
            }}
            QLabel {{ color:#e6e9ef; background: transparent; }}
            QPlainTextEdit, QSpinBox, QComboBox, QLineEdit {{
                background:#121416; color:#e6e9ef; border:0; border-radius:10px; padding:6px 8px;
            }}
            QCheckBox {{ color:#e6e9ef; }}
            QPushButton {{ background:#15181d; color:#e6e9ef; border:0; border-radius:10px; padding:8px 12px; }}
            QPushButton:hover {{ outline:1px solid {accent}; }}
            QPushButton#Primary {{ background:{accent}; color:#0b0d0f; font-weight:600; }}
            QTabWidget::pane {{ border:0; }}
            QTabBar::tab {{ padding:6px 10px; background:#121416; border:0; margin-right:6px;
                            border-top-left-radius:8px; border-top-right-radius:8px; }}
            QTabBar::tab:selected {{ background:#161a1f; outline:1px solid {accent}; }}
        """)
        self.card.setGeometry(0, 0, self.width(), self.height())

        root = QVBoxLayout(self.card); root.setContentsMargins(12, 12, 12, 12); root.setSpacing(8)
        hdr = QHBoxLayout(); hdr.setSpacing(8)
        title = QLabel("Settings"); title.setStyleSheet("font-size:14px; font-weight:700;")
        hdr.addWidget(title); hdr.addStretch(1)
        btn_x = QToolButton(); btn_x.setText("×"); btn_x.setToolTip("Close"); btn_x.clicked.connect(self.reject)
        btn_x.setStyleSheet("QToolButton{background:#15181d; border-radius:8px; min-width:26px; min-height:22px;}")
        hdr.addWidget(btn_x)
        root.addLayout(hdr)

        self.tabs = QTabWidget(); root.addWidget(self.tabs)

        self._state = state

        # General
        g = QWidget(); gl = QGridLayout(g); gl.setContentsMargins(10,10,10,10); gl.setHorizontalSpacing(10); gl.setVerticalSpacing(8)
        self.f_enh = QCheckBox("Use extra tweaks when Boost is on"); self.f_enh.setChecked(state["enh_enabled"]); gl.addWidget(self.f_enh,0,0,1,2)
        gl.addWidget(QLabel("Re-check best server every (minutes)"),1,0); self.f_retest=QSpinBox(); self.f_retest.setRange(1,120); self.f_retest.setValue(state["retest"]); gl.addWidget(self.f_retest,1,1)
        gl.addWidget(QLabel("Only switch if (ms) faster"),2,0); self.f_switch=QSpinBox(); self.f_switch.setRange(1,100); self.f_switch.setValue(state["switch"]); gl.addWidget(self.f_switch,2,1)
        self.f_guard=QCheckBox("Auto-fix spikes and packet loss"); self.f_guard.setChecked(state["guard_on"]); gl.addWidget(self.f_guard,3,0,1,2)
        gl.addWidget(QLabel("Spike limit (jitter ms)"),4,0); self.f_gj=QSpinBox(); self.f_gj.setRange(1,100); self.f_gj.setValue(state["guard_ms"]); gl.addWidget(self.f_gj,4,1)
        gl.addWidget(QLabel("Loss limit (%)"),5,0); self.f_gloss=QSpinBox(); self.f_gloss.setRange(1,100); self.f_gloss.setValue(state["guard_loss"]); gl.addWidget(self.f_gloss,5,1)
        gl.addWidget(QLabel("Aggressiveness"),6,0); self.f_ag=QComboBox(); self.f_ag.addItems(["Balanced","Strong"]); self.f_ag.setCurrentText(state["aggressiveness"]); gl.addWidget(self.f_ag,6,1)
        self.tabs.addTab(g,"General")

        # Games
        gm = QWidget(); gml = QGridLayout(gm); gml.setContentsMargins(10,10,10,10); gml.setHorizontalSpacing(10); gml.setVerticalSpacing(8)
        self.f_auto=QCheckBox("Auto-detect my game and prioritize it"); self.f_auto.setChecked(state["auto_on"]); gml.addWidget(self.f_auto,0,0,1,2)
        gml.addWidget(QLabel("Check every (sec)"),1,0); self.f_auto_secs=QSpinBox(); self.f_auto_secs.setRange(2,30); self.f_auto_secs.setValue(state["auto_secs"]); gml.addWidget(self.f_auto_secs,1,1)
        gml.addWidget(QLabel("Game apps (one per line)"),2,0,1,2)
        self.f_exes=QPlainTextEdit(); self.f_exes.setPlaceholderText("valorant.exe\ncs2.exe\n…"); self.f_exes.setPlainText("\n".join(state["qos_exes"]))
        gml.addWidget(self.f_exes,3,0,1,2)
        self.tabs.addTab(gm,"Games")

        # Network
        nw = QWidget(); nwl = QGridLayout(nw); nwl.setContentsMargins(10,10,10,10); nwl.setHorizontalSpacing(10); nwl.setVerticalSpacing(8)
        self.f_auto_iface=QCheckBox("Auto-select best local path (interface/IP)"); self.f_auto_iface.setChecked(state["auto_iface"]); nwl.addWidget(self.f_auto_iface,0,0,1,2)
        self.f_fastdns=QCheckBox("Fast DNS while Boost (Cloudflare)"); self.f_fastdns.setChecked(state["fast_dns"]); nwl.addWidget(self.f_fastdns,1,0,1,2)
        nwl.addWidget(QLabel("Use this local IP (optional)"),2,0); self.f_bind = QComboBox(); self.f_bind.addItems(["(Auto)"]); nwl.addWidget(self.f_bind,2,1)
        nwl.addWidget(QLabel("UDP ports to prioritize"),3,0); self.f_udp=QPlainTextEdit(); self.f_udp.setPlainText("\n".join(state["udp_ports"])); nwl.addWidget(self.f_udp,4,0)
        nwl.addWidget(QLabel("TCP ports to prioritize"),3,1); self.f_tcp=QPlainTextEdit(); self.f_tcp.setPlainText("\n".join(state["tcp_ports"])); nwl.addWidget(self.f_tcp,4,1)
        tip=QTextBrowser(); tip.setOpenExternalLinks(True); tip.setStyleSheet("background:#0f1115; border:0; border-radius:10px;")
        tip.setHtml("<div style='color:#9aa3af; font-size:12px'>Leave ports empty if you want; auto-detect helps while Boost is ON.</div>")
        nwl.addWidget(tip,5,0,1,2)
        self.tabs.addTab(nw,"Network")

        # Advanced
        adv=QWidget(); avl=QGridLayout(adv); avl.setContentsMargins(10,10,10,10); avl.setHorizontalSpacing(10); avl.setVerticalSpacing(8)
        self.f_power=QCheckBox("Use High Performance power plan on Boost (Windows, admin)"); self.f_power.setChecked(state["power_on"]); avl.addWidget(self.f_power,0,0,1,2)
        self.f_tcpopt=QCheckBox("Apply safe TCP tweaks on Boost (Windows, admin)"); self.f_tcpopt.setChecked(state["tcp_on"]); avl.addWidget(self.f_tcpopt,1,0,1,2)
        acc_cmd_label=QLabel("Also launch external accelerator (optional)"); acc_cmd_label.setStyleSheet("color:#9aa3af; font-size:11px;")
        self.f_accel=QLineEdit(); self.f_accel.setPlaceholderText(r"C:\Program Files\ExitLag\ExitLag.exe"); self.f_accel.setText(state["accel_cmd"])
        avl.addWidget(acc_cmd_label,2,0); avl.addWidget(self.f_accel,2,1)
        self.tabs.addTab(adv,"Advanced")

        row = QHBoxLayout(); row.addStretch(1)
        cancel=QPushButton("Cancel"); ok=QPushButton("Save"); ok.setObjectName("Primary")
        row.addWidget(cancel); row.addWidget(ok); root.addLayout(row)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._commit_and_close)

        self._fx = QGraphicsOpacityEffect(self); self.setGraphicsEffect(self._fx); self._fx.setOpacity(0.0)
        self._anim_op = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim_pos = QPropertyAnimation(self, b"geometry", self)

        self._state = state
        self._pending_ips = local_ips

    def mousePressEvent(self, e):
        if e.button()==Qt.LeftButton and not self._is_interactive(self.childAt(e.pos())):
            self._dragging = True
            self._drag_offset = e.globalPos() - self.frameGeometry().topLeft()
            e.accept()
        else:
            super().mousePressEvent(e)
    def mouseMoveEvent(self, e):
        if self._dragging and (e.buttons() & Qt.LeftButton):
            self.move(e.globalPos() - self._drag_offset); e.accept()
        else:
            super().mouseMoveEvent(e)
    def mouseReleaseEvent(self, e):
        self._dragging = False
        super().mouseReleaseEvent(e)
    def _is_interactive(self, w: QWidget) -> bool:
        INTERACTIVE=(QToolButton, QPushButton, QComboBox, QSpinBox, QLineEdit, QPlainTextEdit, QProgressBar, QTabWidget, QCheckBox)
        cur=w
        while cur is not None and isinstance(cur, QWidget):
            if isinstance(cur, INTERACTIVE): return True
            cur=cur.parent()
        return False

    def showEvent(self, e):
        super().showEvent(e)
        g = self.geometry()
        start = QRect(g.x(), g.y()+18, g.width(), g.height())
        self._anim_pos.stop(); self._anim_op.stop()
        self._anim_pos.setDuration(160); self._anim_pos.setStartValue(start); self._anim_pos.setEndValue(g); self._anim_pos.setEasingCurve(QEasingCurve.OutCubic)
        self._anim_op.setDuration(180); self._anim_op.setStartValue(0.0); self._anim_op.setEndValue(1.0); self._anim_op.setEasingCurve(QEasingCurve.OutCubic)
        self._anim_pos.start(); self._anim_op.start()
        self._fill_local_ips_fast()

    def _fill_local_ips_fast(self):
        self.f_bind.clear(); self.f_bind.addItem("(Auto)")
        ips = self._pending_ips or []
        if self._state.get("bind_ip") and self._state["bind_ip"] in ips:
            idx = 1 + ips.index(self._state["bind_ip"])
        else:
            idx = 0
        self.f_bind.addItems(ips); self.f_bind.setCurrentIndex(idx)

    def _commit_and_close(self):
        s=self._state
        s["enh_enabled"]=self.f_enh.isChecked(); s["retest"]=self.f_retest.value(); s["switch"]=self.f_switch.value()
        s["guard_on"]=self.f_guard.isChecked(); s["guard_ms"]=self.f_gj.value(); s["guard_loss"]=self.f_gloss.value()
        s["aggressiveness"]=self.f_ag.currentText()
        s["auto_on"]=self.f_auto.isChecked(); s["auto_secs"]=self.f_auto_secs.value()
        s["auto_iface"]=self.f_auto_iface.isChecked(); s["fast_dns"]=self.f_fastdns.isChecked()
        s["bind_ip"]=None if self.f_bind.currentText()=="(Auto)" else self.f_bind.currentText()
        s["qos_exes"]=[x.strip() for x in self.f_exes.toPlainText().splitlines() if x.strip()]
        s["udp_ports"]=[x.strip() for x in self.f_udp.toPlainText().splitlines() if x.strip()]
        s["tcp_ports"]=[x.strip() for x in self.f_tcp.toPlainText().splitlines() if x.strip()]
        s["power_on"]=self.f_power.isChecked(); s["tcp_on"]=self.f_tcpopt.isChecked(); s["accel_cmd"]=self.f_accel.text().strip()
        self.accept()

# ---------- drag filter ----------
class DragAnywhereFilter(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.drag=False; self.native=False; self.offset=QPoint(); self._last=0.0
    def eventFilter(self, obj, e):
        try:
            if not getattr(self.w, '_drag_filter_enabled', True): return False
            if not isinstance(obj, QWidget): return False
            if obj.window() is not self.w: return False
            if self.w.is_overlay_blocking(): return False
            if e.type()==QEvent.MouseButtonPress and e.button()==Qt.LeftButton:
                if self.w._is_interactive_widget(obj): return False
                self.drag=True
                if platform.system()=="Windows":
                    self.native=True; self.w._start_native_drag(); return True
                else:
                    self.native=False; self.offset = e.globalPos()-self.w.frameGeometry().topLeft(); return True
            elif e.type()==QEvent.MouseMove and self.drag and not self.native:
                now=time.time()
                if now-self._last<0.016: return True
                self._last=now
                self.w.move(e.globalPos()-self.offset); return True
            elif e.type()==QEvent.MouseButtonRelease and self.drag:
                self.drag=False; self.native=False; return True
        except Exception as ex:
            log(f"drag filter error: {ex}")
        return False

# ---------- Main Window ----------
class PingDestroyerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.accent="#31f36b"
        # state
        self.enh_enabled=True; self.enh_retest_mins=5; self.enh_switch_thresh_ms=5
        self.latency_guard_on=True; self.latency_guard_ms=12; self.latency_guard_loss=10
        self.auto_detect_on=not NO_AUTODETECT; self.auto_detect_secs=3
        self.auto_iface_on=True; self.fast_dns_on=False; self.aggressiveness="Balanced"
        self.enh_bind_ip: Optional[str]=None; self.enh_qos_exes: List[str]=[]; self.enh_udp_ports: List[str]=[]; self.enh_tcp_ports: List[str]=[]
        self.power_on=True; self.tcpopt_on=False; self.accel_cmd=""

        self.regions={"Americas":["8.8.8.8","1.1.1.1","1.0.0.1"],"Europe":["9.9.9.9","8.8.4.4","208.67.222.222"],"Asia":["8.8.4.4","1.0.0.1","208.67.220.220"]}
        self.current_region="Americas"

        self.monitor=PingMonitor(self.regions[self.current_region][0], sample_window=50, interval_ms=1000)
        self.monitor.stats_updated.connect(self._on_stats_signal)
        self.qos=WindowsQoSEnhancer(dscp=46); self.power=WindowsPowerPlan(); self.tcpopt=WindowsTCPOptimizer(); self.fastdns=FastDNSManager()
        self.detector=GameAutoDetector(scan_seconds=self.auto_detect_secs); self.detector.detected.connect(self._on_game_detected)

        self._work_pool=concurrent.futures.ThreadPoolExecutor(max_workers=6)
        self._guard_busy=False
        self.app_icon=create_app_icon(self.accent); self.setWindowIcon(self.app_icon)
        self._icon_cache: Dict[str, QIcon] = {}
        self._file_icon_provider = QFileIconProvider()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window); self.setAttribute(Qt.WA_StyledBackground, True)

        self._init_ui()

        self.intro = IntroOverlay(self.shell, self.accent); self.intro.hide()
        self.loader = BoostOverlay(self.shell, self.accent); self.loader.hide()
        self.toast=MicroToast(self.shell, self.accent)
        self.scrim = Scrim(self.shell)

        self._drag_filter_enabled = True
        self._drag_filter = DragAnywhereFilter(self)
        QApplication.instance().installEventFilter(self._drag_filter)

        self._init_tray()
        self.retest_timer=QTimer(self); self.retest_timer.timeout.connect(self._maybe_reselect_host)
        self.guard_timer=QTimer(self); self.guard_timer.timeout.connect(self._latency_guard_tick); self.guard_timer.start(2000)
        self._pending_stats=None; self.ui_refresh=QTimer(self); self.ui_refresh.timeout.connect(self._apply_stats_if_any); self.ui_refresh.start(140)

        self._op_token = None

        bump_process_priority_best_effort()
        self.monitor.start()
        if self.auto_detect_on:
            try: self.detector.start()
            except Exception as e: log(f"autodetect start failed: {e}")

        # Intro overlay (~1.7×) – auto-completes via overlay timer
        QTimer.singleShot(0, lambda: self.intro.start(
            title="WELCOME TO PING DESTROYER",
            msgs=[
                "> initializing subsystems…",
                "> calibrating latency sensors…",
                "> optimizing local path…",
                "> loading QoS profiles…",
                "> ready."
            ],
            duration_scale=1.7
        ))

    # UI build
    def _init_ui(self):
        self.setFixedSize(QSize(400, 276))
        container=QWidget(); outer=QVBoxLayout(container); outer.setContentsMargins(10,10,10,10); outer.setSpacing(6)
        self.shell=QFrame(); self.shell.setObjectName("Shell"); shell=QVBoxLayout(self.shell); shell.setContentsMargins(10,10,10,10); shell.setSpacing(6)
        self.titlebar=TitleBar(self, accent=self.accent); shell.addWidget(self.titlebar)

        content=QWidget(); main=QVBoxLayout(content); main.setContentsMargins(8,2,8,6); main.setSpacing(6)
        row=QHBoxLayout(); row.setSpacing(10)
        self.card_current=StatCard("Current Ping",accent=self.accent)
        self.card_avg=StatCard("Average Ping",accent=self.accent)
        row.addWidget(self.card_current); row.addWidget(self.card_avg); main.addLayout(row)

        self.status_pill=QLabel("Boost: OFF")
        self.status_pill.setStyleSheet(f"color:#0b0d0f; background:#7f8c8d; border-radius:10px; padding:4px 10px; font-size:11px;")
        subrow=QHBoxLayout(); subrow.addWidget(self.status_pill); subrow.addStretch(1)
        main.addLayout(subrow)

        self.attach_label=QLabel("Attached: —"); self.attach_label.setStyleSheet("color:#9aa3af; font-size:11px; background: transparent;"); set_font_quality(self.attach_label)
        attach_row=QHBoxLayout(); attach_row.setSpacing(8)
        self.app_badge=AppBadge(accent=self.accent)
        attach_row.addWidget(self.app_badge, 0, Qt.AlignLeft)
        attach_row.addWidget(self.attach_label, 1, Qt.AlignVCenter)
        attach_row.addStretch(1)
        main.addLayout(attach_row)

        controls=QHBoxLayout(); controls.addStretch(1)
        self.boost_btn=QToolButton(); self.boost_btn.setObjectName("Capsule"); self.boost_btn.setText("Boost"); self.boost_btn.setCheckable(True)
        self.boost_btn.setCursor(Qt.PointingHandCursor); self.boost_btn.clicked.connect(self._on_click_boost)
        self.settings_btn=QToolButton(); self.settings_btn.setObjectName("Capsule"); self.settings_btn.setText("Settings")
        self.settings_btn.setCursor(Qt.PointingHandCursor); self.settings_btn.clicked.connect(self._on_click_settings)
        controls.addWidget(self.boost_btn); controls.addWidget(self.settings_btn); main.addLayout(controls)

        shell.addWidget(content); outer.addWidget(self.shell); self.setCentralWidget(container); self._apply_theme()

    def _apply_theme(self):
        BG="#0b0d0f"; TEXT="#e6e9ef"; ACC=self.accent
        pal=self.palette(); pal.setColor(QPalette.Window,QColor(BG)); pal.setColor(QPalette.Base,QColor(BG)); pal.setColor(QPalette.Text,QColor(TEXT)); pal.setColor(QPalette.WindowText,QColor(TEXT)); self.setPalette(pal)
        self.setStyleSheet(f"""
        QWidget {{ background:{BG}; color:{TEXT}; font-family:'Segoe UI','Segoe UI Variable','SF Pro Text','Noto Sans',sans-serif; }}
        QFrame#Shell {{ background: transparent; border:0; border-radius:14px; }}
        QWidget#TitleBar {{ background: transparent; }}
        QLabel#TitleText {{ color:{TEXT}; font-size:13px; font-weight:600; letter-spacing:.2px; }}
        QToolButton#WindowButton, QToolButton#CloseButton {{
            min-width:28px; max-width:28px; min-height:22px; max-height:22px; border-radius:8px; border:0; padding:0 0 1px 0; 
            font-size:16px; color:{TEXT}; background:#15181d;
        }}
        QToolButton#WindowButton:hover {{ outline:1px solid rgba(255,255,255,30); }}
        QToolButton#CloseButton:hover {{ outline:1px solid #ff5656; background:#1e1414; color:#ff8282; }}
        QFrame#Card {{ border-radius:12px; }}
        QLabel#Title {{ color:{ACC}; font-size:12px; letter-spacing:.2px; }}
        QLabel#Value {{ font-size:26px; font-weight:700; color:#ffffff; padding-bottom: 2px; }}
        QLabel#Unit  {{ color:#9aa3af; font-size:12px; }}
        QToolButton#Capsule {{
            background:#15181d; color:{TEXT}; border:0; border-radius:14px; padding:7px 14px; font-size:12px;
        }}
        QToolButton#Capsule:hover {{ outline:1px solid {ACC}; }}
        QToolButton#Capsule:pressed {{ padding-top:8px; padding-bottom:6px; }}
        QToolButton#Capsule:checked {{ background:{ACC}; color:#0b0d0f; font-weight:700; }}
        QToolButton#Capsule[danger="true"] {{
            background:#ff4d4f; color:#0b0d0f; font-weight:700;
        }}
        QToolButton#Capsule[danger="true"]:hover {{ outline:1px solid #ff7a7a; }}
        QToolButton#Capsule[danger="true"]:pressed {{ padding-top:8px; padding-bottom:6px; }}
        """)

    def _on_click_settings(self): self.toast.show_msg("Opening Settings…"); self.show_settings()
    def _on_click_boost(self): self.toast.show_msg("Toggling Boost…"); self.toggle_boost()

    def _run_bg(self, fn, on_done, kind:str):
        token = object()
        self._op_token = token
        fut = self._work_pool.submit(lambda: ("ok", fn()))
        def watchdog():
            if self._op_token is not token: return
            log(f"Operation '{kind}' timed out; finishing UI.")
            try: self.loader.complete()
            except Exception: pass
            self.boost_btn.setEnabled(True)
            if kind=="off":
                self._set_boost_ui(False); self.toast.show_msg("Boost OFF")
            else:
                self._set_boost_ui(False)
        QTimer.singleShot(9000, watchdog)
        def poll():
            if fut.done():
                self._op_token = None
                try: status, val = fut.result()
                except Exception as ex:
                    tb = log_exc("Background task crash", ex)
                    try: ErrorDialog(self, "Unexpected Error", tb).exec_()
                    except Exception: pass
                    return on_done(Exception("Background crash"))
                if status == "ok": return on_done(val)
                else: return on_done(Exception(val))
            QTimer.singleShot(60, poll)
        poll()
    def _post_ui(self, fn): QTimer.singleShot(0, fn)

    def _on_stats_signal(self,cur,avg,jit,loss): self._pending_stats=(cur,avg,jit,loss,time.time())
    def _apply_stats_if_any(self):
        if not self._pending_stats: return
        cur,avg,jit,loss,_=self._pending_stats
        self.card_current.value.setText(f"{cur:.1f}"); self.card_avg.value.setText(f"{avg:.1f}")
        self._last_stats=(cur,avg,jit,loss,time.time())

    def _icon_for_exe(self, exe_path: Optional[str]) -> Optional[QIcon]:
        try:
            if not exe_path: return None
            if exe_path in self._icon_cache: return self._icon_cache[exe_path]
            icon = self._file_icon_provider.icon(QFileInfo(exe_path))
            if icon and not icon.isNull():
                self._icon_cache[exe_path] = icon
                return icon
        except Exception as e:
            log(f"icon_for_exe error: {e}")
        return None

    def _on_game_detected(self, exe:str, pid:int, top_ips:List[str], port_ranges:List[str]):
        if not (self.boost_btn.isChecked() and self.enh_enabled and self.auto_detect_on): return
        try:
            exe_path = None
            try: exe_path = psutil.Process(pid).exe()
            except Exception: exe_path = None
            icon = self._icon_for_exe(exe_path)
            if icon: self.app_badge.set_icon(icon)
            else: self.app_badge.set_unknown()

            self._post_ui(lambda: self.loader.set_step("Detected game; measuring servers…"))
            depth = 6 if self.aggressiveness=="Strong" else 3
            results=self.monitor.test_hosts(top_ips[:6],count_per_host=depth)
            best=min(results.items(), key=lambda kv: kv[1]["score"])[0] if results else self.monitor.host
            self.monitor.set_host(best); self.attach_label.setText(f"Attached: {exe or 'game'} → {best}")
            if exe: self.qos.apply_exe([exe])
            if port_ranges or self.enh_udp_ports or self.enh_tcp_ports:
                udp=list({*self.enh_udp_ports, *port_ranges}); self.qos.apply_ports(udp,self.enh_tcp_ports)
        except Exception as e: log(f"on_game_detected error: {e}")

    def _smart_select_host(self)->Tuple[str,float]:
        hosts=self.regions.get(self.current_region,[])
        if not hosts: return self.monitor.host, float("inf")
        depth = 8 if self.aggressiveness=="Strong" else 4
        res=self.monitor.test_hosts(hosts,count_per_host=depth)
        best_h,best_s=min(((h,d["score"]) for h,d in res.items()), key=lambda kv: kv[1])
        return best_h,best_s
    def _score_host(self,h:str)->float:
        depth = 6 if self.aggressiveness=="Strong" else 3
        return float(self.monitor.test_hosts([h],count_per_host=depth).get(h,{"score":float("inf")})["score"])

    def _latency_guard_tick(self):
        if not (getattr(self,'_last_stats',None) and self.boost_btn.isChecked() and self.enh_enabled and self.latency_guard_on): return
        if hasattr(self,'_guard_busy') and self._guard_busy: return
        cur,avg,jit,loss,_=self._last_stats
        if (jit>self.latency_guard_ms) or (loss*100>self.latency_guard_loss):
            self._guard_busy=True
            def task():
                curr=self._score_host(self.monitor.host); best_h,best_s=self._smart_select_host(); return curr,best_h,best_s
            fut=self._work_pool.submit(task)
            def poll():
                if fut.done():
                    self._guard_busy=False
                    try: curr,bh,bs=fut.result()
                    except Exception as e: log(f"guard error: {e}"); return
                    if bs + self.enh_switch_thresh_ms < curr: self.monitor.set_host(bh)
                else: QTimer.singleShot(60,poll)
            poll()
    def _maybe_reselect_host(self):
        if not (self.boost_btn.isChecked() and self.enh_enabled): return
        try:
            curr=self.monitor.host; curr_s=self._score_host(curr)
            best_h,best_s=self._smart_select_host()
            if best_s + self.enh_switch_thresh_ms < curr_s:
                self.monitor.set_host(best_h)
        except Exception as e:
            log(f"maybe_reselect error: {e}")

    def _auto_pick_local_path(self):
        if not self.auto_iface_on: return
        try:
            gw=get_default_gateway()
            if not gw: return
            best_ip=None; best_sum=float("inf")
            for ip in candidate_local_ipv4():
                ms_gw,ok1=self.monitor._ping_once(gw)
                old=self.monitor.bind_ip; self.monitor.set_bind_ip(ip)
                ms_host,ok2=self.monitor._ping_once(self.monitor.host)
                self.monitor.set_bind_ip(old)
                if not ok2: continue
                score=(ms_gw if ok1 else 20.0) + ms_host
                if score<best_sum: best_sum=score; best_ip=ip
            if best_ip: self.monitor.set_bind_ip(best_ip)
        except Exception as e: log(f"auto_pick_local_path error: {e}")

    def _accelerator_running(self)->bool:
        try:
            names={"exitlag","noping","wtfast","mudfish"}
            for p in psutil.process_iter(["name"]):
                n=(p.info.get("name") or "").lower()
                if any(x in n for x in names): return True
        except Exception: pass
        return False

    def _set_boost_ui(self, on: bool):
        self.boost_btn.blockSignals(True)
        try:
            self.boost_btn.setChecked(on)
            self.boost_btn.setText("Turn Off" if on else "Boost")
            self.boost_btn.setProperty("danger", True if on else False)
            self.boost_btn.style().unpolish(self.boost_btn)
            self.boost_btn.style().polish(self.boost_btn)
            self.boost_btn.update()
            if on:
                self.status_pill.setText("Boost: ON")
                self.status_pill.setStyleSheet(f"color:#0b0d0f; background:{self.accent}; border-radius:10px; padding:4px 10px; font-size:11px;")
            else:
                self.status_pill.setText("Boost: OFF")
                self.status_pill.setStyleSheet("color:#0b0d0f; background:#7f8c8d; border-radius:10px; padding:4px 10px; font-size:11px;")
        finally:
            self.boost_btn.blockSignals(False)

    def show_settings(self):
        if self.is_overlay_blocking(): return
        self.scrim.show_scrim()
        try:
            state={
                "enh_enabled": self.enh_enabled, "retest": self.enh_retest_mins, "switch": self.enh_switch_thresh_ms,
                "guard_on": self.latency_guard_on, "guard_ms": self.latency_guard_ms, "guard_loss": self.latency_guard_loss,
                "aggressiveness": self.aggressiveness,
                "auto_on": self.auto_detect_on, "auto_secs": self.auto_detect_secs,
                "auto_iface": self.auto_iface_on, "fast_dns": self.fast_dns_on,
                "bind_ip": self.enh_bind_ip,
                "qos_exes": self.enh_qos_exes[:], "udp_ports": self.enh_udp_ports[:], "tcp_ports": self.enh_tcp_ports[:],
                "power_on": self.power_on, "tcp_on": self.tcpopt_on, "accel_cmd": self.accel_cmd
            }
            ips=candidate_local_ipv4()
            dlg=ModernSettings(self, state, ips, accent=self.accent)
            # center on parent
            g=self.geometry(); s=dlg.frameGeometry(); s.moveCenter(g.center()); dlg.move(s.topLeft())
            if dlg.exec_()==QDialog.Accepted:
                # apply
                self.enh_enabled=state["enh_enabled"]; self.enh_retest_mins=state["retest"]; self.enh_switch_thresh_ms=state["switch"]
                self.latency_guard_on=state["guard_on"]; self.latency_guard_ms=state["guard_ms"]; self.latency_guard_loss=state["guard_loss"]
                self.aggressiveness=state["aggressiveness"]
                self.auto_detect_on=state["auto_on"]; self.auto_detect_secs=state["auto_secs"]
                self.auto_iface_on=state["auto_iface"]; self.fast_dns_on=state["fast_dns"]
                self.enh_bind_ip=state["bind_ip"]; self.enh_qos_exes=state["qos_exes"]; self.enh_udp_ports=state["udp_ports"]; self.enh_tcp_ports=state["tcp_ports"]
                self.power_on=state["power_on"]; self.tcpopt_on=state["tcp_on"]; self.accel_cmd=state["accel_cmd"]

                self.monitor.set_bind_ip(self.enh_bind_ip)
                try:
                    self.detector.stop()
                    if self.auto_detect_on:
                        self.detector.scan_seconds=max(2,self.auto_detect_secs)
                        self.detector.timer.setInterval(self.detector.scan_seconds*1000)
                        self.detector.start()
                except Exception as e: log(f"detector adjust error: {e}")

                try:
                    self.retest_timer.stop()
                    if self.enh_enabled and self.enh_retest_mins>0:
                        self.retest_timer.start(self.enh_retest_mins*60*1000)
                except Exception as e: log(f"retest_timer adjust error: {e}")
        finally:
            self.scrim.hide_scrim()

    def toggle_boost(self):
        def finish_ui(success: bool, err_text: str = ""):
            try: self.loader.complete()
            except Exception: pass
            QTimer.singleShot(150, lambda: self.boost_btn.setEnabled(True))
            if success:
                self._set_boost_ui(True); self.toast.show_msg("Boost ON")
            else:
                self._set_boost_ui(False)
                if err_text:
                    try: ErrorDialog(self, "Boost failed", err_text + f"\n\nLog: {LOG_FILE}").exec_()
                    except Exception:
                        QMessageBox.critical(self, "Boost failed", "An error occurred.\n\n" + err_text + f"\n\nLog: {LOG_FILE}")

        if self.boost_btn.isChecked():
            # TURN ON
            self.boost_btn.setEnabled(False)
            self.loader.start("Boosting…", ["Scanning routes…"], duration_scale=1.15)
            self.boost_btn.setText("Turn Off"); self.boost_btn.setProperty("danger", True)
            self.boost_btn.style().unpolish(self.boost_btn); self.boost_btn.style().polish(self.boost_btn); self.boost_btn.update()

            def work_on():
                try:
                    self._post_ui(lambda: self.loader.set_step("Scanning routes…"))
                    pick=None
                    if not self.auto_detect_on:
                        try: pick,_=self._smart_select_host()
                        except Exception as e: log(f"_smart_select_host error: {e}")

                    self._post_ui(lambda: self.loader.set_step("Launching accelerator…"))
                    if self.accel_cmd and not self._accelerator_running():
                        try:
                            if platform.system()=="Windows":
                                subprocess.Popen(self.accel_cmd if isinstance(self.accel_cmd,str) else shlex.split(self.accel_cmd),
                                                 creationflags=0x08000000)
                            else:
                                subprocess.Popen(shlex.split(self.accel_cmd))
                            log("Launched external accelerator.")
                        except Exception as e:
                            log(f"Accelerator launch failed: {e}")

                    if self.enh_enabled:
                        self._post_ui(lambda: self.loader.set_step("Applying power/TCP…"))
                        try:
                            if self.power_on: self.power.boost_on()
                        except Exception as e: log(f"power.boost_on error: {e}")
                        try:
                            if self.tcpopt_on: self.tcpopt.apply()
                        except Exception as e: log(f"tcpopt.apply error: {e}")

                        self._post_ui(lambda: self.loader.set_step("Prioritizing game traffic…"))
                        try:
                            if self.enh_qos_exes: self.qos.apply_exe(self.enh_qos_exes)
                        except Exception as e: log(f"qos.apply_exe error: {e}")
                        try:
                            if self.enh_udp_ports or self.enh_tcp_ports:
                                self.qos.apply_ports(self.enh_udp_ports,self.enh_tcp_ports)
                        except Exception as e: log(f"qos.apply_ports error: {e}")

                        self._post_ui(lambda: self.loader.set_step("Fast DNS…"))
                        try:
                            if self.fast_dns_on: self.fastdns.enable()
                        except Exception as e: log(f"fastdns.enable error: {e}")

                    self._post_ui(lambda: self.loader.set_step("Optimizing local path…"))
                    try: self._auto_pick_local_path()
                    except Exception as e: log(f"_auto_pick_local_path error: {e}")

                    return {"ok": True, "pick": pick}
                except Exception as ex:
                    tb = log_exc("Boost ON task failure", ex)
                    return {"ok": False, "err": tb}
            def done_on(result):
                if isinstance(result, Exception): return finish_ui(False, str(result))
                if not result.get("ok"): return finish_ui(False, result.get("err","Unknown error"))
                try:
                    if result.get("pick"): self.monitor.set_host(result["pick"])
                except Exception as e:
                    tb = log_exc("Set host error", e); return finish_ui(False, tb)
                try:
                    if self.enh_enabled and self.enh_retest_mins>0: self.retest_timer.start(self.enh_retest_mins*60*1000)
                except Exception as e: log(f"retest_timer start error: {e}")
                try:
                    if self.auto_detect_on: self.detector.start()
                except Exception as e: log(f"detector.start error: {e}")
                return finish_ui(True)
            self._run_bg(work_on, done_on, kind="on")

        else:
            # TURN OFF
            self.boost_btn.setEnabled(False)
            self.loader.start("Turning off…", ["Restoring defaults…"], duration_scale=1.05)
            try: self.guard_timer.stop(); self.retest_timer.stop(); self.detector.stop()
            except Exception: pass

            def work_off():
                try:
                    self._post_ui(lambda: self.loader.set_step("Removing QoS…"))
                    try: self.qos.remove_all()
                    except Exception as e: log(f"qos.remove_all error: {e}")

                    self._post_ui(lambda: self.loader.set_step("Restoring TCP/Power…"))
                    try: self.tcpopt.restore()
                    except Exception as e: log(f"tcpopt.restore error: {e}")
                    try: self.power.restore()
                    except Exception as e: log(f"power.restore error: {e}")

                    self._post_ui(lambda: self.loader.set_step("DNS reset…"))
                    try: self.fastdns.disable()
                    except Exception as e: log(f"fastdns.disable error: {e}")

                    return {"ok": True}
                except Exception as ex:
                    tb = log_exc("Boost OFF task failure", ex)
                    return {"ok": False, "err": tb}
            def done_off(result):
                try: self.monitor.set_bind_ip(None)
                except Exception: pass
                try: self.attach_label.setText("Attached: —"); self.app_badge.set_unknown()
                except Exception: pass
                try:
                    host=self.regions.get(self.current_region,[self.monitor.host])[0]
                    self.monitor.set_host(host)
                except Exception as e: log(f"reset host error: {e}")

                if not result.get("ok"):
                    tb=result.get("err","Unknown error")
                    try: self.loader.complete()
                    except Exception: pass
                    self.boost_btn.setEnabled(True)
                    self._set_boost_ui(False)
                    try: ErrorDialog(self,"Turn off failed",tb + f"\n\nLog: {LOG_FILE}").exec_()
                    except Exception: pass
                    return

                try: self.loader.complete()
                except Exception: pass
                QTimer.singleShot(150, lambda: self.boost_btn.setEnabled(True))
                self._set_boost_ui(False)
                self.toast.show_msg("Boost OFF")

    def is_overlay_blocking(self) -> bool:
        return self.intro.isVisible() or self.loader.isVisible()
    def _start_native_drag(self):
        if platform.system()!="Windows": return
        try:
            import ctypes
            user32=ctypes.windll.user32
            hwnd=int(self.winId())
            user32.ReleaseCapture()
            WM_NCLBUTTONDOWN=0x00A1; HTCAPTION=2
            user32.SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0)
        except Exception as e:
            log(f"native drag failed: {e}")
    def _is_interactive_widget(self, w: QWidget) -> bool:
        INTERACTIVE=(QToolButton, QPushButton, QComboBox, QSpinBox, QLineEdit, QPlainTextEdit, QProgressBar, QTabWidget, QCheckBox)
        cur=w
        while cur is not None and isinstance(cur, QWidget):
            if isinstance(cur, INTERACTIVE): return True
            cur=cur.parent()
        return False

    # tray
    def _init_tray(self):
        if NO_TRAY or not QSystemTrayIcon.isSystemTrayAvailable(): self.tray=None; return
        try:
            self.tray=QSystemTrayIcon(self.app_icon,self)
            menu=QMenu(); a_show=QAction("Show/Hide"); a_exit=QAction("Exit")
            a_show.triggered.connect(self._toggle_visibility); a_exit.triggered.connect(self.close)
            menu.addAction(a_show); menu.addAction(a_exit)
            self.tray.setContextMenu(menu); self.tray.setToolTip("Ping Destroyer is running…")
            self.tray.activated.connect(lambda r: self._toggle_visibility() if r==QSystemTrayIcon.Trigger else None)
            self.tray.show()
        except Exception: self.tray=None
    def _toggle_visibility(self):
        if self.isVisible(): self.hide()
        else: self.show(); self.raise_(); self.activateWindow()
    def closeEvent(self,e: QCloseEvent):
        try: self.qos.remove_all(); self.power.restore(); self.tcpopt.restore(); self.fastdns.disable()
        except Exception: pass
        if getattr(self,'tray',None) is not None:
            e.ignore(); self.hide()
            try: self.tray.showMessage("Ping Destroyer","Still running in the background.",QSystemTrayIcon.Information,900)
            except Exception: pass
        else: super().closeEvent(e)

# ---------- entry ----------
def main():
    os.environ.setdefault("QT_OPENGL","desktop")  # change to "software" if you see OpenGL errors
    os.environ["QT_ENABLE_HIGHDPI_SCALING"]="1"
    os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"]="PassThrough"

    try: QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    except Exception: pass
    try: QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    except Exception: pass
    # If your machine has issues with desktop OpenGL, uncomment the next line:
    # try: QApplication.setAttribute(Qt.AA_UseSoftwareOpenGL, True)
    # except Exception: pass

    app=QApplication(sys.argv)
    base=QFont("Segoe UI",10); base.setStyleStrategy(QFont.PreferAntialias); app.setFont(base)

    log("Creating main window…")
    w=PingDestroyerWindow()
    w.show()
    log("Main window shown. Event loop starting.")
    rc = app.exec_()
    log(f"Qt loop exited with code {rc}")
    return rc

if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception:
        txt = traceback.format_exc()
        try:
            with open(ERR_FILE, "w", encoding="utf-8") as f: f.write(txt)
        except Exception:
            pass
        log("[ENTRY CRASH]\n"+txt)
        print(txt, file=sys.stderr)
        try:
            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(None, "Ping Destroyer - Crash", f"Startup error.\n\nDetails written to:\n{ERR_FILE}")
        except Exception:
            pass
        raise
