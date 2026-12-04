<p align="center">
  <img src="assets/theme-studio-256.png?v=1" width="112" alt="Spotify Theme Studio icon">
</p>

<h1 align="center">Spotify Theme Studio</h1>

<p align="center">
  A local web app for Spicetify that previews your installed Spotify themes,
  edits their colours and applies them, with a switch for Apple Music animated
  album covers.
</p>

<p align="center">
  <img alt="Python" src="https://emblem.xdan.cc/badge.svg?label=python&amp;message=3.10%2B&amp;look=connected&amp;labelColor=%233D3D3D&amp;color=%231ED760&amp;icon=python">
  <img alt="JavaScript" src="https://emblem.xdan.cc/badge.svg?label=javascript&amp;message=ES2020&amp;look=connected&amp;labelColor=%233D3D3D&amp;color=%231ED760&amp;icon=javascript">
  <img alt="Platform" src="https://emblem.xdan.cc/badge.svg?label=platform&amp;message=Linux&amp;look=connected&amp;labelColor=%233D3D3D&amp;color=%231ED760&amp;icon=linux">
  <img alt="License" src="https://emblem.xdan.cc/badge.svg?label=license&amp;message=MIT&amp;look=connected&amp;labelColor=%233D3D3D&amp;color=%231ED760&amp;icon=material-symbols:license">
</p>

<p align="center">
  <img src="docs/screenshot.png?v=2" alt="Spotify Theme Studio with the Spotify You theme and its three colour schemes" width="49%">
  <img src="docs/screenshot-themes.png?v=2" alt="Spotify Theme Studio previewing the Dribbblish Catppuccin Mocha scheme" width="49%">
</p>

---

Spotify Theme Studio runs a small Python server on your own computer and opens
it in your browser. It reads the themes in your Spicetify `Themes` folder, so
you can compare colour schemes before you restart Spotify with one.

## Features

- Lists every installed theme with a small preview drawn from its own colours.
- Shows a live layout preview and the full palette for each colour scheme.
- Lets you edit any colour. Your changes are saved as a separate
  `<Theme> Custom` copy, and the original theme stays as it was.
- Applies a theme with one button: it closes Spotify, runs `spicetify apply` and
  opens Spotify again.
- Switches Apple Music animated album covers on and off.

![Preview, colour schemes and the animated covers switch](docs/preview-and-features.jpg?v=2)

## Recommended theme: Spotify You

