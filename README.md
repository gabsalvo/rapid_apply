# Rapid Apply

Generate a **tailored CV + cover letter + cold email** for a job application from
one command — or a small desktop GUI. Pure templating: your content lives in one
config file and is rendered into LaTeX (Computer Modern) and compiled to PDF. No
AI calls at run time, nothing sent anywhere.

- **Two (or more) CV variants** from the same content — only the summary and the
  order of experience entries change between them.
- **Per-application tailoring** — a required "detail" keeps every application
  specific; editable summary; per-entry bullets with reusable presets; a longer,
  role-aware cover letter with an optional custom paragraph or a fully free-form
  body; a generated or free-form cold email.
- **Saved & reusable** — per-company settings persist and reload; named bullet
  presets are shared across companies.

> The repo ships with example content for a fictional "Alex Rivera". Edit
> `config.py` (or use the in-app **Edit content…** editor) to make it yours.

## Why I built this

Well, who's not going through the struggle of just getting their own resume out? Most likely what I found out being more effective is simply to reach out to individuals via email, with a sober cv, an honest cover letter and a simple email. This is not merely a project I would add to my experiences and it has not born as such but I think that software must be democratized and free, despite AI usage is kind of accessible. Work, ideas and tools, should be for everyone, regardless. The idea is to start build more, release more of the custom tools i have and write way more. That's why I also started domoroshi.tech, my newsletter. Enough SaaS, enough Cloud subscriptions. More humans, more righteousness.

## Folder layout

```
.
├── gui.py                   # desktop GUI (no flags) — recommended
├── apply.py                 # CLI + the shared engine
├── config.py                # YOUR content (edit this)
├── templates/
│   ├── cv.tex               # CV layout
│   ├── cover_letter.tex     # cover-letter layout (prose lives in config.py)
│   └── cold_email.txt       # cold-email layout (pieces live in config.py)
├── output/                  # generated per company: output/<Company>/ (gitignored)
├── content.json             # your content from the in-app editor (gitignored, optional)
├── user_presets.json        # your saved bullet presets (gitignored, auto-created)
├── LICENSE                  # MIT
└── README.md
```

## Requirements

- **Python 3** — standard library only (no `pip install`). The GUI uses Tkinter
  (bundled with python.org / macOS Python; on some Linux distros install
  `python3-tk` / `python3-tkinter`).
- **LaTeX** providing `pdflatex` (packages: `extarticle`, `titlesec`, `enumitem`,
  `hyperref`, `geometry`, `parskip`, `xcolor` — all standard).
  - Debian/Ubuntu: `sudo apt install texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended`
  - Fedora: `sudo dnf install texlive-scheme-medium`
  - macOS: MacTeX (or BasicTeX); Windows: MiKTeX (`winget install MiKTeX.MiKTeX`).

> Without `pdflatex` the tools still write the `.tex` files and the cold email and
> tell you LaTeX is missing — so nothing is lost.

## Quick start

```bash
# 1. make it yours — either edit config.py, or use the GUI's "Edit content…" button
$EDITOR config.py

# 2a. GUI
python3 gui.py

# 2b. or CLI
python3 apply.py --company "ACME" --role data \
    --detail "their real-time analytics platform" --manager "Jane Smith"
```

Everything lands in `output/<Company>/`: `<Name>_CV.pdf`,
`<Name>_Cover_Letter.pdf`, `Cold_Email.txt` (also printed), the `.tex` sources,
and `application.json` (your saved settings for that company).

## GUI

Four tabs, same engine as the CLI:

- **Application** — Company, Role, Detail, optional Manager and Role-title override.
- **CV content** — "CV only" toggle; editable **Summary**; one **editable box per
  experience entry** prefilled with its default bullets. Each entry has a **preset
  dropdown** (built-ins from `config.py` plus your own), **Save as…** to name the
  current box as a reusable preset, and **Del** to remove one of yours.
