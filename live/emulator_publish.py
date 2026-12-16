"""Windows Android Studio emulator screen + Android output publisher.
Install Python 3.10+, then: py -m pip install Pillow websocket-client
Android 11+ audio (12+ recommended); pinned official scrcpy helper downloads first run.
No PC desktop, system-output or microphone capture. --no-audio disables sound.
Run: py emulator_publish.py; missing dependencies ask permission to install.
Edit FPS = 10 near the top. Only this .py needs downloading; helper/config are generated.
Shared monotonic AV timeline, 300ms playout target; stale data dropped, no growing backlog.
ADB video timestamps estimate capture midpoint; hardware/network latency is not guaranteed.
The selected emulator screen is PUBLIC at https://xiaoyamao.github.io/weiqi/live/
Ctrl+C stops publishing and clears the relay. Never share your config/token.
"""
import argparse
import getpass
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request
import urllib.error
import uuid

# ===== 可以直接修改这里（Windows，Python 3.10+） =====
FPS = 10  # 目标帧率；ADB截图速度不足时自动少发，不补发旧帧。范围0.2–15。
SERVER = 'https://154.40.58.98:8449'
MAX_LAG_MS = 850
ENDPOINT = SERVER+'/frame'

class ClockMap:
    def __init__(self): self.rtt=float('inf');self.offset=0
    def observe(self,before,after,server):
        if after-before<self.rtt:
            self.rtt=after-before;self.offset=server-(before+after)/2
    def server(self,local):return local+self.offset

class LatestMedia:
    def __init__(self):
        import threading
        self.lock=threading.Lock();self.items={}
    def put(self,kind,stamp,data):
        with self.lock:self.items[kind]=(kind,stamp,data)
    def take(self,now):
        with self.lock:
            self.items={k:v for k,v in self.items.items() if 0<=now-v[1]<=MAX_LAG_MS}
            if not self.items:return None
            kind=min(self.items,key=lambda k:self.items[k][1])
            return self.items.pop(kind)


def ensure_dependencies(audio):
    import importlib.util,sys
    packages=[name for module,name in [('PIL','Pillow'),('websocket','websocket-client')]
              if importlib.util.find_spec(module) is None]
    if packages:
        print('首次运行需要安装 Python 依赖:',', '.join(packages))
        if input('允许使用 pip 安装？[y/N] ').strip().lower()!='y':
            raise ValueError('请先运行: py -m pip install '+' '.join(packages))
        subprocess.run([sys.executable,'-m','pip','install',*packages],check=True)


def sample_clock():
    clock=ClockMap()
    for _ in range(5):
        before=time.monotonic()*1000
        with urllib.request.urlopen(SERVER+'/clock',timeout=5) as r:stamp=json.load(r)['ms']
        clock.observe(before,time.monotonic()*1000,stamp)
    return clock


def choose_serial(output, selected):
    devices = [line.split()[0] for line in output.splitlines()
               if len(line.split())==2 and line.split()[1]=='device' and line.split()[0].startswith('emulator-')]
    if selected:
        if selected not in devices:
            raise ValueError('Selected device is not an online Android Studio emulator.')
        return selected
    if len(devices)==1:
        return devices[0]
    if not devices:
        raise ValueError('No emulator is online. Start an Android Studio Virtual Device first.')
    raise ValueError('Multiple emulators found: '+', '.join(devices)+'. Run with --serial emulator-5554 (choose yours).')


def capture(adb, serial):
    from PIL import Image
    result = subprocess.run([adb, '-s', serial, 'exec-out', 'screencap', '-p'],
                            capture_output=True, check=True, timeout=10)
    if len(result.stdout)>32_000_000:
        raise ValueError('Screenshot exceeds safety limit')
    with Image.open(io.BytesIO(result.stdout)) as image:
        image.thumbnail((1280,1280))
        out=io.BytesIO()
        image.convert('RGB').save(out,'JPEG',quality=70)
    data=out.getvalue()
    if len(data)>1_000_000:
        raise ValueError('JPEG exceeds relay limit')
    return data


