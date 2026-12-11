# rpiota 開機腳本：決定開 slot A 或 B，新系統開不起來就換回來。
# 編譯：mkimage -A arm64 -T script -C none -d boot.cmd boot.scr
#
#   upgrade_available=1 且 bootcount > bootlimit？
#     ├─ 是 ─> slot 換回另一個、清掉旗標 ─> saveenv
#     └─ 否
#   slot a ─> 分割區 2；slot b ─> 分割區 3
#   載入 /boot/Image ─> booti；失敗就 reset（讓 bootcount 累加）

test -n "${slot}" || setenv slot a
test -n "${bootlimit}" || setenv bootlimit 1

if test "${upgrade_available}" = "1"; then
  if test ${bootcount} -gt ${bootlimit}; then
    echo "rpiota: new system did not come up, rolling back"
    if test "${slot}" = "a"; then setenv slot b; else setenv slot a; fi
    setenv upgrade_available 0
    setenv bootcount 0
    saveenv
  fi
fi

if test "${slot}" = "b"; then setenv rootpart 3; else setenv rootpart 2; fi
echo "rpiota: booting slot ${slot}"

# panic=10：核心當掉 10 秒後自己重開
setenv bootargs "root=/dev/mmcblk0p${rootpart} rootwait rw console=ttyS0,115200 console=tty1 panic=10 rpiota.slot=${slot}"

# 裝置樹沿用 Pi 韌體傳給 U-Boot 的那份（fdt_addr）
if load mmc 0:${rootpart} ${kernel_addr_r} /boot/Image; then
  booti ${kernel_addr_r} - ${fdt_addr}
fi

echo "rpiota: boot failed, resetting"
reset
