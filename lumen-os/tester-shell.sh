#!/usr/bin/env bash
# Teste Lumen Shell sans construire d'ISO, sur une session Wayland existante.
# Dépendances : python3-pyqt6 qt6-wayland fonts-inter  ; puis lance :
QT_QPA_PLATFORM=wayland python3 "$(dirname "$0")/config/includes.chroot/usr/lib/lumen/lumen_shell.py"
