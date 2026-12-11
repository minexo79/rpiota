#!/usr/bin/env bash
# Buildroot 打包 rootfs 前執行：把更新服務裝進去。位置對照見 docs/buildroot.md。
# 參數：$1 = rootfs 目錄
# 環境變數：RPIOTA_VERSION、RPIOTA_BOARD、RPIOTA_HARDWARE（必填，build.sh 給）
#           RPIOTA_SSH_PUBKEY（root 的 SSH 公鑰檔）
#           RPIOTA_WIFI_SSID、RPIOTA_WIFI_PASSWORD、RPIOTA_WIFI_COUNTRY
set -euo pipefail

target=$1
ota="$BR2_EXTERNAL_RPIOTA_PATH/../ota"
version=${RPIOTA_VERSION:?RPIOTA_VERSION is not set (use buildroot/build.sh)}
board=${RPIOTA_BOARD:?}
hardware=${RPIOTA_HARDWARE:?}

# SWUpdate 少了任何一項，映像能開機但裝不了更新，所以在這裡擋下來
swupdate_config=$(echo "$BUILD_DIR"/swupdate-*/.config)
for option in UBOOT HASH_VERIFY ZSTD HW_COMPATIBILITY RAW LIBCONFIG; do
  grep -q "^CONFIG_$option=y" "$swupdate_config" || {
    echo "Error: SWUpdate was built without CONFIG_$option" >&2
    exit 1
  }
done

# 複製文字檔，順便去掉 Windows 換行
put() {  # put 來源 目的地
  install -D -m 0644 "$1" "$2"
  sed -i 's/\r$//' "$2"
}

for file in "$ota"/rpiota/*.py; do
  put "$file" "$target/usr/lib/rpiota/rpiota/$(basename "$file")"
done
for file in "$ota"/web/*; do
  put "$file" "$target/usr/lib/rpiota/web/$(basename "$file")"
done
for file in "$ota"/systemd/*.service "$ota"/systemd/*.path; do
  put "$file" "$target/usr/lib/systemd/system/$(basename "$file")"
done
put "$ota/systemd/rpiota.tmpfiles" "$target/usr/lib/tmpfiles.d/rpiota.conf"
put "$ota/systemd/watchdog.conf"   "$target/etc/systemd/system.conf.d/watchdog.conf"
put "$ota/systemd/health.units"    "$target/etc/rpiota/health.units"
put "$ota/udev/99-rpiota.rules"    "$target/usr/lib/udev/rules.d/99-rpiota.rules"
put "$ota/uboot/fw_env.config"     "$target/etc/fw_env.config"
printf '%s\n' "$version" > "$target/etc/rpiota/version"
printf '%s %s\n' "$board" "$hardware" > "$target/etc/hwrevision"

mkdir -p "$target/persistent"
grep -q ' /persistent ' "$target/etc/fstab" ||
  printf '/dev/mmcblk0p4 /persistent ext4 defaults,noatime 0 2\n' >> "$target/etc/fstab"

wants="$target/etc/systemd/system/multi-user.target.wants"
mkdir -p "$wants"
for unit in rpiota-web.service rpiota-apply.path rpiota-commit.service; do
  ln -sf "/usr/lib/systemd/system/$unit" "$wants/$unit"
done
# 只用 swupdate 指令；它自帶的常駐服務要關掉
for unit in swupdate.service swupdate.socket swupdate-progress.service; do
  rm -f "$target"/etc/systemd/system/*.wants/"$unit"
  ln -sf /dev/null "$target/etc/systemd/system/$unit"
done

keys="$target/root/.ssh/authorized_keys"
rm -f "$keys"
if [ -n "${RPIOTA_SSH_PUBKEY:-}" ]; then
  install -d -m 0700 "$target/root/.ssh"
  install -m 0600 "$RPIOTA_SSH_PUBKEY" "$keys"
fi

# Wi-Fi：有給 SSID 才設定。沒給就清掉上次編譯留下的設定
wifi="$target/etc/wpa_supplicant/wpa_supplicant-wlan0.conf"
network="$target/etc/systemd/network/80-wlan0.network"
preset="$target/usr/lib/systemd/system-preset/40-rpiota.preset"
rm -f "$wifi" "$network" "$preset" "$wants/wpa_supplicant@wlan0.service"
if [ -n "${RPIOTA_WIFI_SSID:-}" ]; then
  install -d "$(dirname "$wifi")" "$(dirname "$network")" "$(dirname "$preset")"
  install -m 0600 /dev/null "$wifi"
  cat > "$wifi" <<CONF
country=${RPIOTA_WIFI_COUNTRY:?}
ctrl_interface=/run/wpa_supplicant

network={
	ssid="$RPIOTA_WIFI_SSID"
	psk="${RPIOTA_WIFI_PASSWORD:?}"
	key_mgmt=WPA-PSK
}
CONF
  printf '[Match]\nName=wlan0\n\n[Network]\nDHCP=yes\n' > "$network"
  # Buildroot 的 preset 預設停用 wpa_supplicant@，編號較小的這份優先
  printf 'enable wpa_supplicant@.service wlan0\n' > "$preset"
  ln -sf /usr/lib/systemd/system/wpa_supplicant@.service "$wants/wpa_supplicant@wlan0.service"
fi
