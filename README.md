# transfer

mkdir -p config/archives && echo "deb http://security.debian.org/debian-security trixie-security main contrib non-free-firmware" > config/archives/security.list.chroot && sed -i 's|--apt-recommends false \\|--apt-recommends false --security false \\|' build-iso.sh && grep -n "security" build-iso.sh