[Spotify You](https://github.com/AquaDanCookie/Spotify-You) is the theme this
Studio is built around. It mixes Spotify's layout with Material You-style
surfaces and takes its colours from the album cover that is playing. The
install script below sets it up for you.

## Requirements

- Linux with the Spotify desktop client and [Spicetify](https://spicetify.app).
- Python 3.10 or newer.
- `git`, for the theme install script.
- `ffmpeg` and a systemd user session, for animated covers.

Tested on CachyOS with Spicetify 2.46.7 and Spotify 1.3.8 installed through
`spotify-launcher`. Flatpak and Snap installs have not been tested.

## Install

Download the latest archive from
[Releases](https://github.com/AquaDanCookie/Spotify-Theme-Studio/releases), or
clone the repository:

```bash
git clone https://github.com/AquaDanCookie/Spotify-Theme-Studio.git
cd Spotify-Theme-Studio
./install.sh
```

Open **Spotify Theme Studio** from your app menu, or run `spotify-theme-studio`.
It opens <http://127.0.0.1:8791/>. Closing its terminal window stops the server.

## Install all the Spicetify themes

This sets up the 15 themes from
[spicetify/spicetify-themes](https://github.com/spicetify/spicetify-themes) plus
Spotify You.

### 1. Set up Spicetify

Install Spicetify by following its [documentation](https://spicetify.app/docs/getting-started).
If your Spotify comes from `spotify-launcher`, run Spotify once and sign in so
its `prefs` file exists, then point Spicetify at it:

```bash
spicetify config spotify_path "$HOME/.local/share/spotify-launcher/install/usr/share/spotify"
spicetify config prefs_path "$HOME/.config/spotify/prefs"
spicetify backup apply
```

### 2. Copy the themes

From the Studio folder:

```bash
./scripts/install-themes.sh
```

The script downloads both theme repositories, copies each theme into your
Spicetify `Themes` folder, installs the Spotify You extension, and turns on
`inject_css`, `replace_colors`, `inject_theme_js` and `overwrite_assets`.
Themes you already have are left alone. Use `./scripts/install-themes.sh --update`
to copy newer files over them.

<details>
<summary>Manual commands instead of the script</summary>

These copy over any theme folders with the same names.

```bash
git clone --depth=1 https://github.com/spicetify/spicetify-themes.git
git clone --depth=1 https://github.com/AquaDanCookie/Spotify-You.git
CONFIG="$(dirname "$(spicetify -c)")"
mkdir -p "$CONFIG/Themes" "$CONFIG/Extensions"
for ini in spicetify-themes/*/color.ini; do cp -r "$(dirname "$ini")" "$CONFIG/Themes/"; done
cp -r Spotify-You/SpotifyYou "$CONFIG/Themes/"
cp Spotify-You/Extensions/spotifyYouDynamic.js "$CONFIG/Extensions/"
spicetify config inject_css 1 replace_colors 1 inject_theme_js 1 overwrite_assets 1
spicetify config extensions spotifyYouDynamic.js
spicetify apply
```

</details>

### 3. Finish themes that need more

| Theme | Colour schemes | Extra setup |
| --- | --- | --- |
| Spotify You | 3 | Album colours need `spotifyYouDynamic.js` (the script enables it) |
| Blossom | 1 | None |
| BurntSienna | 1 | Install the [Montserrat](https://fonts.google.com/specimen/Montserrat) font |
| Default | 1 | None |
| Dreary | 6 | Optional: `spicetify config sidebar_config 1` for playlist borders |
| Dribbblish | 19 | Add the config patch below |
| Flow | 5 | None |
| Matte | 10 | None |
| Nightlight | 1 | None |
| Onepunch | 3 | None |
| SharkBlue | 1 | None |
| Sleek | 19 | None |
| StarryNight | 7 | None beyond `inject_theme_js` (the script sets it) |
| text | 24 | None |
| Turntable | 1 | `spicetify config extensions fullAppDisplay.js` |
| Ziro | 16 | None |

**Dribbblish** needs two lines under `[Patch]` in the file `spicetify -c` prints:

```ini
[Patch]
xpui.js_find_8008 = ,(\w+=)32,
xpui.js_repl_8008 = ,${1}56,
```

The patch changes the sidebar row height, so remove the lines if you switch away
from Dribbblish. For Turntable, remove its extension afterwards with
`spicetify config extensions fullAppDisplay.js-`.

### 4. Apply one

Open the Studio, pick a theme and a colour scheme, and press
**Apply & Restart Spotify**. From a terminal, the same thing is:

```bash
spicetify config current_theme Ziro color_scheme rose-pine
spicetify apply
```

## Animated covers

Switch **Animated Covers** on under Client Features. The Studio enables the
`appleAnimatedCovers.js` extension and a background helper on
`127.0.0.1:8792`, then restarts Spotify.

- The helper looks up each album on Apple Music using its album and artist
  names. Those names are sent to Apple.
- When Apple has motion artwork, the helper converts it once to a format
  Spotify can play, and keeps it in `~/.cache/spotify-animated-covers/`.
- It covers the playing album, open album pages and album cards. A new album
  takes a few seconds the first time. Albums without Apple motion artwork stay
  still.
- Lookups use the US store. The helper reads Apple's public web pages, so a
  change on Apple's side can stop it working until it is updated.

## Files

| Path | Purpose |
| --- | --- |
| `~/.local/share/spotify-theme-studio/` | Studio server and web page |
| `~/.local/bin/spotify-theme-studio` | Launcher |
| `~/.local/bin/spotify-spicetify` | Starts Spotify and re-applies Spicetify after updates (installed when `spotify-launcher` is present) |
| `~/.local/share/spotify-animated-covers/` | Animated covers helper |
| `~/.config/systemd/user/spotify-animated-covers.service` | Helper service |

The server listens on `127.0.0.1` only.

## Uninstall

```bash
./uninstall.sh
```

Your themes stay in place.

## Known limitations

- Saving custom colours replaces the previous `<Theme> Custom` copy of that
  theme.
- The community themes are maintained by their own authors. A new Spotify
  release can break one before it is updated.
- Turntable defines no colours, so there is nothing to edit in its palette.

## License

MIT. See [LICENSE](LICENSE). The community themes have their own authors and are
distributed under the licence in their repository.

Spotify is a trademark of Spotify AB, and Apple Music is a trademark of Apple
Inc. This project is not affiliated with Spotify, Apple or the Spicetify project.