- **Cover letter** — "Longer body" toggle, an optional **Custom paragraph**, and a
  **Full body (free-form)** box that replaces the whole assembled body.
- **Cold email** — blank = generated; type to use your own verbatim.

**Generate** streams progress to the log; **Open output folder** opens the
results; **Load saved** pulls a company's saved settings back in to tweak.

**Edit content…** opens a structured editor (Personal, Roles, Experience,
Education, Skills) so you can add/remove items without touching code — no Python
needed. It saves to `content.json`, which overrides `config.py`; **restart the
app** for changes to take effect. Delete `content.json` to fall back to
`config.py`.

## CLI flags

| Flag | Required | Meaning |
|---|---|---|
| `--company` | yes | Company name (also the output folder). |
| `--role` | yes | Which variant — the keys of `ROLE_TITLES` in `config.py`. |
| `--detail` | yes\* | One genuine phrase about the company. |
| `--manager` | no | Greeting name for the cover letter & cold email. |
| `--role-title` | no | Override the role title woven into the summary + letter. |
| `--cv-only` | no | Build only the CV (`--detail` not needed). |
| `--profile` | no | Override the CV summary (`{role}` allowed). |
| `--cover-custom` | no | Extra cover-letter paragraph. |
| `--short-letter` | no | Drop the extra substance paragraph. |
| `--no-save` | no | Don't write `application.json`. |

\* not required with `--cv-only`. Per-entry bullet editing and free-form
letter/email bodies live in the GUI.

## Placeholders (brackets you can copy-paste)

Several free-form fields accept `{...}` placeholders filled per application. Copy
these straight into the matching box:

- **Summary** (CV) — `{role}`:
  ```
  {role} who ships reliable services from schema to deployment.
  ```
- **Cover-letter custom paragraph / full body** — `{company} {role} {detail} {name}`:
  ```
  What draws me to {company} is {detail}, and a {role} is exactly where I do my best work.
  ```
- **Cold email** — `{company} {role} {detail} {manager} {name}`:
  ```
  Hi {manager}, I'm {name} — keen on the {role} role at {company} because of {detail}.
  ```

`{role}` is the role title (or your `--role-title` override). Placeholders are
escaped safely, so type normal text (`&`, `%`, etc. are fine).

## Editing your content (`config.py`)

Plain data, no logic:

- `PERSONAL` — name, contacts, location line. Output filenames and signatures
  follow your name automatically.
- `ROLE_TITLES` — define your variants here (the keys become `--role` choices).
- `PROFILES` — the summary per variant; `{role}` is woven into the first sentence.
- `EXPERIENCE` — each entry's role/tag/company/location/dates/bullets, plus
  optional `bullet_presets` ({name: [bullets]}) shown in the GUI dropdown.
- `EXPERIENCE_ORDER` — per-variant ordering (the main difference between variants).
- `EDUCATION` — degrees; `**bold**` inside `details` for inline labels.
- `SKILLS` — grouped `(label, items)`.
- `COVER_LETTER` — role-aware cover-letter prose (LaTeX-ready: `---`, `\&`).
- `COLD_EMAIL` — the one-liners that fill the cold-email template.

Write plain text in `PERSONAL`/`PROFILES`/`EXPERIENCE`/`SKILLS` — escaping,
en-dashes (` - `), and bar separators (` | `) are handled for you. To change the
**layout**, edit the files in `templates/`.

## Contributing

Contributions are welcome — this is open source (MIT). Open an issue for bugs or
ideas, or send a pull request. Good first contributions: new LaTeX template
themes, extra example content, or packaging (a `pyproject.toml`, a release).

## Author

Built by **Gabriele Salvo**.

- 🌐 Website: [gabsalvo.com](https://gabsalvo.com)
- 📰 Newsletter: [domoroshi.tech](https://domoroshi.tech)

## License

MIT — free to use, modify, and share. See [LICENSE](LICENSE).
