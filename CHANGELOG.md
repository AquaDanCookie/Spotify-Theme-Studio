# Changelog

## [0.2.0] (2026-12-28)

### Added

- Windows support. The Windows zip includes Python, and `install.cmd` adds the Studio to the Start menu without administrator rights.
- The Studio closes and restarts Spotify on Windows, and explains what to do when only the Microsoft Store version of Spotify is installed.
- Animated covers on Windows. The helper runs without a window and starts at sign-in while the switch is on. It needs `ffmpeg`.
- `scripts\install-themes.cmd` installs the community themes and Spotify You on Windows, without `git`.
- Windows commands next to the Linux ones in the guide for installing all the Spicetify themes.

### Changed

- Releases now have two downloads, one for Linux and one for Windows. On Linux the app works as it did in 0.1.1.

The Windows version was tested in GitHub's Windows runner with stand-ins for Spotify and `spicetify apply`. Applying a theme to a real Spotify client on Windows has not been tested.

## [0.1.1] (2026-12-04)

### Changed

- Updated the screenshots and install guide for Spotify You's three colour schemes. Its vibrant colours are now the main `Spotify You` scheme. The app itself is unchanged from 0.1.0.

## [0.1.0] (2026-12-04)

### Added

- Preview every installed Spicetify theme and colour scheme, then apply it with one button.
- Edit colours from the preview. The Studio saves them as a separate custom copy.
- Switch Apple Music animated album covers on or off.
- A guide and script for installing the Spicetify community themes.
