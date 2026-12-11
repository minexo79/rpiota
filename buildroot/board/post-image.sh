#!/usr/bin/env bash
# Buildroot 產生 rootfs 後執行：做出 boot.scr、U-Boot 環境、persistent 分割區與 sdcard.img。
set -euo pipefail

board="$BR2_EXTERNAL_RPIOTA_PATH/board"
uboot="$BR2_EXTERNAL_RPIOTA_PATH/../ota/uboot"

tr -d '\r' < "$uboot/boot.cmd" > "$BINARIES_DIR/boot.cmd"
"$HOST_DIR/bin/mkimage" -A arm64 -T script -C none \
  -d "$BINARIES_DIR/boot.cmd" "$BINARIES_DIR/boot.scr"

# 出廠環境 = U-Boot 預設值 ＋ uboot.env；同名的取後面那個
tr -d '\r' < "$uboot/uboot.env" > "$BINARIES_DIR/rpiota.env"
awk -F= 'NF > 1 { if (!($1 in line)) key[++n] = $1; line[$1] = $0 }
         END { for (i = 1; i <= n; i++) print line[key[i]] }' \
  "$TARGET_DIR/etc/u-boot-initial-env" "$BINARIES_DIR/rpiota.env" > "$BINARIES_DIR/env.txt"
"$HOST_DIR/bin/mkenvimage" -r -s 0x20000 -o "$BINARIES_DIR/uboot-env.bin" "$BINARIES_DIR/env.txt"

rm -f "$BINARIES_DIR/persistent.ext4"
truncate -s 512M "$BINARIES_DIR/persistent.ext4"
"$HOST_DIR/sbin/mkfs.ext4" -q -F -L persistent "$BINARIES_DIR/persistent.ext4"

files=()
for file in "$BINARIES_DIR"/*.dtb "$BINARIES_DIR"/rpi-firmware/* \
            "$BINARIES_DIR/u-boot.bin" "$BINARIES_DIR/boot.scr"; do
  files+=("${file#"$BINARIES_DIR"/}")
done
boot_files=$(printf '\\t\\t\\t"%s",\\n' "${files[@]}")
sed "s|#BOOT_FILES#|${boot_files}|" "$board/genimage.cfg.in" > "$BINARIES_DIR/genimage.cfg"

root_tmp=$(mktemp -d)
trap 'rm -rf "$root_tmp"' EXIT
rm -rf "$BUILD_DIR/genimage.tmp"
genimage --rootpath "$root_tmp" --tmppath "$BUILD_DIR/genimage.tmp" \
  --inputpath "$BINARIES_DIR" --outputpath "$BINARIES_DIR" \
  --config "$BINARIES_DIR/genimage.cfg"