def find_adb(explicit):
    candidates=[explicit, shutil.which('adb'),
                str(Path(os.environ.get('LOCALAPPDATA',''))/'Android'/'Sdk'/'platform-tools'/'adb.exe')]
    for variable in ('ANDROID_HOME','ANDROID_SDK_ROOT'):
        if os.environ.get(variable):
            candidates.append(str(Path(os.environ[variable])/'platform-tools'/'adb.exe'))
    for path in candidates:
        if path and Path(path).is_file():
            return str(Path(path).resolve())
    raise ValueError('adb.exe not found. Android Studio > SDK Manager > SDK Tools > Android SDK Platform-Tools; or pass --adb "C:\\path\\adb.exe".')


def read_exact(sock, count):
    result=bytearray()
    while len(result)<count:
        part=sock.recv(count-len(result))
        if not part:
            raise OSError('Audio stream ended')
        result.extend(part)
    return bytes(result)


def audio_server_command(adb, serial):
    return [adb,'-s',serial,'shell',
            'CLASSPATH=/data/local/tmp/weiqi-live-audio-v4.jar',
            'app_process','/','com.genymobile.scrcpy.Server','4.0',
            'scid=51a0d101','video=false','control=false','audio=true',
            'audio_source=output','audio_codec=raw','tunnel_forward=true',
            'send_device_meta=false','send_dummy_byte=false','send_stream_meta=false',
            'send_frame_meta=true','cleanup=true']


