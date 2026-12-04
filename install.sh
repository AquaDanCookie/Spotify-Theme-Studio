#!/usr/bin/env bash
# Installs Spotify Theme Studio for the current user.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
share="$HOME/.local/share"
bin="$HOME/.local/bin"
studio="$share/spotify-theme-studio"
helper="$share/spotify-animated-covers"
units="$HOME/.config/systemd/user"

command -v python3 >/dev/null || { echo "python3 is required." >&2; exit 1; }
spicetify="$(command -v spicetify || true)"
[ -n "$spicetify" ] || spicetify="$HOME/.spicetify/spicetify"
if [ ! -x "$spicetify" ]; then
    echo "Spicetify was not found. Install it from https://spicetify.app first." >&2
    exit 1
fi
config_dir="$(dirname "$("$spicetify" -c)")"

mkdir -p "$studio/web" "$bin" "$share/applications" "$helper" "$config_dir/Extensions" "$units"
cp "$here/server.py" "$studio/"
cp "$here"/web/* "$studio/web/"
install -m 755 "$here/bin/spotify-theme-studio" "$bin/spotify-theme-studio"

if command -v spotify-launcher >/dev/null; then
    wrapper="$bin/spotify-spicetify"
    if [ -f "$wrapper" ] && ! cmp -s "$here/bin/spotify-spicetify" "$wrapper"; then
        cp "$wrapper" "$wrapper.bak"
        echo "Saved your previous $wrapper as $wrapper.bak"
    fi
    install -m 755 "$here/bin/spotify-spicetify" "$wrapper"
fi

if command -v konsole >/dev/null; then
    exec_line="konsole --hold --separate -e $bin/spotify-theme-studio"
    terminal=false
else
    exec_line="$bin/spotify-theme-studio"
    terminal=true
fi
cat > "$share/applications/spotify-theme-studio.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Spotify Theme Studio
GenericName=Spotify Theme Editor
Comment=Preview and apply Spotify themes
Exec=$exec_line
Icon=$studio/web/favicon-256.png
Terminal=$terminal
Categories=AudioVideo;
Keywords=Spotify;Spicetify;Theme;Color;
StartupNotify=true
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$share/applications" || true

# Animated covers stay off until you switch them on in the Studio.
cp "$here/animated-covers/server.py" "$helper/"
cp "$here/animated-covers/appleAnimatedCovers.js" "$config_dir/Extensions/"
cp "$here/animated-covers/spotify-animated-covers.service" "$units/"
if command -v systemctl >/dev/null; then
    systemctl --user daemon-reload || true
    systemctl --user try-restart spotify-animated-covers.service || true
fi
command -v ffmpeg >/dev/null || echo "Install ffmpeg to use animated covers."
if grep -q '^extensions.*appleAnimatedCovers.js' "$config_dir/config-xpui.ini"; then
    echo "Animated covers are enabled: run 'spicetify apply' to load the new extension."
fi

echo "Installed. Open Spotify Theme Studio from your app menu, or run $bin/spotify-theme-studio"
