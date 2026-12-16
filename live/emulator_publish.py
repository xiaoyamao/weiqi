"""Windows Android Studio emulator screen publisher; no desktop/audio/control.
Install Python 3.10+, then: py -m pip install Pillow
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


def main():
    parser=argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--adb'); parser.add_argument('--serial')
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
    print('PUBLIC screen only:',serial,'|',args.fps,'fps | no audio | Ctrl+C to stop')
    print('Viewer: https://xiaoyamao.github.io/weiqi/live/')
    backoff=1
    try:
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
