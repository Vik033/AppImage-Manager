# Security

AppImage Manager handles executable files and writes menu entries, so security matters here.

- **Report a vulnerability** privately through GitHub: *Security → Report a vulnerability* on this repository.
  Please do not post details in a public issue first.
- What the app does on its own: it reads files you choose, writes to `~/.local/share/applications`, your icon
  folder and the install folder you pick, and, only when you click *Check for updates* or *Update*, contacts
  the update servers named inside your AppImages (https only, checked against the published fingerprint).
- It runs code from an AppImage only in the optional *Read details from the app…* step (the file's own
  extractor), after you confirm.
