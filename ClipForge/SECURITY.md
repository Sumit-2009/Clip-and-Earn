# Security policy

## Supported versions

Only the latest release on `main` gets security fixes.

## Reporting a vulnerability

Please **don't open a public issue**. Report it privately through GitHub's
[Report a vulnerability](../../security/advisories/new) form (Security tab → Advisories). Include
the affected version or commit, steps to reproduce, and the impact. You'll get an acknowledgement as
soon as a maintainer sees it, and a fix or mitigation plan once the report is confirmed.

## Security model

ClipForge Studio is a single-user desktop tool that runs in your browser:

- The API and UI bind to **127.0.0.1 only**, so they aren't reachable from other machines.
- **Host-header guard:** requests whose `Host` isn't `127.0.0.1`/`localhost` get a 403, which blocks
  DNS-rebinding attacks from websites.
- **CORS** only allows the local UI (`http://localhost:3000`, `http://127.0.0.1:3000`).
- There's **no authentication**, by design: anything running on the same machine as your user
  account can use the API, just as it could read your files. Don't expose the ports (no
  port-forwarding or reverse proxy) without adding authentication first.
- **API keys** for optional AI providers live in `data/settings.json` on your disk and are never sent
  to the browser (the API returns them masked).
- Media is served only from paths recorded in the database. Autopilot file access is confined to
  the run's output folder with an extension allow-list.
- URL imports run yt-dlp without cookies or credentials. Imported files are processed by FFmpeg,
  so keep FFmpeg up to date.

Reports about these boundaries, such as a way to read arbitrary files or a CSRF/rebinding bypass,
are especially welcome.
