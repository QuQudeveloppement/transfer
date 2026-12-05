#!/usr/bin/env bash
# Construit l'ISO Lumen OS (Debian stable minimal + Lumen Shell).
# À lancer en root sur Debian/Ubuntu :  sudo ./build-iso.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Lance ce script avec sudo."; exit 1; }
apt-get update && apt-get install -y live-build debootstrap squashfs-tools xorriso
cd "$(dirname "$0")"
WORK=build; rm -rf "$WORK"; mkdir "$WORK"
cp -r config "$WORK/config-src"
cd "$WORK"
lb config \
  --distribution trixie --architectures amd64 \
  --archive-areas "main contrib non-free-firmware" \
  --binary-images iso-hybrid --debian-installer none \
  --apt-recommends false \
  --iso-application "Lumen OS" --iso-volume "LUMEN_OS" \
  --bootappend-live "boot=live components quiet splash username=lumen locales=fr_FR.UTF-8 keyboard-layouts=fr timezone=Europe/Paris"
cp -r config-src/* config/
lb build 2>&1 | tee build.log
mv live-image-amd64.hybrid.iso ../lumen-os.iso
echo "ISO prête : lumen-os.iso  (teste-la dans VirtualBox/QEMU avec accélération 3D)"
