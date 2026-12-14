# Packaging

Every push builds all packages in CI (`.github/workflows/packages.yml`), **installs each one on its distro and runs
it**. Pushing a tag `vX.Y.Z` builds them again and attaches them to the GitHub release (`release.yml`).

| Package | Built from | Layout |
|---|---|---|
| `.deb` (Ubuntu 24.04, Debian 13) | `packaging/deb/build.sh` | app + its Python libraries in `/usr/lib/luxwave` |
| `.rpm` (Fedora) | `packaging/rpm/luxwave.spec` | same |
| Arch `.pkg.tar.zst` | `packaging/arch/PKGBUILD` | same |
| PyPI `luxwave-rgb` | `pyproject.toml` | normal Python package (`pipx install --system-site-packages luxwave-rgb`) |
| AUR `luxwave` | `packaging/aur/PKGBUILD` | normal Arch Python package, `python-openrgb` from the AUR |

The `.deb`/`.rpm`/Arch packages carry their own copies of `openrgb-python`, `hidapi` and `pyusb` (via
`packaging/stage.sh`), so they only depend on official distro packages. `hidapi` contains compiled code for one
Python version, so each package is built on the distro release it's for and pins that Python version.

**Releasing:** bump the version in `luxwave/__init__.py`, `pyproject.toml`, `packaging/rpm/luxwave.spec`,
`packaging/*/PKGBUILD` and the metainfo `<releases>`, move CHANGELOG "Unreleased" to the new version, then
`git tag -a vX.Y.Z -m ... && git push origin vX.Y.Z`. A test fails if any of these disagree.

## One-time setup (needs the maintainer's accounts)

### PyPI (trusted publishing — no password or token stored anywhere)
1. Create an account on pypi.org and turn on 2FA.
2. Account → Publishing → **Add a new pending publisher**: PyPI project `luxwave-rgb`, owner `leventeberry`,
   repository `luxwave`, workflow `release.yml`, environment `pypi`.
3. The next release tag uploads automatically. (Until then the `pypi` job fails; the GitHub release is unaffected.)

### Fedora COPR (`sudo dnf copr enable <you>/luxwave && sudo dnf install luxwave`)
1. Log in at copr.fedorainfracloud.org (Fedora account) → New project `luxwave`, chroots: current Fedora releases
   (x86_64). Under *Other options*, tick **Enable internet access during builds** (the spec installs the app's
   Python libraries with pip).
2. Packages → New package → **SCM**: clone URL `https://github.com/leventeberry/luxwave`, spec file
   `packaging/rpm/luxwave.spec`, build SRPM with `rpkg`. Optionally enable the webhook so each tag rebuilds.

### AUR (`yay -S luxwave`) — registration is paused on the AUR as of Dec 2026
1. Create an account on aur.archlinux.org and add your SSH public key.
2. `git clone ssh://aur@aur.archlinux.org/luxwave.git`, copy `packaging/aur/PKGBUILD` and `packaging/luxwave.install`
   in, set `sha256sums` (`updpkgsums`), `makepkg --printsrcinfo > .SRCINFO`, commit and push.
