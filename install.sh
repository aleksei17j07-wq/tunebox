#!/usr/bin/env bash
# Ставит Tunebox для текущего пользователя и добавляет его в меню приложений.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
DIR="$PWD"

for tool in python3 ffmpeg; do
  command -v "$tool" >/dev/null || {
    echo "Не найден $tool. Установите:
  Ubuntu/Debian: sudo apt install python3 python3-venv ffmpeg
  Fedora:        sudo dnf install python3 ffmpeg-free
  Arch:          sudo pacman -S python ffmpeg" >&2
    exit 1
  }
done

python3 -m venv .venv
.venv/bin/pip install -q -e .
chmod +x run.sh

APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"
cat >"$APPS/tunebox.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Tunebox
Comment=Плеер: osu! карты, SoundCloud, Spotify
Exec="$DIR/run.sh"
Icon=$DIR/tunebox/static/icon.svg
Categories=AudioVideo;Audio;Player;
Terminal=false
EOF
echo "Готово. Tunebox есть в меню приложений, или запустите $DIR/run.sh"
