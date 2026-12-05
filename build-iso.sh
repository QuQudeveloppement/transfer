#!/usr/bin/env bash
# Construit l'ISO Lumen OS (Debian 13 minimal + Lumen Shell).
# Usage : sudo ./build-iso.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Lance ce script avec sudo."; exit 1; }
cd "$(dirname "$0")"
RACINE="$(pwd)"

LIBRE=$(df --output=avail -BG . | tail -1 | tr -dc '0-9')
[ "$LIBRE" -ge 12 ] || { echo "Il faut au moins 12 Go libres (il y en a $LIBRE)."; exit 1; }

apt-get update
apt-get install -y git debootstrap squashfs-tools xorriso live-build debian-archive-keyring

# Version récente de live-build (celle de Debian), car celle de Mint/Ubuntu est trop ancienne.
LB_SRC="$RACINE/.live-build-src"
if [ ! -d "$LB_SRC/.git" ]; then
  git clone --depth 1 https://salsa.debian.org/live-team/live-build.git "$LB_SRC"
fi
export LIVE_BUILD="$LB_SRC"
export PATH="$LB_SRC/frontend:$LB_SRC/scripts/build:$PATH"
echo "live-build utilisé : $(command -v lb)"

umount -R build/chroot 2>/dev/null || true
[ -d build/cache ] && mv build/cache .lb-cache
rm -rf build
mkdir build
[ -d .lb-cache ] && mv .lb-cache build/cache
cp -r config build/config-src
cd build

MIROIR=http://deb.debian.org/debian
lb config \
  --distribution trixie --architectures amd64 \
  --archive-areas "main contrib non-free-firmware" \
  --mirror-bootstrap "$MIROIR" --mirror-chroot "$MIROIR" --mirror-binary "$MIROIR" \
  --binary-images iso-hybrid --debian-installer none \
  --apt-recommends false --security false \
  --firmware-chroot false --firmware-binary false --initsystem systemd \
  --iso-application "Lumen OS" --iso-volume "LUMEN_OS" \
  --bootappend-live "boot=live components quiet splash username=lumen locales=fr_FR.UTF-8 keyboard-layouts=fr timezone=Europe/Paris"

cp -r config-src/* config/
mkdir -p config/archives
echo "deb http://security.debian.org/debian-security trixie-security main contrib non-free-firmware" > config/archives/security.list.chroot

lb build 2>&1 | tee build.log

ISO=$(find . -maxdepth 1 -name "*.iso" | head -1)
[ -n "$ISO" ] || { echo "Pas d'ISO produite, regarde build/build.log"; exit 1; }
mv "$ISO" ../lumen-os.iso
chown "${SUDO_USER:-root}" ../lumen-os.iso
echo
echo "ISO prête : $(cd .. && pwd)/lumen-os.iso"
