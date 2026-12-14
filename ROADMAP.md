# Roadmap

What each version is for and what's planned in it. This is a plan, not a promise: items move between versions
as we learn. When something ships it moves to [CHANGELOG.md](CHANGELOG.md). Ideas and requests:
[Discussions → Ideas](https://github.com/leventeberry/luxwave/discussions/categories/ideas).

Each version is also a [GitHub milestone](https://github.com/leventeberry/luxwave/milestones) with one issue per item.

---

## v0.1.0 — First public beta  *(released)*
Everything that works today (see the changelog). Before tagging, check on real hardware:
- [ ] Every device changes color from All devices, and a device page gives it its own look
- [ ] RAM, keyboard and mouse follow quick color changes (red → off → blue)
- [ ] AIO screen: a live theme, your own picture, a GIF and a video all show (one pipeline now)
- [ ] Theme editor: add each element, drag, Background…, Show on AIO screen, Export/Import
- [ ] Menu: Get help, Support LuxWave, About, Start at login
- [ ] Launcher icon shows; fresh install from the README works

## v0.2.0 — Fan & pump control  *(released, with the new console look)*
Decoded from L-Connect captures (docs/WINDOWS-TODO.md).
- Live fan and pump RPM (also usable on the AIO screen)
- Fan curves per hub port and a pump curve, following CPU or GPU temperature; Quiet / Balanced / Performance presets
- Safety first: minimum speeds, default stays on motherboard control, and the hardware falls back to safe
  speeds if LuxWave stops

## v0.3.0 — Screen editor: building blocks
Make the editor feel like a real design tool.
- Undo / redo (Ctrl+Z / Ctrl+Shift+Z)
- Snapping and alignment guides; align/distribute buttons; arrow keys nudge
- Copy / paste elements (also between themes); group elements
- New elements: rectangle, line, segmented ring, analog clock, history graph (e.g. last 60 s of CPU temp)
- More data: fan and pump RPM, network up/down, disk usage and activity, uptime
- Font picker (use installed fonts; themes can bundle a font)

## v0.4.0 — Screen editor: motion and music
- Animations per element: move, spin, scale, fade, on a loop with easing
- Triggers: "when GPU > 80°, turn red and shake"
- Pages: switch between layouts every N seconds, with transitions
- Now playing: song, artist, album art and progress (any MPRIS player, e.g. Spotify)
- Music visualizer that reacts to whatever audio is playing
- Particles: snow, sparks, stars

## v0.5.0 — Theme packs and sharing
- Theme format v2: adapts to round and square screens of any size (ready for other AIOs)
- Theme packs: a screen theme plus a matching lighting look, applied together
- One-click install links (`luxwave://`) from websites, and a "Get themes" tab in the app
- Theme gallery website (free themes, previews rendered by LuxWave's own renderer)

## v0.6.0 — More hardware
- AUR (when registration reopens), Fedora COPR, Flathub  *(.deb/.rpm/Arch/PyPI packages shipped in v0.1.1)*
- Strimer Wireless effects (breathing, rainbow) and automatic pairing IDs
- AIO screen on Fedora's default ffmpeg (OpenH264 fallback)
- First community-requested devices (from Request support reports)

## v1.0.0 — Stable
- Used on many different PCs with no known serious bugs
- Paid theme marketplace (creators get paid; LuxWave takes a small cut)
- Complete user guide
