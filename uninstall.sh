#!/usr/bin/env bash
# Removes Spotify Theme Studio. Your themes and ~/.local/bin/spotify-spicetify are kept.
set -euo pipefail

share="$HOME/.local/share"
spicetify="$(command -v spicetify || true)"
[ -n "$spicetify" ] || spicetify="$HOME/.spicetify/spicetify"

if command -v systemctl >/dev/null; then
    systemctl --user disable --now spotify-animated-covers.service 2>/dev/null || true
fi

if [ -x "$spicetify" ]; then
    config_dir="$(dirname "$("$spicetify" -c)")"
    if grep -q '^extensions.*appleAnimatedCovers.js' "$config_dir/config-xpui.ini"; then
        "$spicetify" config extensions appleAnimatedCovers.js-
        "$spicetify" apply
    fi
    rm -f "$config_dir/Extensions/appleAnimatedCovers.js"
fi

rm -rf "$share/spotify-theme-studio" "$share/spotify-animated-covers" "${XDG_CACHE_HOME:-$HOME/.cache}/spotify-animated-covers"
rm -f "$HOME/.local/bin/spotify-theme-studio" \
    "$share/applications/spotify-theme-studio.desktop" \
    "$HOME/.config/systemd/user/spotify-animated-covers.service"
command -v systemctl >/dev/null && systemctl --user daemon-reload || true

echo "Spotify Theme Studio was removed."
