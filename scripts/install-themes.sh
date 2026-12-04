#!/usr/bin/env bash
# Copies the Spicetify community themes and Spotify You into your Themes folder.
# Existing theme folders are kept; run with --update to copy over them.
set -euo pipefail

update=false
[ "${1:-}" = "--update" ] && update=true

spicetify="$(command -v spicetify || true)"
[ -n "$spicetify" ] || spicetify="$HOME/.spicetify/spicetify"
if [ ! -x "$spicetify" ]; then
    echo "Spicetify was not found. Install it from https://spicetify.app first." >&2
    exit 1
fi
command -v git >/dev/null || { echo "git is required." >&2; exit 1; }
config_dir="$(dirname "$("$spicetify" -c)")"
themes_dir="$config_dir/Themes"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git clone --quiet --depth=1 https://github.com/spicetify/spicetify-themes.git "$work/community"
git clone --quiet --depth=1 "${SPOTIFY_YOU_REPO:-https://github.com/AquaDanCookie/Spotify-You.git}" "$work/spotify-you"

mkdir -p "$themes_dir" "$config_dir/Extensions"

copy_theme() {
    local source="$1" name="$2"
    if [ -d "$themes_dir/$name" ] && ! $update; then
        echo "kept    $name"
        return
    fi
    mkdir -p "$themes_dir/$name"
    cp -r "$source/." "$themes_dir/$name/"
    echo "copied  $name"
}

for source in "$work"/community/*/; do
    name="$(basename "$source")"
    case "$name" in _*) continue ;; esac
    [ -f "$source/color.ini" ] && copy_theme "$source" "$name"
done
copy_theme "$work/spotify-you/SpotifyYou" SpotifyYou
cp "$work/spotify-you/Extensions/spotifyYouDynamic.js" "$config_dir/Extensions/"

# theme.js and asset folders (Dribbblish, StarryNight, Turntable) need these flags.
"$spicetify" config inject_css 1 replace_colors 1 inject_theme_js 1 overwrite_assets 1
"$spicetify" config extensions spotifyYouDynamic.js

echo "Done. Open Spotify Theme Studio, pick a theme and press Apply."
