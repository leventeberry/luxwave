# Security

LuxWave talks to USB hardware and imports theme files from other people, so security reports matter.

**Please report vulnerabilities privately** through
[GitHub's private reporting](https://github.com/leventeberry/luxwave/security/advisories/new),
not in a public issue. You'll get a reply within a week.

Good things to look at: theme packages (`.lxtheme`) — they must never run code or write outside
`~/.config/luxwave/themes`; the udev rules; anything that sends data to hardware.
