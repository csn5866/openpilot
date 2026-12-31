#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
trap 'echo "換裝未完成，請保留畫面及備份，勿反覆執行（步驟 $LINENO）" >&2' ERR
stop(){ echo "停止：$*" >&2; exit 1; }
cd /data
p=/data/params/d
readval(){ cat "$p/$1" 2>/dev/null || true; }
check(){
 [[ "$(readval IsOffroad)" = 1 && "$(readval IsOnroad)" != 1 && "$(readval IsEngaged)" = 0 ]] || stop "請確認已離車且未啟用駕駛"
 [[ "$(readval UpdateAvailable)" != 1 && "$(readval UpdaterState)" =~ ^(idle|)$ ]] || stop "原程式有更新待處理"
 [[ "$(abctl --boot_slot)" = "$slot" && "$(cat /VERSION)" = "$version" ]] || stop "系統狀態改變"
}
exec 9>/data/.c4tw-install.lock
flock -n 9 || stop "已有安裝程序"
[[ -d openpilot && ! -L openpilot && -x continue.sh && ! -L continue.sh ]] || stop "僅供已安裝並可 SSH 的 comma 4"
cmp -s continue.sh <(printf '#!/usr/bin/env bash\n\ncd /data/openpilot\nexec ./launch_openpilot.sh\n') || grep -Eq '^exec (\./|/data/openpilot/)launch_openpilot.sh$' continue.sh || stop "啟動方式不符"
version=$(cat /VERSION)
slot=$(abctl --boot_slot)
[[ $slot = _a || $slot = _b ]] || stop "無法確認啟動槽"
[[ "$(tr -d '\000' </sys/firmware/devicetree/base/model)" = 'comma mici' ]] || stop "只供 comma 4"
case "$version" in 16|18.4|19.6|19.6.10|19.9|20.8|20.8.3|20.8-sunnypilot.1|20.8-sunnypilot.2) ;; *) stop "未知 AGNOS $version，保留原程式";; esac
target=7bd224efc9a89b63bbeabe828ffc8c7e88e1082c
if [[ "$(git -C openpilot rev-parse HEAD 2>/dev/null || true)" = "$target" ]];then echo "已是本次 SunnyPilot 測試版";exit 0;fi
check
[[ $(df -Pk . |awk 'END{print $4}') -gt 8388608 ]] || stop "至少需要 8 GiB 可用空間"
sudo -n true || stop "無法授權重啟"
echo "AGNOS $version $slot → SunnyPilot 2026.002.005 / 18.4，正在下載"
r=$(mktemp -d /data/tw-sunny.XXXXXXXX)
echo "保留目錄 $r"
GIT_TERMINAL_PROMPT=0 git clone --quiet --depth 1 --single-branch -b s https://github.com/csn5866/openpilot.git "$r/app" || stop "下載失敗，原程式未移動"
[[ "$(git -C "$r/app" rev-parse HEAD)" = "$target" ]] || stop "下載版本有變，保留原程式"
git -C "$r/app" fsck --no-dangling
[[ -f "$r/app/prebuilt" && -x "$r/app/selfdrive/pandad/pandad" && -x "$r/app/system/camerad/camerad" && -x "$r/app/system/loggerd/loggerd" ]] || stop "預編譯套件不完整"
echo "1aa3cdbf797cd2f9324c08344685996065f5518bca3bc7640a83670c002ea703  $r/app/panda/board/obj/panda_h7.bin.signed" | sha256sum -c -
t="$r/app/system/hardware/tici"
[[ -x $r/app/launch_openpilot.sh && -x $t/updater.bin && -x $t/updater && -x $t/agnos.py && ! -e $r/app/.overlay_init ]] || stop "套件不完整"
if [[ "$version" != 18.4 ]];then
 echo '檢查 18.4 系統下載來源'
 python3 -IB - "$t/agnos.json" <<'PY'
import json,sys,urllib.request
for part in json.load(open(sys.argv[1])):
 with urllib.request.urlopen(urllib.request.Request(part['url'],method='HEAD'),timeout=15) as res:
  if res.status!=200:raise RuntimeError(part['name'])
PY
fi
check
tar -cf "$r/settings.tar" continue.sh params || stop "設定正在變動，未換裝"
tar -tf "$r/settings.tar" >/dev/null
sha256sum "$r/settings.tar" >"$r/SHA256"
check
python3 -IB - "$r/app" <<'PY'
import os,sys,tempfile,ctypes
from pathlib import Path
p=Path('/data/params/d')
def val(k):return (p/k).read_bytes() if (p/k).exists() else None
def safe():
 if val('IsOffroad')!=b'1' or val('IsOnroad')==b'1' or val('IsEngaged')!=b'0' or val('UpdateAvailable')==b'1':raise RuntimeError('狀態改變')
safe()
fn=ctypes.CDLL(None,use_errno=True).renameat2
cfg={'OpenpilotEnabledToggle':b'0','Mads':b'0','dp_lat_alka':b'0','LanguageSetting':b'zh-CHT'}
for k,v in cfg.items():
 with tempfile.NamedTemporaryFile(dir=p,delete=False) as f:
  f.write(v);f.flush();os.fsync(f.fileno())
 os.replace(f.name,p/k)
os.sync()
safe()
if any(val(k)!=v for k,v in cfg.items()):raise RuntimeError('設定未生效')
if fn(-100,b'/data/openpilot',-100,os.fsencode(sys.argv[1]),2):raise OSError(ctypes.get_errno(),'交換失敗，原程式保留')
os.sync()
PY
echo "舊程式保留於 $r/app。即將重啟，請保持供電，等待更新與編譯。"
sudo -n systemctl reboot
