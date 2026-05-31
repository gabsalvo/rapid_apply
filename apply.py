#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
apply.py — assemble a tailored CV + cover letter + cold email from one command.

Pure templating: no AI calls at run time. Content lives in config.py; the LaTeX
look-and-feel lives in templates/. This script picks the right CV variant, fills
the templates, compiles the PDFs with pdflatex, prints + saves the cold email,
and drops everything into output/<company>/.

Usage:
    python3 apply.py --company "ACME" --role data \\
        --detail "their real-time analytics platform" --manager "Jane Smith"

Run `python3 apply.py --help` for all flags.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import config

SCRIPT_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = SCRIPT_DIR / "templates"
OUTPUT_ROOT = SCRIPT_DIR / "output"
CONTENT_FILE = SCRIPT_DIR / "content.json"


def load_content():
    """User content saved from the editor (content.json), or None to fall back
    to the config.py defaults."""
    if CONTENT_FILE.exists():
        try:
            return json.loads(CONTENT_FILE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None
    return None


def save_content(data):
    """Persist edited content. Takes effect on the next launch (overrides config.py)."""
    CONTENT_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# Content comes from content.json if present (edited in the GUI), else config.py.
CFG = load_content() or config.CONFIG


# --------------------------------------------------------------------------- #
# LaTeX helpers
# --------------------------------------------------------------------------- #
_SPECIAL = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_SPECIAL_RE = re.compile("|".join(re.escape(k) for k in _SPECIAL))


def L(s):
    """Escape a plain-text string for safe use in LaTeX, and turn typographic
    characters (en/em dashes, middle dot, bar separators) into robust LaTeX."""
    s = "" if s is None else str(s)
    s = _SPECIAL_RE.sub(lambda m: _SPECIAL[m.group()], s)  # single pass, no re-escaping
    s = s.replace("—", "---").replace("–", "--")           # em / en dash
    s = s.replace(" - ", " -- ")                            # plain hyphen ranges -> en dash
    s = s.replace("·", r"\textperiodcentered{}")
    s = s.replace("•", r"\textbullet{}")
    s = s.replace(" | ", r" \,|\, ")                        # thin-spaced bar separators
    return s


def Lb(s):
    """Like L(), but also converts **bold** markup into \\textbf{...}."""
    s = L(s)
    return re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", s)


def fill_escaped(text, values):
    """Substitute {key} markers in plain text and LaTeX-escape everything —
    both the literal text and the substituted values. Unknown keys are kept."""
    parts = re.split(r"\{(\w+)\}", text)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 0:
            out.append(L(part))
        else:
            out.append(L(values[part]) if part in values else L("{%s}" % part))
    return "".join(out)


def fill(template, mapping):
    """Replace <<TOKEN>> placeholders in a template string."""
    out = template
    for key, value in mapping.items():
        out = out.replace("<<%s>>" % key, value)
    return out


# --------------------------------------------------------------------------- #
# CV section builders
# --------------------------------------------------------------------------- #
def build_contact():
    p = CFG["personal"]
    parts = [
        r"\href{mailto:%s}{%s}" % (p["email"], L(p["email"])),
        L(p["phone"]),
        r"\href{%s}{%s}" % (p["website_url"], L(p["website"])),
        r"\href{%s}{%s}" % (p["linkedin_url"], L(p["linkedin_label"])),
        r"\href{%s}{%s}" % (p["github_url"], L(p["github_label"])),
    ]
    return r" \,|\, ".join(parts)


def all_experience_entries():
    """[(id, "Role — Company", presets), ...] in a stable order, for the GUI to
    render per-entry bullet boxes. `presets` is a list of (name, [bullets]) with
    ("default", ...) first, followed by any named alternates in bullet_presets."""
    order = []
    for variant_order in CFG["experience_order"].values():
        for key in variant_order:
            if key not in order:
                order.append(key)
    for key in CFG["experience"]:
        if key not in order:
            order.append(key)
    out = []
    for key in order:
        e = CFG["experience"][key]
        label = "%s — %s" % (e["role"], e["company"])
        presets = [("default", list(e["bullets"]))]
        for name, bullets in (e.get("bullet_presets") or {}).items():
            presets.append((name, list(bullets)))
        out.append((key, label, presets))
    return out


def build_experience(variant, overrides=None):
    """overrides: {entry_id: [bullet, ...]} replacing that entry's default bullets."""
    overrides = overrides or {}
    order = CFG["experience_order"].get(variant) or list(CFG["experience"])
    blocks = []
    for key in order:
        e = CFG["experience"][key]
        bullets = overrides.get(key) or e["bullets"]
        company = "%s -- %s" % (L(e["company"]), L(e["location"]))
        head = r"\role{%s}{%s}{%s}{%s}" % (
            L(e["role"]), L(e.get("tag", "")), company, L(e["dates"]))
        items = "\n".join(r"  \item %s" % L(b) for b in bullets)
        block = "%s\n\\begin{itemize}\n%s\n\\end{itemize}" % (head, items)
        blocks.append(block)
    return "\n\n\\vspace{2pt}\n".join(blocks)


def build_education():
    blocks = []
    for e in CFG["education"]:
        school = "%s -- %s" % (L(e["school"]), L(e["location"]))
        head = r"\role{%s}{}{%s}{%s}" % (L(e["degree"]), school, L(e["dates"]))
        block = "%s\n\\vspace{1pt}\\\\\n%s" % (head, Lb(e["details"]))
        blocks.append(block)
    return "\n\n\\vspace{2pt}\n".join(blocks)


def build_skills():
    lines = [r"\textbf{%s:} %s" % (L(label), L(items)) for label, items in CFG["skills"]]
    return "\\noindent\n" + "\\\\[1pt]\n".join(lines)


def build_profile(variant, role_title, override=None):
    """Summary with the role woven into the prose. Uses the override if given,
    else the variant default; {role} is filled with the role title in both."""
    text = (override or "").strip() or CFG["profiles"].get(variant, "{role}.")
    return fill_escaped(text, {"role": role_title})


def render_cv(variant, role_title, profile=None, bullets=None):
    template = (TEMPLATE_DIR / "cv.tex").read_text(encoding="utf-8")
    mapping = {
        "NAME": L(CFG["personal"]["name"]),
        "CONTACT": build_contact(),
        "LOCATION": L(CFG["personal"]["location_line"]),
        "PROFILE": build_profile(variant, role_title, profile),
        "EXPERIENCE": build_experience(variant, bullets),
        "EDUCATION": build_education(),
        "SKILLS": build_skills(),
    }
    return fill(template, mapping)


def _subst(text, mapping):
    """Replace {key} markers with already-escaped values."""
    for key, value in mapping.items():
        text = text.replace("{%s}" % key, value)
    return text


def build_cover_body(company, role_title, variant, detail, custom=None, longer=True):
    """Assemble the cover-letter body paragraphs from config.COVER_LETTER."""
    cl = CFG["cover_letter"]
    marks = {"company": L(company), "role": L(role_title), "detail": L(detail)}
    parts = [cl.get("hook"), cl.get("why_me"), cl.get("mapping", {}).get(variant)]
    if longer:
        parts.append(cl.get("extra", {}).get(variant))
    paras = [_subst(p, marks) for p in parts if p]
    custom = (custom or "").strip()
    if custom:
        raw = {"company": company, "role": role_title, "detail": detail,
               "name": CFG["personal"]["name"]}
        paras.append(fill_escaped(custom, raw))   # {placeholders} allowed
    if cl.get("close"):
        paras.append(_subst(cl["close"], marks))
    return "\n\n".join(paras)


def build_cover_body_plain(company, role_title, variant, detail, custom=None, longer=True):
    """Plain-text version of the assembled body, for free-form editing in the GUI.
    No LaTeX escaping; em dashes and thin spaces shown as plain characters."""
    cl = CFG["cover_letter"]
    marks = {"company": company, "role": role_title, "detail": detail}

    def plain(s):
        return _subst(s, marks).replace("---", "—").replace("\\,", " ")

    parts = [cl.get("hook"), cl.get("why_me"), cl.get("mapping", {}).get(variant)]
    if longer:
        parts.append(cl.get("extra", {}).get(variant))
    paras = [plain(p) for p in parts if p]
    custom = (custom or "").strip()
    if custom:
        paras.append(custom)
    if cl.get("close"):
        paras.append(plain(cl["close"]))
    return "\n\n".join(paras)


def escape_body(text, marks=None):
    """Turn a free-form plain-text body into LaTeX: fill {placeholders}, escape
    each paragraph, and keep blank-line paragraph breaks."""
    marks = marks or {}
    paras = re.split(r"\n\s*\n", text.strip())
    return "\n\n".join(fill_escaped(p.strip(), marks) for p in paras if p.strip())


def render_cover_letter(company, role_title, variant, detail, manager=None,
                        custom=None, longer=True, body_override=None):
    template = (TEMPLATE_DIR / "cover_letter.tex").read_text(encoding="utf-8")
    today = date.today()
    datestr = "%d %s %d" % (today.day, today.strftime("%B"), today.year)
    manager = (manager or "").strip()
    greeting = ("Dear %s," % L(manager)) if manager else \
               ("Dear Hiring Team at %s," % L(company))
    if body_override and body_override.strip():
        raw = {"company": company, "role": role_title, "detail": detail,
               "manager": manager or "there", "name": CFG["personal"]["name"]}
        body = escape_body(body_override, raw)       # free-form, {placeholders} + re-escaped
    else:
        body = build_cover_body(company, role_title, variant, detail, custom, longer)
    mapping = {
        "NAME": L(CFG["personal"]["name"]),
        "CONTACT": build_contact(),
        "LOCATION": L(CFG["personal"]["location_line"]),
        "DATE": L(datestr),
        "GREETING": greeting,
        "BODY": body,
    }
    return fill(template, mapping)


def build_contact_plain():
    """Plain-text contact line for the cold-email signature."""
    p = CFG["personal"]
    return " — ".join([p["email"], p["phone"], p["website"]])


def render_cold_email(company, role_title, detail, manager):
    template = (TEMPLATE_DIR / "cold_email.txt").read_text(encoding="utf-8")
    ce = CFG.get("cold_email", {})
    marks = {"company": company, "role": role_title, "detail": detail,
             "name": CFG["personal"]["name"]}
    mapping = {  # plain text — NO LaTeX escaping
        "COMPANY": company,
        "ROLE": role_title,
        "DETAIL": detail,
        "MANAGER": manager if manager else "there",
        "NAME": CFG["personal"]["name"],
        "CONTACT_PLAIN": build_contact_plain(),
        "SUBJECT_TAG": _subst(ce.get("subject_tag", ""), marks),
        "WHO_I_AM": _subst(ce.get("who_i_am", ""), marks),
        "VALUE": _subst(ce.get("value", ""), marks),
        "ASK": _subst(ce.get("ask", ""), marks),
    }
    return fill(template, mapping)


# --------------------------------------------------------------------------- #
# Compilation
# --------------------------------------------------------------------------- #
def compile_pdf(tex_path, log=print):
    """Compile a .tex file to PDF with pdflatex (run twice for stable layout).
    Returns True on success. If pdflatex is missing, leaves the .tex in place."""
    tex_path = Path(tex_path)
    outdir = tex_path.parent
    exe = shutil.which("pdflatex")
    if not exe:
        log("  ! pdflatex not found on PATH — wrote %s (install TeX Live to get a PDF)."
            % tex_path.name)
        return False

    result = None
    for _ in range(2):
        result = subprocess.run(
            [exe, "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=str(outdir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    ok = result is not None and result.returncode == 0 and (outdir / (tex_path.stem + ".pdf")).exists()

    # tidy up auxiliary files
    for ext in (".aux", ".log", ".out"):
        aux = outdir / (tex_path.stem + ext)
        if aux.exists():
            aux.unlink()

    if ok:
        log("  + %s" % (tex_path.stem + ".pdf"))
    else:
        log("  ! pdflatex failed for %s. Last output:" % tex_path.name)
        if result is not None:
            tail = result.stdout.decode("utf-8", "replace").splitlines()[-15:]
            log("\n".join("    " + ln for ln in tail))
    return ok


def slugify(name):
    slug = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
    return slug or "company"


class DetailRequired(ValueError):
    """Raised when --detail / the detail field is missing for a full application."""


APPLICATION_FILENAME = "application.json"


def application_path(company):
    return OUTPUT_ROOT / slugify(company) / APPLICATION_FILENAME


def load_application(company):
    """Return the saved per-company customization dict, or None if absent."""
    path = application_path(company)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None
    return None


def save_application(data, outdir):
    """Persist the per-company customization so it can be reloaded and edited."""
    try:
        (outdir / APPLICATION_FILENAME).write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# --- User bullet presets (named in the GUI, reusable across companies) ------- #
USER_PRESETS_FILE = SCRIPT_DIR / "user_presets.json"


def load_user_presets():
    """{entry_id: {preset_name: [bullets]}} saved from the GUI, or {}."""
    if USER_PRESETS_FILE.exists():
        try:
            return json.loads(USER_PRESETS_FILE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
    return {}


def _write_user_presets(data):
    USER_PRESETS_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def set_user_preset(entry_id, name, bullets):
    """Create/replace a named user preset for one experience entry."""
    data = load_user_presets()
    data.setdefault(entry_id, {})[name] = list(bullets)
    _write_user_presets(data)


def delete_user_preset(entry_id, name):
    """Remove a user preset. Returns True if it existed."""
    data = load_user_presets()
    if entry_id in data and name in data[entry_id]:
        del data[entry_id][name]
        if not data[entry_id]:
            del data[entry_id]
        _write_user_presets(data)
        return True
    return False


def generate(company, role, detail=None, manager=None, role_title=None,
             cv_only=False, profile=None, bullets=None,
             cover_custom=None, cover_longer=True, cover_body=None,
             email_override=None, save=True, log=print):
    """Build (and compile) the CV + optionally the cover letter and cold email.

    Shared by the CLI (main) and the GUI. `log` is a callback for progress text.

    Customization:
      profile        - override text for the CV top description (else variant default)
      bullets        - {entry_id: [bullet, ...]} overriding an entry's default bullets
      cover_custom   - an extra free-text cover-letter paragraph (else omitted)
      cover_longer   - include the role-aware "extra" substance paragraph
      cover_body     - free-form plain text REPLACING the whole assembled body
      email_override - free-form plain text REPLACING the generated cold email

    Returns a dict with the output directory, the cold-email text, and PDF status.
    Raises DetailRequired if a full application is requested without a detail.
    """
    company = (company or "").strip()
    if not company:
        raise ValueError("Company name is required.")
    if role not in CFG["role_titles"]:
        raise ValueError("Role must be one of: %s" % ", ".join(CFG["role_titles"]))

    detail = (detail or "").strip()
    if not cv_only and not detail:
        raise DetailRequired(
            "A detail is REQUIRED so you never send a generic application.\n"
            "Provide one genuine sentence about the company, e.g.\n"
            '    "their open-source-intelligence data platform"'
        )

    role_title = (role_title or "").strip() or CFG["role_titles"][role]
    manager = (manager or "").strip() or None
    bullets = {k: v for k, v in (bullets or {}).items() if v}  # drop empties
    outdir = OUTPUT_ROOT / slugify(company)
    outdir.mkdir(parents=True, exist_ok=True)

    log("Company : %s" % company)
    log("Variant : %s  (role title: %s)" % (role, role_title))
    if profile:
        log("Profile : custom")
    if bullets:
        log("Bullets : modified -> %s" % ", ".join(sorted(bullets)))
    log("Output  : %s" % outdir)
    log("")

    result = {"outdir": outdir, "email": None, "cv_ok": False, "cover_ok": False}

    name_slug = slugify(CFG["personal"]["name"]) or "CV"

    # ---- CV ----
    log("CV (%s variant):" % role)
    cv_tex = outdir / ("%s_CV.tex" % name_slug)
    cv_tex.write_text(render_cv(role, role_title, profile, bullets), encoding="utf-8")
    result["cv_ok"] = compile_pdf(cv_tex, log=log)

    if not cv_only:
        # ---- Cover letter ----
        log("\nCover letter:")
        cl_tex = outdir / ("%s_Cover_Letter.tex" % name_slug)
        cl_tex.write_text(
            render_cover_letter(company, role_title, role, detail, manager,
                                cover_custom, cover_longer, cover_body),
            encoding="utf-8")
        result["cover_ok"] = compile_pdf(cl_tex, log=log)

        # ---- Cold email ----
        if email_override and email_override.strip():
            raw = {"company": company, "role": role_title, "detail": detail,
                   "manager": manager or "there", "name": CFG["personal"]["name"]}
            email = _subst(email_override.strip(), raw) + "\n"   # {placeholders} allowed
        else:
            email = render_cold_email(company, role_title, detail, manager)
        (outdir / "Cold_Email.txt").write_text(email, encoding="utf-8")
        result["email"] = email
        log("\nCold email  (saved to Cold_Email.txt):")
        log("-" * 70)
        log(email.rstrip())
        log("-" * 70)

    # ---- Persist customizations for reload ----
    if save:
        save_application({
            "company": company, "role": role, "role_title": role_title,
            "detail": detail, "manager": manager or "", "cv_only": cv_only,
            "profile": profile or "", "bullets": bullets,
            "cover_custom": cover_custom or "", "cover_longer": cover_longer,
            "cover_body": cover_body or "", "email_override": email_override or "",
        }, outdir)
        log("\nSaved settings -> %s/%s" % (outdir.name, APPLICATION_FILENAME))

    log("\nDone%s. Files are in %s" % (" (CV only)" if cv_only else "", outdir))
    return result


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Assemble a tailored CV + cover letter + cold email (pure templating).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            '  python3 apply.py --company "ACME" --role data \\\n'
            '      --detail "their real-time analytics platform" --manager "Jane Smith"\n'
            '  python3 apply.py --company "Globex" --role backend \\\n'
            '      --detail "their payments API"\n'
            "\nRole variants come from ROLE_TITLES in config.py: "
            + ", ".join(CFG["role_titles"]) + "\n"
        ),
    )
    parser.add_argument("--company", required=True, help="Company name (used in docs and output folder).")
    parser.add_argument("--role", required=True, choices=list(CFG["role_titles"]),
                        help="Which CV variant to use (from config.py ROLE_TITLES).")
    parser.add_argument("--detail", default=None,
                        help="REQUIRED: one genuine sentence about the company "
                             "(keeps every application specific).")
    parser.add_argument("--manager", default=None, help="Hiring manager name for the cold email.")
    parser.add_argument("--role-title", dest="role_title", default=None,
                        help="Override the human role title (default from config, "
                             'e.g. "Data Engineer").')
    parser.add_argument("--cv-only", dest="cv_only", action="store_true",
                        help="Only build the CV (skips cover letter + cold email; --detail not required).")
    parser.add_argument("--profile", default=None,
                        help="Override the CV top description (else the variant default).")
    parser.add_argument("--cover-custom", dest="cover_custom", default=None,
                        help="An extra free-text cover-letter paragraph.")
    parser.add_argument("--short-letter", dest="cover_longer", action="store_false",
                        help="Drop the extra cover-letter substance paragraph.")
    parser.add_argument("--no-save", dest="save", action="store_false",
                        help="Do not write application.json for reloading.")
    args = parser.parse_args(argv)

    # Hard requirement: never send a generic application.
    try:
        generate(
            company=args.company,
            role=args.role,
            detail=args.detail,
            manager=args.manager,
            role_title=args.role_title,
            cv_only=args.cv_only,
            profile=args.profile,
            cover_custom=args.cover_custom,
            cover_longer=args.cover_longer,
            save=args.save,
            log=print,
        )
    except DetailRequired as exc:
        parser.error(str(exc).replace("A detail is", "--detail is"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
