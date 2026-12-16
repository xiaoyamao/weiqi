"""Windows Android Studio emulator screen + Android output publisher.
Install Python 3.10+, then: py -m pip install Pillow websocket-client
Android 11+ audio (12+ recommended); pinned official scrcpy helper downloads first run.
No PC desktop, system-output or microphone capture. --no-audio disables sound.
Run: py emulator_publish.py   (first run asks for private publishing token)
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

ENDPOINT = 'https://154.40.58.98:8449/frame'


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
            'raw_stream=true','cleanup=true']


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
        import websocket
        backoff=1
        while not self.stop.is_set():
            ws=None
            try:
                if self.proc.poll() is not None:
                    print('Android audio helper stopped. Unlock Android 11 screen, then restart publisher; screen remains available.')
                    return
                self.sock=socket.create_connection(('127.0.0.1',int(self.forward)),timeout=3)
                self.sock.settimeout(3)
                ws=websocket.create_connection('wss://154.40.58.98:8449/audio',header=self.headers,timeout=5,suppress_origin=True)
                print('Emulator audio connected (48 kHz stereo; no PC/microphone capture).')
                backoff=1
                while not self.stop.is_set():
                    started=time.time()*1000
                    pcm=read_exact(self.sock,19200)  # 100ms, 48kHz stereo signed16 little endian
                    if time.time()*1000-started>700:
                        continue
                    ws.send_binary(struct.pack('>d',started)+pcm)
            except Exception:
                if not self.stop.is_set():
                    print('Emulator audio unavailable; retrying in',backoff,'s.')
                    self.stop.wait(backoff);backoff=min(15,backoff*2)
            finally:
                if ws:
                    ws.close()
                if self.sock:
                    self.sock.close();self.sock=None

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
    parser.add_argument('--fps',type=float,default=2,help='0.2 to 5, default 2')
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('publisher.private.json'))
    args=parser.parse_args()
    if not .2<=args.fps<=5:
        parser.error('--fps must be 0.2 to 5')
    try:
        import PIL
    except ImportError:
        raise ValueError('Pillow missing. Run: py -m pip install Pillow')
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
    owner=uuid.uuid4().hex
    headers={'Authorization':'Bearer '+token,'X-Publisher-ID':owner,'Content-Type':'image/jpeg'}
    def request(method,data=None):
        req=urllib.request.Request(ENDPOINT,data=data,headers=headers,method=method)
        with urllib.request.urlopen(req,timeout=12) as response:
            response.read(1024)
    print('PUBLIC selected emulator screen + Android output:',serial,'|',args.fps,'fps | Ctrl+C to stop')
    print('Viewer: https://xiaoyamao.github.io/weiqi/live/')
    audio=None
    if not args.no_audio:
        try:
            import websocket
        except ImportError:
            raise ValueError('Audio dependency missing. Run: py -m pip install Pillow websocket-client')
    backoff=1
    try:
        request('POST',capture(adb,serial))
        time.sleep(.25)
        if not args.no_audio:
            audio=EmulatorAudio(adb,serial,headers)
            audio.start(lambda: request('POST',capture(adb,serial)))
        while True:
            started=time.monotonic()
            try:
                request('POST',capture(adb,serial))
                backoff=1
                time.sleep(max(0,1/args.fps-(time.monotonic()-started)))
            except urllib.error.HTTPError as exc:
                if exc.code in (401,403,409):
                    raise ValueError('Publisher rejected (HTTP '+str(exc.code)+'). Check token or stop the other publisher.') from None
                print('Relay HTTP',exc.code,'retry in',backoff,'s')
                time.sleep(backoff); backoff=min(15,backoff*2)
            except (OSError,subprocess.SubprocessError,ValueError):
                print('Capture/network unavailable; retry in',backoff,'s (check emulator and connection).')
                time.sleep(backoff); backoff=min(15,backoff*2)
    finally:
        if audio:
            audio.close()
        try:
            request('DELETE')
        except Exception:
            pass  # Server independently expires frames in five seconds.

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nStopped.')
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        print('Error:',exc)
        raise SystemExit(1)
