#!/usr/bin/env bash
# 一個指令編出燒錄映像與更新包。在 Linux（含 WSL2）上以一般使用者執行。
#
#   下載 Buildroot ─> 編譯 ─> sdcard.img   ─> build/rpiota-版本.img.zst
#                              rootfs.ext4  ─> build/update-版本.swu
#
# 用法：
#   RPIOTA_VERSION=1.0.0 RPIOTA_SSH_PUBKEY=~/.ssh/id_ed25519.pub bash buildroot/build.sh
#   RPIOTA_BOARD=pi3a RPIOTA_WIFI_SSID=名稱 RPIOTA_WIFI_PASSWORD=密碼 ...（同上）
#
# 環境變數：
#   RPIOTA_VERSION      版本號（必填）
#   RPIOTA_BOARD        cm4（預設）或 pi3a
#   RPIOTA_WIFI_SSID    Wi-Fi 名稱。pi3a 必填（沒有網路孔），cm4 選填
#   RPIOTA_WIFI_PASSWORD  Wi-Fi 密碼（WPA，8～63 字）
#   RPIOTA_WIFI_COUNTRY   國碼，預設 TW
#   RPIOTA_SSH_PUBKEY   root 的 SSH 公鑰檔 ┐ 兩者至少給一個
#   RPIOTA_PASSWORD     root 密碼          ┘ （序列主控台登入需要密碼）
#   RPIOTA_BR_DIR       Buildroot 原始碼，預設 <專案>/build/buildroot
#   RPIOTA_OUTPUT       編譯目錄，預設 <專案>/build/buildroot-output-<板子>
set -euo pipefail

BR_VERSION=2025.02.20
BR_REPO=https://gitlab.com/buildroot.org/buildroot.git

root="$(cd "$(dirname "$0")/.." && pwd)"
external="$root/buildroot"
br=${RPIOTA_BR_DIR:-$root/build/buildroot}
board=${RPIOTA_BOARD:-cm4}
output=${RPIOTA_OUTPUT:-$root/build/buildroot-output-$board}

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = Linux ] || die "Buildroot only builds on Linux (on Windows use WSL2)"
[ "$(id -u)" -ne 0 ] || die "do not run as root"
[[ $root != *" "* ]] || die "project path must not contain spaces: $root"
[[ $root != /mnt/* ]] || die "copy the project into the Linux file system (not /mnt/...)"
# 硬體版本寫進映像和更新包，SWUpdate 靠它擋掉別種板子的更新包
case $board in
  cm4)  hardware=1.0 ;;
  pi3a) hardware=2.0 ;;
  *) die "RPIOTA_BOARD must be cm4 or pi3a" ;;
esac
[ -n "${RPIOTA_VERSION:-}" ] || die "RPIOTA_VERSION is not set"
[[ $RPIOTA_VERSION =~ ^[A-Za-z0-9._+-]{1,64}$ ]] ||
  die "RPIOTA_VERSION may only contain letters, digits and . _ + -, up to 64 characters"
[ -n "${RPIOTA_SSH_PUBKEY:-}${RPIOTA_PASSWORD:-}" ] ||
  die "set RPIOTA_SSH_PUBKEY or RPIOTA_PASSWORD, otherwise you cannot log in"
if [ -n "${RPIOTA_SSH_PUBKEY:-}" ]; then
  [ -f "$RPIOTA_SSH_PUBKEY" ] || die "public key not found: $RPIOTA_SSH_PUBKEY"
  RPIOTA_SSH_PUBKEY=$(realpath "$RPIOTA_SSH_PUBKEY")
fi
# 這幾個字元會被 .config 或 make 解讀
password_banned='["\\$# ]'
if [[ ${RPIOTA_PASSWORD:-} =~ $password_banned ]]; then
  die 'RPIOTA_PASSWORD must not contain spaces, ", \, $ or #'
fi
if [ "$board" = pi3a ] && [ -z "${RPIOTA_WIFI_SSID:-}" ]; then
  die "pi3a has no Ethernet: set RPIOTA_WIFI_SSID and RPIOTA_WIFI_PASSWORD"
fi
RPIOTA_WIFI_COUNTRY=${RPIOTA_WIFI_COUNTRY:-TW}
if [ -n "${RPIOTA_WIFI_SSID:-}" ]; then
  wifi_banned=$'["\n\r]'
  [[ ! $RPIOTA_WIFI_SSID =~ $wifi_banned && ${#RPIOTA_WIFI_SSID} -le 32 ]] ||
    die 'RPIOTA_WIFI_SSID must be at most 32 characters without "'
  password=${RPIOTA_WIFI_PASSWORD:-}
  [[ ! $password =~ $wifi_banned && ${#password} -ge 8 && ${#password} -le 63 ]] ||
    die 'RPIOTA_WIFI_PASSWORD must be 8 to 63 characters without "'
  [[ $RPIOTA_WIFI_COUNTRY =~ ^[A-Z]{2}$ ]] || die "RPIOTA_WIFI_COUNTRY must be two capital letters"
fi
for tool in git make gcc g++ python3 zstd rsync bc cpio unzip file wget; do
  command -v "$tool" >/dev/null || die "please install $tool first"
done

# WSL 會把含空白的 Windows 路徑放進 PATH，Buildroot 不接受
PATH=$(printf '%s' "$PATH" | tr ':' '\n' | grep -v '[[:space:]]' | paste -sd:)
export PATH RPIOTA_VERSION RPIOTA_SSH_PUBKEY=${RPIOTA_SSH_PUBKEY:-}
export RPIOTA_BOARD=$board RPIOTA_HARDWARE=$hardware RPIOTA_WIFI_COUNTRY
export RPIOTA_WIFI_SSID=${RPIOTA_WIFI_SSID:-} RPIOTA_WIFI_PASSWORD=${RPIOTA_WIFI_PASSWORD:-}

if [ ! -d "$br" ]; then
  git clone --depth 1 --branch "$BR_VERSION" "$BR_REPO" "$br"
fi
[ -f "$br/package/swupdate/swupdate.config" ] || die "$br is not a Buildroot source tree"
chmod +x "$external"/board/*.sh

mkdir -p "$output"
cat "$br/package/swupdate/swupdate.config" "$external/board/swupdate.fragment" |
  tr -d '\r' > "$output/swupdate.config"

run_make() { make -C "$br" O="$output" BR2_EXTERNAL="$external" "$@"; }

run_make "rpiota_${board}_defconfig"
if [ -n "${RPIOTA_PASSWORD:-}" ]; then
  printf 'BR2_TARGET_GENERIC_ROOT_PASSWD="%s"\n' "$RPIOTA_PASSWORD" >> "$output/.config"
else
  printf '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set\n' >> "$output/.config"
fi
run_make olddefconfig
run_make

image="$root/build/rpiota-$board-$RPIOTA_VERSION.img.zst"
bundle="$root/build/update-$board-$RPIOTA_VERSION.swu"
mkdir -p "$root/build"
zstd -q -f -T0 "$output/images/sdcard.img" -o "$image"
PYTHONPATH="$root/ota" PYTHONDONTWRITEBYTECODE=1 python3 -m rpiota.swu \
  --rootfs "$output/images/rootfs.ext4" --version "$RPIOTA_VERSION" \
  --hardware "$hardware" --out "$bundle"

printf '\nFlash image: %s\nUpdate file: %s\n' "$image" "$bundle"
