#!/bin/bash
set -eu
app=${1:-}
case "$app" in s) name=SunnyPilot;; d) name=DragonPilot;; *) echo "請指定 s 或 d";exit 2;; esac
model=$(tr -d '\000' </sys/firmware/devicetree/base/model)
[[ "$model" = "comma mici" ]] || { echo "無法確認 comma 4，保持原狀"; exit 3; }
v=$(cat /VERSION)
case "$v" in
 18.4) route=native;;
 16|19.6|19.6.10|19.9) route=updater;;
 20.8|20.8.3|20.8-sunnypilot.1|20.8-sunnypilot.2) route=updater.bin;;
 *) echo "AGNOS $v 尚未驗證，保持原狀";exit 4;;
esac
if [[ $app == d && ( $v == 19.6 || $v == 19.9 ) ]]; then route=updater.bin; fi
printf '%s %s %s\n' "$name" "$v" "$route"