class EmulatorAudio:
    """Pinned official scrcpy server; capture only selected Android output."""
    def __init__(self, adb, serial, headers):
        import threading
        self.adb,self.serial,self.headers=adb,serial,headers
        self.stop=threading.Event();self.thread=None;self.proc=None;self.sock=None
        self.forward=None

    def start(self, refresh_frame=None):
        import hashlib, threading
        import websocket
        sdk=int(subprocess.run([self.adb,'-s',self.serial,'shell','getprop','ro.build.version.sdk'],
                               capture_output=True,text=True,check=True,timeout=10).stdout.strip())
        if sdk<30:
            raise ValueError('Emulator audio needs Android 11+ (Android 12+ recommended). Use --no-audio for screen only.')
        jar=Path(__file__).with_name('scrcpy-server-v4.0')
        digest='84924bd564a1eb6089c872c7521f968058977f91f5ff02514a8c74aff3210f3a'
        if not jar.exists():
            print('Downloading official pinned scrcpy 4.0 audio helper (732 KB)...')
            with urllib.request.urlopen('https://github.com/Genymobile/scrcpy/releases/download/v4.0/scrcpy-server-v4.0',timeout=45) as r:
                data=r.read(1_000_000)
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError('scrcpy helper checksum mismatch')
            jar.write_bytes(data)
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=digest:
            raise ValueError('scrcpy helper checksum mismatch')
        subprocess.run([self.adb,'-s',self.serial,'push',str(jar),'/data/local/tmp/weiqi-live-audio-v4.jar'],check=True,timeout=20)
        self.forward=subprocess.run([self.adb,'-s',self.serial,'forward','tcp:0','localabstract:scrcpy_51a0d101'],
                                    capture_output=True,text=True,check=True,timeout=10).stdout.strip()
        if not self.forward.isdigit():
            raise ValueError('Could not allocate ADB audio tunnel')
        if refresh_frame:
            refresh_frame()  # Download/push may outlast the five-second frame lease.
        self.proc=subprocess.Popen(audio_server_command(self.adb,self.serial),stdout=subprocess.DEVNULL,stderr=None)
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()

    def run(self):
        import socket, struct
        try:
            before=time.monotonic()*1000
            uptime=float(subprocess.run([self.adb,'-s',self.serial,'shell','cat','/proc/uptime'],
                         capture_output=True,text=True,check=True,timeout=5).stdout.split()[0])*1000
            device_offset=(before+time.monotonic()*1000)/2-uptime
            self.sock=socket.create_connection(('127.0.0.1',int(self.forward)),timeout=5)
            self.sock.settimeout(3)
            pending=bytearray(); first=None
            while not self.stop.is_set():
                pts,size=struct.unpack('>QI',read_exact(self.sock,12))
                if size>65536:raise ValueError('Invalid scrcpy audio packet')
                data=read_exact(self.sock,size)
                if pts>>62:continue
                stamp=pts/1000+device_offset
                if first is None:first=stamp
                pending.extend(data)
                while len(pending)>=19200:
                    self.media.put(2,first,bytes(pending[:19200]));del pending[:19200];first+=100
                    if not pending:first=None
        except Exception:
            if not self.stop.is_set():print('模拟器音频中断，请重启脚本；画面继续。Android11需先解锁。')
        finally:
            if self.sock:self.sock.close();self.sock=None

    def close(self):
        self.stop.set()
        if self.sock:
            self.sock.close()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill();self.proc.wait(timeout=3)
        if self.thread:
            self.thread.join(timeout=8)
        if self.forward:
            subprocess.run([self.adb,'-s',self.serial,'forward','--remove','tcp:'+self.forward],timeout=10,capture_output=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--adb'); parser.add_argument('--serial')
    parser.add_argument('--no-audio',action='store_true',help='Screen only; otherwise selected Android output is public')
    parser.add_argument('--fps',type=float,default=FPS,help='目标0.2–15，默认使用文件顶部FPS')
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('publisher.private.json'))
    args=parser.parse_args()
    if not .2<=args.fps<=15:
        parser.error('--fps must be 0.2 to 15')
    ensure_dependencies(not args.no_audio)
    adb=find_adb(args.adb)
    output=subprocess.run([adb,'devices'],capture_output=True,text=True,check=True,timeout=10).stdout
    serial=choose_serial(output,args.serial)
    config=json.loads(args.config.read_text('utf-8')) if args.config.exists() else {}
    token=config.get('token') or getpass.getpass('Private publishing token (not displayed): ').strip()
    if len(token)<64:
        raise ValueError('Invalid token: use the private server-issued token, not the page URL.')
    if not config.get('token'):
        fd=os.open(args.config,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump({'token':token},f)
        print('Saved private config. On Windows restrict this file to your account; do not upload/share it.')
    import threading,struct,websocket
    headers={'Authorization':'Bearer '+token,'X-Publisher-ID':uuid.uuid4().hex}
    media=LatestMedia();stop=threading.Event();audio=None
    def video_loop():
        count=0;start=time.monotonic()
        while not stop.is_set():
            before=time.monotonic()*1000
            try:
                jpeg=capture(adb,serial)
                after=time.monotonic()*1000
                # ADB screencap has no PTS: capture midpoint is an estimate, not exact exposure time.
                if after-before<700:media.put(1,(before+after)/2,jpeg)
                count+=1
                if count%50==0:print('实际截图平均帧率:',round(count/(time.monotonic()-start),1))
            except Exception:stop.wait(1)
            stop.wait(max(0,1/args.fps-(time.monotonic()*1000-before)/1000))
    thread=threading.Thread(target=video_loop,daemon=True)
    try:
        if not args.no_audio:
            audio=EmulatorAudio(adb,serial,headers);audio.media=media;audio.start()
        thread.start()
        print('公开转播选定模拟器:',serial,'目标FPS:',args.fps,'；Ctrl+C停止。')
        print('低延迟优先，过期丢弃；ADB画面时间为估计，不承诺实机严格同步/网络一秒上限。')
        sequence=0;backoff=1
        while True:
            ws=None
            try:
                clock=sample_clock()
                ws=websocket.create_connection(SERVER.replace('https:','wss:')+'/publish',header=headers,
                                                timeout=.6,suppress_origin=True)
                backoff=1;connected=time.monotonic()
                while True:
                    if time.monotonic()-connected>60:break # resample clock; bounded periodic reset
                    item=media.take(time.monotonic()*1000)
                    if item is None:time.sleep(.005);continue
                    kind,stamp,data=item;sequence+=1
                    ws.send_binary(struct.pack('>BdI',kind,clock.server(stamp),sequence)+data)
            except KeyboardInterrupt:raise
            except Exception:
                print('网络重连；丢弃过期数据，等待',backoff,'秒')
                stop.wait(backoff);backoff=min(5,backoff*2)
            finally:
                if ws:ws.close()
    finally:
        stop.set()
        if audio:audio.close()
        if thread.is_alive():thread.join(timeout=11)

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nStopped.')
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        print('Error:',exc)
        raise SystemExit(1)
