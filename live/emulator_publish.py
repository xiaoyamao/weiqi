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
# Immediate, flushed banner: executes before networking/image imports.
import sys as _sys
import time as _boot_time
if __name__ == '__main__':
    print('['+_boot_time.strftime('%H:%M:%S')+'] 启动诊断 v4 | Python '+_sys.version.split()[0], flush=True)
    print('正在加载标准库；若停在这里，请在 Windows 终端运行 py emulator_publish.py', flush=True)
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

LOG_LEVEL = 'INFO'  # 改为 DEBUG 或传 --verbose 显示详细诊断
SECRETS = set()
def log(stage, message='', debug=False):
    if debug and LOG_LEVEL != 'DEBUG':return
    import re
    text=str(message)
    for secret in SECRETS:
        if secret:text=text.replace(secret,'[已隐藏]')
    text=re.sub(r'Bearer\s+[^\s]+','Bearer [已隐藏]',text,flags=re.I)
    text=re.sub(r'https?://[^\s]+','[网络地址省略]',text)
    home=str(Path.home())
    if home:text=text.replace(home,'~')
    print('['+time.strftime('%H:%M:%S')+'] ['+stage+'] '+text[:500],flush=True)

def prompt_token():
    log('等待输入','正在等待发布密钥，输入不显示，回车确认；不是卡住。勿发送密钥截图。')
    if not _sys.stdin.isatty():
        log('IDE提示','当前可能是IDE/重定向窗口；推荐 Windows Terminal 运行。若控制台警告无法隐藏输入，请停止并改用终端。')
    token=getpass.getpass('发布密钥（隐藏输入）: ').strip()
    SECRETS.add(token)
    return token

def error_detail(exc):
    import traceback
    frames=traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
    where=(' @ '+Path(frames[-1].filename).name+':'+str(frames[-1].lineno)) if frames else ''
    detail=str(exc)
    for secret in SECRETS:
        if secret:detail=detail.replace(secret,'[已隐藏]')
    # log() additionally redacts bearer/URLs; avoid dumping headers from HTTP errors.
    if hasattr(exc,'resp_headers') or hasattr(exc,'headers'):detail='HTTP/握手错误 '+str(getattr(exc,'status_code',getattr(exc,'code','')))
    if isinstance(exc,subprocess.TimeoutExpired):return '子进程超时 '+str(exc.timeout)+'秒'
    if isinstance(exc,subprocess.CalledProcessError):
        return '子进程退出码 '+str(exc.returncode)+'；stderr='+str(exc.stderr or '')[:160]
    return type(exc).__name__+': '+detail[:220]+where

class ClockMap:
    def __init__(self): self.rtt=float('inf');self.offset=0
    def observe(self,before,after,server):
        if after-before<self.rtt:
            self.rtt=after-before;self.offset=server-(before+after)/2
    def server(self,local):return local+self.offset

class LatestMedia:
    def __init__(self):
        import threading
        self.lock=threading.Lock();self.items={};self.dropped=0;self.replaced=0
    def put(self,kind,stamp,data):
        with self.lock:
            if kind in self.items:self.replaced+=1
            self.items[kind]=(kind,stamp,data)
    def take(self,now):
        with self.lock:
            kept={k:v for k,v in self.items.items() if 0<=now-v[1]<=MAX_LAG_MS}
            self.dropped+=len(self.items)-len(kept);self.items=kept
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
        log('依赖安装','pip 正在安装，最多等待180秒')
        subprocess.run([sys.executable,'-m','pip','install',*packages],check=True,timeout=180)
    log('依赖','检查完成')
    validate_websocket()


def sample_clock():
    clock=ClockMap()
    for _ in range(2):
        log('服务器时钟',str(_+1)+'/2：HTTPS请求，超时5秒')
        before=time.monotonic()*1000
        with urllib.request.urlopen(SERVER+'/clock',timeout=5) as r:stamp=json.load(r)['ms']
        elapsed=time.monotonic()*1000-before
        log('服务器时钟','返回成功 RTT='+str(round(elapsed))+'ms')
        clock.observe(before,before+elapsed,stamp)
    if clock.rtt>800:log('高延迟警告','RTT='+str(round(clock.rtt))+'ms；网络本身可能无法满足1秒实时目标，仍保留过期丢弃策略')
    return clock


def validate_websocket(module=None):
    import importlib.metadata
    if module is None:import websocket as module
    location=getattr(module,'__file__','未知路径')
    try:version=importlib.metadata.version('websocket-client')
    except importlib.metadata.PackageNotFoundError:version='未安装'
    log('WebSocket依赖','来源='+location+'；websocket-client版本='+version)
    if not callable(getattr(module,'create_connection',None)) or not hasattr(module,'ABNF'):
        raise ValueError('websocket-client API缺失。可能被同名 websocket.py/目录或另一个 websocket 包遮蔽。检查上述来源；重命名自己的同名文件，再执行 py -m pip install --upgrade --force-reinstall websocket-client；不自动卸载其他包。')
    return module

