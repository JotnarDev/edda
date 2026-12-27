# Security

Edda writes into your music files and has a login, so security reports are very welcome.

**Please do not open a public issue for a vulnerability.** Use GitHub's private report instead:
[Security → Report a vulnerability](https://github.com/JotnarDev/edda/security/advisories/new). Say which version
(Settings → About), how Edda is reached (LAN, reverse proxy, the internet) and how to reproduce it.

Only the latest release gets fixes. This is a project maintained in spare time: expect an answer within a couple of
weeks.

## Running it safely

- Keep `EDDA_AUTH=password` (the default) unless only you can reach the port.
- To reach it from outside your home, use a VPN or a reverse proxy with HTTPS.
- Try it first with `EDDA_READ_ONLY=true`, and keep a backup of your music.
