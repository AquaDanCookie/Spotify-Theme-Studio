#!/usr/bin/env bash
# Installs the Studio from $1 with a throwaway HOME, uses it over HTTP and removes it again.
set -euo pipefail
[ "${GITHUB_ACTIONS:-}" = true ] || { echo "The Studio closes Spotify, so this only runs on GitHub Actions." >&2; exit 1; }

folder="$(cd "$1" && pwd)"
work="$(mktemp -d)"
export HOME="$work/home" XDG_CONFIG_HOME="$work/home/.config" XDG_STATE_HOME="$work/home/.state" XDG_CACHE_HOME="$work/home/.cache"
mkdir -p "$XDG_CONFIG_HOME" "$work/real" "$work/bin"
version=2.46.7
curl -fsSL "https://github.com/spicetify/cli/releases/download/v$version/spicetify-$version-linux-amd64.tar.gz" | tar -xz -C "$work/real"

# "apply" needs a signed-in Spotify client, so it is only logged.
cat > "$work/bin/spicetify" <<EOF
#!/usr/bin/env bash
case " \$* " in *" apply "*) echo "\$*" >> "$work/apply.log"; exit 0 ;; esac
exec "$work/real/spicetify" "\$@"
EOF
printf '#!/bin/sh\necho "$1" > "%s/opened"\n' "$work" > "$work/bin/xdg-open"
chmod +x "$work/bin/"*
export PATH="$work/bin:$PATH"
config="$XDG_CONFIG_HOME/spicetify"
api=http://127.0.0.1:8791

spicetify config inject_css 1 >/dev/null
"$folder/install.sh"
mkdir -p "$config/Themes/Demo"
printf '[Base]\nmain = 121212\ntext = ffffff\n' > "$config/Themes/Demo/color.ini"

"$HOME/.local/bin/spotify-theme-studio" &
for _ in $(seq 40); do curl -fs "$api/api/health" && break; sleep 0.5; done
curl -fs "$api/api/themes" | grep -q '"name": "Demo"'
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -d '{}' "$api/api/restart")" = 403
token="$(curl -fs "$api/" | sed -n 's/.*THEME_STUDIO_TOKEN = "\([^"]*\)".*/\1/p')"
curl -fs -X POST -H "X-Theme-Studio-Token: $token" -d '{"theme":"Demo","scheme":"Base","colors":{"main":"#0a0b0c"}}' "$api/api/apply" | grep -q '"custom": true'
grep -qx 'main = 0a0b0c' "$config/Themes/Demo Custom/color.ini"
grep -Eq '^current_theme *= *Demo Custom$' "$config/config-xpui.ini"
grep -qx apply "$work/apply.log"
sleep 1
grep -q 8791 "$work/opened"

python3 "$HOME/.local/share/spotify-animated-covers/server.py" &
helper=$!
for _ in $(seq 20); do curl -fs http://127.0.0.1:8792/health && break; sleep 0.5; done
curl -fs http://127.0.0.1:8792/health | grep -qx '{"ok": true}'
kill "$helper"
pkill -f "$HOME/.local/share/spotify-theme-studio/server.py"

"$folder/uninstall.sh"
test ! -e "$HOME/.local/share/spotify-theme-studio"
test ! -e "$config/Extensions/appleAnimatedCovers.js"
test -e "$config/Themes/Demo Custom/color.ini"
echo "install, server, helper and uninstall work"