def open_publisher(headers):
    websocket=validate_websocket()
    ws=websocket.create_connection(SERVER.replace('https:','wss:')+'/publish',header=headers,
                                  timeout=15,suppress_origin=True)
    ws.settimeout(.85)  # established-send budget != TCP/TLS/WSS handshake budget
    return ws

def capture_timestamp(before,after):
    # Slow ADB captures can still have midpoint age within the850ms budget.
    stamp=(before+after)/2
    return stamp if after-stamp<=MAX_LAG_MS else None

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
    log('ADB搜索','检查 PATH / Android SDK / LOCALAPPDATA（无需手动扫描网络）')
    for path in candidates:
        log('ADB候选',path or '未配置',debug=True)
        if path and Path(path).is_file():
            found=str(Path(path).resolve());log('ADB已找到',found);return found
    raise ValueError('adb.exe not found. Android Studio > SDK Manager > SDK Tools > Android SDK Platform-Tools; or pass --adb "C:\\path\\adb.exe".')


def check_audio_ready(sock):
    if read_exact(sock,1)!=b'\0':raise ValueError('scrcpy音频ready字节不正确')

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
            'send_device_meta=false','send_dummy_byte=true','send_stream_meta=false',
            'send_frame_meta=true','cleanup=true']


class EmulatorAudio:
    """Pinned official scrcpy server; capture only selected Android output."""
    def __init__(self, adb, serial, headers):
        import threading
        self.adb,self.serial,self.headers=adb,serial,headers
        self.stop=threading.Event();self.thread=None;self.proc=None;self.sock=None
        from collections import deque
        self.stderr_tail=deque(maxlen=20)
        self.forward=None;self.chunks=0;self.last_success=0.;self.error=None

    def start(self, refresh_frame=None):
        import hashlib, threading
        import websocket
        log('音频准备','读取 Android API版本，最多10秒')
        sdk=int(subprocess.run([self.adb,'-s',self.serial,'shell','getprop','ro.build.version.sdk'],
                               capture_output=True,text=True,check=True,timeout=10).stdout.strip())
        log('Android版本','API '+str(sdk)+'；Android11启动音频需解锁屏幕')
        if sdk<30:
            raise ValueError('Emulator audio needs Android 11+ (Android 12+ recommended). Use --no-audio for screen only.')
        jar=Path(__file__).with_name('scrcpy-server-v4.0')
        digest='84924bd564a1eb6089c872c7521f968058977f91f5ff02514a8c74aff3210f3a'
        if not jar.exists():
            log('助手下载','官方 scrcpy4.0，约732KB；每次读取超时45秒，总时限90秒')
            with urllib.request.urlopen('https://github.com/Genymobile/scrcpy/releases/download/v4.0/scrcpy-server-v4.0',timeout=45) as r:
                chunks=[];received=0;deadline=time.monotonic()+90
                while True:
                    if time.monotonic()>deadline:raise TimeoutError('helper download deadline')
                    chunk=r.read(65536)
                    if not chunk:break
                    received+=len(chunk)
                    if received>1_000_000:raise ValueError('helper size limit')
                    chunks.append(chunk);log('助手下载',str(received)+' bytes')
                data=b''.join(chunks)
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError('scrcpy helper checksum mismatch')
            jar.write_bytes(data)
        log('助手缓存','文件已就绪，正在核验固定SHA256')
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=digest:
            raise ValueError('scrcpy helper checksum mismatch')
        log('助手校验','SHA256通过；推送到选定模拟器，最多20秒')
        subprocess.run([self.adb,'-s',self.serial,'push',str(jar),'/data/local/tmp/weiqi-live-audio-v4.jar'],check=True,timeout=20,capture_output=True)
        log('音频隧道','设置ADB本机回环转发，最多10秒')
        self.forward=subprocess.run([self.adb,'-s',self.serial,'forward','tcp:0','localabstract:scrcpy_51a0d101'],
                                    capture_output=True,text=True,check=True,timeout=10).stdout.strip()
        if not self.forward.isdigit():
            raise ValueError('Could not allocate ADB audio tunnel')
        if refresh_frame:
            refresh_frame()  # Download/push may outlast the five-second frame lease.
        log('音频助手','启动Android音频服务；不采集电脑或麦克风')
        self.proc=subprocess.Popen(audio_server_command(self.adb,self.serial),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        def drain_errors():
            for line in iter(self.proc.stderr.readline,b''):
                text=line.decode('utf-8','replace').strip();self.stderr_tail.append(text)
                log('Android助手',text)
        threading.Thread(target=drain_errors,daemon=True).start()
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()

    def run(self):
        import socket, struct
        try:
            log('音频时钟','读取设备uptime，最多5秒')
            before=time.monotonic()*1000
            uptime=float(subprocess.run([self.adb,'-s',self.serial,'shell','cat','/proc/uptime'],
                         capture_output=True,text=True,check=True,timeout=5).stdout.split()[0])*1000
            device_offset=(before+time.monotonic()*1000)/2-uptime
            log('音频连接','等待本机ADB音频socket，最多5秒')
            deadline=time.monotonic()+8
            while True:
                try:
                    self.sock=socket.create_connection(('127.0.0.1',int(self.forward)),timeout=2)
                    self.sock.settimeout(2);check_audio_ready(self.sock);break
                except OSError as exc:
                    if self.sock:self.sock.close();self.sock=None
                    if time.monotonic()>=deadline or (self.proc and self.proc.poll() is not None):raise
                    log('音频等待','ADB转发存在但Android助手尚未ready；200ms后重试',debug=True)
                    self.stop.wait(.2)
            self.sock.settimeout(3);log('音频连接','Android ready字节确认成功，等待PTS+PCM包，每次读取超时3秒')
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
                    self.chunks+=1;self.last_success=time.monotonic()
                    if self.chunks==1:log('音频首包','已收到真实设备PCM（不代表网页已播放）')
                    if not pending:first=None
        except Exception as exc:
            self.error=error_detail(exc)
            if not self.stop.is_set():
                log('音频故障',self.error+'；音频线程已结束，画面继续。API37兼容性需依据下列助手日志判断，不伪称已修复。')
                self.stop.wait(.3)
                for line in self.stderr_tail:log('助手最近错误',line)
                if not self.stderr_tail:log('助手最近错误','暂无stderr；可能尚未启动或ADB隧道提前关闭。可 --no-audio 先验证画面。')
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
    parser.add_argument('--verbose',action='store_true',help='详细阶段诊断（不记录密钥）')
    parser.add_argument('--no-audio',action='store_true',help='Screen only; otherwise selected Android output is public')
    parser.add_argument('--fps',type=float,default=FPS,help='目标0.2–15，默认使用文件顶部FPS')
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('publisher.private.json'))
    args=parser.parse_args()
    global LOG_LEVEL
    if args.verbose:LOG_LEVEL='DEBUG'
    log('运行环境','Python '+_sys.version.split()[0]+' | '+_sys.platform+' | exe='+_sys.executable)
    log('参数','目标FPS='+str(args.fps)+' 音频='+str(not args.no_audio))
    log('依赖','正在检查Pillow和websocket-client')
    if not .2<=args.fps<=15:
        parser.error('--fps must be 0.2 to 15')
    ensure_dependencies(not args.no_audio)
    adb=find_adb(args.adb)
    log('ADB版本','查询版本，最多5秒')
    version=subprocess.run([adb,'version'],capture_output=True,text=True,check=True,timeout=5).stdout.splitlines()
    log('ADB版本',version[0] if version else '无版本输出')
    log('设备枚举','adb devices，最多10秒；若offline请在Android Studio启动模拟器')
    output=subprocess.run([adb,'devices'],capture_output=True,text=True,check=True,timeout=10).stdout
    states=[' '.join(line.split()[:2]) for line in output.splitlines() if line.startswith('emulator-')]
    log('设备状态','; '.join(states) or '没有检测到在线模拟器')
    serial=choose_serial(output,args.serial);log('已选模拟器',serial)
    log('配置','读取私有配置；不会输出密钥')
    config=json.loads(args.config.read_text('utf-8')) if args.config.exists() else {}
    token=config.get('token') or prompt_token()
    SECRETS.add(token)
    log('配置','密钥已载入（隐藏）')
    if len(token)<64:
        raise ValueError('Invalid token: use the private server-issued token, not the page URL.')
    if not config.get('token'):
        fd=os.open(args.config,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump({'token':token},f)
        log('配置','已自动保存私有配置；Windows请限制文件仅本人可读，不要上传')
    import threading,struct,websocket
    headers={'Authorization':'Bearer '+token,'X-Publisher-ID':uuid.uuid4().hex}
    log('服务器TLS','检查健康状态，超时5秒；失败请检查代理/防火墙，不要关闭证书校验')
    start_health=time.monotonic()
    with urllib.request.urlopen(SERVER+'/health',timeout=5) as response:json.load(response)
    log('服务器TLS','可信HTTPS成功 '+str(round((time.monotonic()-start_health)*1000))+'ms')
    media=LatestMedia();stop=threading.Event();audio=None
    stats={'frames':0,'sent':0,'audio_sent':0,'last':0.,'capture_error':None,'reconnects':0,'queue_ms':0.,'rtt':0.}
    def heartbeat():
        last_count=0;last_t=time.monotonic()
        while not stop.wait(3):
            now_t=time.monotonic();fps=(stats['frames']-last_count)/(now_t-last_t);last_count=stats['frames'];last_t=now_t
            audio_state=('故障:'+str(audio.error)) if audio and audio.error else (str(audio.chunks)+'块' if audio else '关闭/准备中')
            ago=round(now_t-stats['last'],1) if stats['last'] else '尚无'
            log('心跳',f"截图{fps:.1f}fps 总帧{stats['frames']} 已发{stats['sent']} 音频{audio_state}/已发{stats['audio_sent']} 最近发送{ago}s RTT{stats['rtt']:.0f}ms 丢过期{media.dropped} 覆盖{media.replaced} 队列{stats['queue_ms']:.0f}ms 重连{stats['reconnects']}")
    threading.Thread(target=heartbeat,daemon=True).start()
    def video_loop():
        count=0;start=time.monotonic()
        while not stop.is_set():
            before=time.monotonic()*1000
            try:
                jpeg=capture(adb,serial)
                after=time.monotonic()*1000
                # ADB screencap has no PTS: capture midpoint is an estimate, not exact exposure time.
                stamp=capture_timestamp(before,after)
                if stamp is not None:media.put(1,stamp,jpeg)
                elif count%10==0:log('慢截图丢弃','截图耗时'+str(round(after-before))+'ms，采集中点已超850ms；建议降低模拟器分辨率')
                count+=1;stats['frames']+=1;stats['capture_error']=None
                if count==1:log('截图首帧','JPEG已就绪；耗时'+str(round(after-before))+'ms')
            except Exception as exc:
                detail=error_detail(exc)
                if stats['capture_error']!=detail:log('截图故障',detail+'；1秒后重试')
                stats['capture_error']=detail;stop.wait(1)
            stop.wait(max(0,1/args.fps-(time.monotonic()*1000-before)/1000))
    thread=threading.Thread(target=video_loop,daemon=True)
    try:
        if not args.no_audio:
            audio=EmulatorAudio(adb,serial,headers);audio.media=media;audio.start()
        log('截图线程','开始ADB截图；单次超时10秒，慢帧会丢弃')
        thread.start()
        print('公开转播选定模拟器:',serial,'目标FPS:',args.fps,'；Ctrl+C停止。')
        print('低延迟优先，过期丢弃；ADB画面时间为估计，不承诺实机严格同步/网络一秒上限。')
        sequence=0;backoff=1;clock=None;clock_sampled=0.
        while True:
            ws=None
            try:
                if clock is None or time.monotonic()-clock_sampled>60:
                    clock=sample_clock();clock_sampled=time.monotonic()
                else:log('服务器时钟','重用60秒内单调时钟映射，不重复阻塞采样')
                stats['rtt']=clock.rtt
                log('发布连接','TCP/TLS/WSS握手最多15秒；连接后发送期限0.85秒，与过期队列预算独立')
                ws=open_publisher(headers)
                backoff=1;connected=time.monotonic();log('发布连接','已连接；等待最新音画包')
                while True:
                    if time.monotonic()-connected>60:break # resample clock; bounded periodic reset
                    item=media.take(time.monotonic()*1000)
                    if item is None:time.sleep(.005);continue
                    kind,stamp,data=item;sequence+=1
                    stats['queue_ms']=time.monotonic()*1000-stamp
                    ws.send_binary(struct.pack('>BdI',kind,clock.server(stamp),sequence)+data)
                    stats['sent']+=1;stats['last']=time.monotonic()
                    if kind==2:stats['audio_sent']+=1
            except KeyboardInterrupt:raise
            except Exception as exc:
                stats['reconnects']+=1
                log('网络重连',error_detail(exc)+'；丢弃过期数据，等待'+str(backoff)+'秒')
                stop.wait(backoff);backoff=min(5,backoff*2)
            finally:
                if ws:ws.close()
    finally:
        log('退出','停止采集并关闭发布连接，网页自动清除画面')
        stop.set()
        if audio:audio.close()
        if thread.is_alive():thread.join(timeout=11)

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        log('停止','已收到Ctrl+C')
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        log('启动失败',error_detail(exc))
        if isinstance(exc,ValueError):log('操作提示',str(exc))
        log('排查','请复制最后10行诊断（不要发送密钥/私有配置）。建议Windows终端运行 py emulator_publish.py --verbose')
        if _sys.platform=='win32' and _sys.stdin.isatty() and not os.environ.get('WT_SESSION'):
            input('按回车关闭窗口…')
        raise SystemExit(1)
