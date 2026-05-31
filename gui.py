#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gui.py — desktop GUI for the job-application machine.

Same engine as apply.py (it imports and calls apply.generate). Fill the fields,
optionally customize the CV summary / per-entry bullets / cover letter, and click
Generate. Per-company tweaks are saved to output/<Company>/application.json and
can be reloaded with "Load saved". Uses Tkinter (Python standard library).

Run:
    python3 gui.py
"""

import os
import json
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import apply

ROLE_CHOICES = apply.CFG["role_titles"]                       # {variant: title}
TITLE_TO_VARIANT = {t: v for v, t in ROLE_CHOICES.items()}    # {title: variant}
ENTRIES = apply.all_experience_entries()                      # [(id, label, [bullets])]


def open_path(path):
    path = str(path)
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        else:
            subprocess.run(["xdg-open", path], check=False)
    except Exception as exc:  # pragma: no cover
        messagebox.showerror("Could not open folder", str(exc))


class ScrollFrame(ttk.Frame):
    """A vertically scrollable frame; put content in self.inner."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.bind("<Enter>", lambda e: self._wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._wheel(False))

    def _wheel(self, on):
        if on:
            self.canvas.bind_all("<MouseWheel>", self._on_wheel)        # Win/mac
            self.canvas.bind_all("<Button-4>", self._on_wheel)          # Linux up
            self.canvas.bind_all("<Button-5>", self._on_wheel)          # Linux down
        else:
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.canvas.unbind_all(seq)

    def _on_wheel(self, event):
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-1, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(1, "units")
        else:
            self.canvas.yview_scroll(int(-event.delta / 120), "units")


class App:
    def __init__(self, root):
        self.root = root
        self.queue = queue.Queue()
        self.last_outdir = None
        self.running = False

        root.title("Rapid Apply")
        root.minsize(780, 720)

        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self._build_application_tab(nb)
        self._build_cv_tab(nb)
        self._build_letter_tab(nb)
        self._build_email_tab(nb)

        self._build_bottom(root)

        if shutil.which("pdflatex"):
            self._append("Ready. pdflatex found — PDFs will be produced.\n")
        else:
            self._append("Ready. NOTE: pdflatex not found — .tex + cold email are "
                         "written, but no PDFs until LaTeX is installed.\n")
        self.root.after(80, self._poll)

    # ---------------------------------------------------------------- tabs ---
    def _build_application_tab(self, nb):
        tab = ttk.Frame(nb, padding=12)
        nb.add(tab, text="Application")
        tab.columnconfigure(1, weight=1)
        pad = {"padx": 8, "pady": 5}

        ttk.Label(tab, text="Company *").grid(row=0, column=0, sticky="w", **pad)
        self.company = ttk.Entry(tab)
        self.company.grid(row=0, column=1, sticky="ew", **pad)

        ttk.Label(tab, text="Role").grid(row=1, column=0, sticky="w", **pad)
        self.role = ttk.Combobox(tab, state="readonly",
                                 values=list(TITLE_TO_VARIANT.keys()))
        self.role.current(0)
        self.role.grid(row=1, column=1, sticky="ew", **pad)

        ttk.Label(tab, text="Detail *").grid(row=2, column=0, sticky="nw", **pad)
        self.detail = tk.Text(tab, height=3, wrap="word")
        self.detail.grid(row=2, column=1, sticky="ew", **pad)
        ttk.Label(tab, foreground="#666",
                  text="one genuine sentence about the company — required"
                  ).grid(row=3, column=1, sticky="w", padx=8)

        ttk.Label(tab, text="Manager").grid(row=4, column=0, sticky="w", **pad)
        self.manager = ttk.Entry(tab)
        self.manager.grid(row=4, column=1, sticky="ew", **pad)
        self._placeholder(self.manager, "optional — letter & email greeting")

        ttk.Label(tab, text="Role title").grid(row=5, column=0, sticky="w", **pad)
        self.role_title = ttk.Entry(tab)
        self.role_title.grid(row=5, column=1, sticky="ew", **pad)
        self._placeholder(self.role_title,
                          "optional override, e.g. Senior Data Engineer")

    def _build_cv_tab(self, nb):
        outer = ttk.Frame(nb)
        nb.add(outer, text="CV content")
        sf = ScrollFrame(outer)
        sf.pack(fill="both", expand=True)
        tab = sf.inner
        tab.columnconfigure(0, weight=1)
        pad = {"padx": 10, "pady": (6, 0)}

        self.cv_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(tab, text="CV only (skip cover letter + cold email)",
                        variable=self.cv_only).grid(row=0, column=0, sticky="w", **pad)

        ttk.Label(tab, text="Summary (top description)",
                  font=("", 10, "bold")).grid(row=1, column=0, sticky="w", **pad)
        ttk.Label(tab, foreground="#555", justify="left",
                  text=("blank = role-aware default. {role} is filled with the role title.\n"
                        "Example:  {role} who turns messy data into reliable decisions.")
                  ).grid(row=2, column=0, sticky="w", padx=10)
        self.profile = tk.Text(tab, height=4, wrap="word")
        self.profile.grid(row=3, column=0, sticky="ew", padx=10, pady=(2, 2))
        ttk.Button(tab, text="Load default summary into box",
                   command=self._load_default_profile).grid(row=4, column=0,
                                                            sticky="w", padx=10)

        ttk.Separator(tab).grid(row=5, column=0, sticky="ew", padx=10, pady=8)
        ttk.Label(tab, text="Experience bullets — edit to modify, leave for default",
                  font=("", 10, "bold")).grid(row=6, column=0, sticky="w", padx=10)
        ttk.Label(tab, foreground="#666",
                  text="one bullet per line. Roles/companies/dates are fixed; only "
                       "these abilities change.").grid(row=7, column=0, sticky="w",
                                                       padx=10)

        self.entry_boxes = {}
        self.entry_defaults = {}
        self.entry_presets = {}          # {eid: {name: [bullets]}} (config + user)
        self.entry_combos = {}           # {eid: Combobox}
        self.config_preset_names = {}    # {eid: set(names from config.py)}
        self.user_preset_names = {}      # {eid: set(names saved from the GUI)}
        user_presets = apply.load_user_presets()
        r = 8
        for eid, label, presets in ENTRIES:
            merged = dict(presets)                          # default + config presets
            user = user_presets.get(eid, {})
            merged.update(user)
            self.entry_presets[eid] = merged
            self.config_preset_names[eid] = {n for n, _ in presets}
            self.user_preset_names[eid] = set(user)
            self.entry_defaults[eid] = list(presets[0][1])

            head = ttk.Frame(tab)
            head.grid(row=r, column=0, sticky="ew", padx=10, pady=(8, 0))
            head.columnconfigure(0, weight=1)
            ttk.Label(head, text=label, font=("", 9, "bold")).grid(row=0, column=0,
                                                                  sticky="w")
            ttk.Label(head, text="preset:").grid(row=0, column=1, padx=(0, 4))
            cb = ttk.Combobox(head, state="readonly", width=16,
                              values=list(merged.keys()))
            cb.set("default")
            cb.grid(row=0, column=2)
            cb.bind("<<ComboboxSelected>>",
                    lambda e, i=eid: self._apply_preset(i, self.entry_combos[i].get()))
            self.entry_combos[eid] = cb
            ttk.Button(head, text="Save as…", width=8,
                       command=lambda i=eid: self._save_preset(i)).grid(row=0, column=3,
                                                                       padx=(4, 0))
            ttk.Button(head, text="Del", width=4,
                       command=lambda i=eid: self._delete_preset(i)).grid(row=0, column=4,
                                                                         padx=(2, 0))
            box = tk.Text(tab, height=max(2, len(self.entry_defaults[eid])), wrap="word")
            box.grid(row=r + 1, column=0, sticky="ew", padx=10, pady=(2, 0))
            self.entry_boxes[eid] = box
            r += 2
        self._reset_bullets()

        btns = ttk.Frame(tab)
        btns.grid(row=r, column=0, sticky="w", padx=10, pady=8)
        ttk.Button(btns, text="Reset all bullets to default",
                   command=self._reset_bullets).pack(side="left")

    def _build_letter_tab(self, nb):
        tab = ttk.Frame(nb, padding=12)
        nb.add(tab, text="Cover letter")
        tab.columnconfigure(0, weight=1)

        self.cover_longer = tk.BooleanVar(value=True)
        ttk.Checkbutton(tab, text="Longer body (include the extra substance paragraph)",
                        variable=self.cover_longer).grid(row=0, column=0, sticky="w",
                                                        pady=4)
        ttk.Label(tab, text="Custom paragraph (optional)",
                  font=("", 10, "bold")).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(tab, foreground="#555", justify="left",
                  text=("added before the close; blank = omitted. "
                        "Placeholders {company} {role} {detail} {name} work.\n"
                        "Example:  What draws me to {company} is {detail}.")
                  ).grid(row=2, column=0, sticky="w")
        self.cover_custom = tk.Text(tab, height=4, wrap="word")
        self.cover_custom.grid(row=3, column=0, sticky="ew", pady=4)

        ttk.Separator(tab).grid(row=4, column=0, sticky="ew", pady=8)
        ttk.Label(tab, text="Full body — free-form (optional)",
                  font=("", 10, "bold")).grid(row=5, column=0, sticky="w")
        ttk.Label(tab, foreground="#555", justify="left",
                  text=("if non-empty this REPLACES the whole assembled body. Load the "
                        "current draft below, then edit.\n"
                        "Placeholders {company} {role} {detail} {name} work.")
                  ).grid(row=6, column=0, sticky="w")
        ttk.Button(tab, text="Load assembled body into box",
                   command=self._load_assembled_body).grid(row=7, column=0,
                                                          sticky="w", pady=(2, 2))
        self.cover_body = tk.Text(tab, height=10, wrap="word")
        self.cover_body.grid(row=8, column=0, sticky="nsew", pady=4)
        tab.rowconfigure(8, weight=1)

    def _build_email_tab(self, nb):
        tab = ttk.Frame(nb, padding=12)
        nb.add(tab, text="Cold email")
        tab.columnconfigure(0, weight=1)
        ttk.Label(tab, text="Cold email — free-form (optional)",
                  font=("", 10, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(tab, foreground="#555", justify="left",
                  text=("blank = generated. Typed here it is used verbatim (plain text). "
                        "Placeholders {company} {role} {detail} {manager} {name} work.\n"
                        "Example:  Hi {manager}, I'm {name} — keen on the {role} role at {company}.")
                  ).grid(row=1, column=0, sticky="w")
        ttk.Button(tab, text="Load default email into box",
                   command=self._load_default_email).grid(row=2, column=0,
                                                         sticky="w", pady=(2, 2))
        self.email_box = tk.Text(tab, height=14, wrap="word")
        self.email_box.grid(row=3, column=0, sticky="nsew", pady=4)
        tab.rowconfigure(3, weight=1)

    def _build_bottom(self, root):
        bar = ttk.Frame(root, padding=(8, 0))
        bar.pack(fill="x")
        self.generate_btn = ttk.Button(bar, text="Generate", command=self.on_generate)
        self.generate_btn.pack(side="left")
        ttk.Button(bar, text="Load saved", command=self.on_load).pack(side="left", padx=6)
        self.open_btn = ttk.Button(bar, text="Open output folder",
                                   command=self.on_open, state="disabled")
        self.open_btn.pack(side="left")
        ttk.Button(bar, text="Clear log", command=self.clear_log).pack(side="left", padx=6)
        ttk.Button(bar, text="Edit content…", command=self.on_edit_content).pack(side="right")

        wrap = ttk.Frame(root, padding=8)
        wrap.pack(fill="both", expand=False)
        wrap.columnconfigure(0, weight=1)
        self.log = tk.Text(wrap, height=12, wrap="word", state="disabled",
                           background="#111", foreground="#eee", insertbackground="#eee")
        self.log.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, command=self.log.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.log.config(yscrollcommand=sb.set)

    # ------------------------------------------------------------- helpers ---
    def _placeholder(self, entry, text):
        entry.insert(0, text)
        entry.config(foreground="#999")
        entry._is_placeholder = True

        def fin(_):
            if getattr(entry, "_is_placeholder", False):
                entry.delete(0, "end")
                entry.config(foreground="black")
                entry._is_placeholder = False

        def fout(_):
            if not entry.get().strip():
                entry.insert(0, text)
                entry.config(foreground="#999")
                entry._is_placeholder = True

        entry.bind("<FocusIn>", fin)
        entry.bind("<FocusOut>", fout)

    def _entry_value(self, entry):
        return "" if getattr(entry, "_is_placeholder", False) else entry.get().strip()

    def _set_entry(self, entry, value):
        entry._is_placeholder = False
        entry.config(foreground="black")
        entry.delete(0, "end")
        entry.insert(0, value)

    def _set_text(self, widget, value):
        widget.delete("1.0", "end")
        widget.insert("1.0", value or "")

    def _variant(self):
        return TITLE_TO_VARIANT[self.role.get()]

    def _role_title(self):
        return self._entry_value(self.role_title) or ROLE_CHOICES[self._variant()]

    def _reset_bullets(self):
        for eid, box in self.entry_boxes.items():
            self._set_text(box, "\n".join(self.entry_defaults[eid]))

    def _apply_preset(self, eid, name):
        bullets = self.entry_presets.get(eid, {}).get(name)
        if bullets is not None:
            self._set_text(self.entry_boxes[eid], "\n".join(bullets))

    def _save_preset(self, eid):
        name = simpledialog.askstring("Save preset",
                                      "Name for this bullet preset:", parent=self.root)
        if not name:
            return
        name = name.strip()
        if not name or name.lower() == "default":
            messagebox.showwarning("Save preset", "Pick a name other than “default”.")
            return
        if name in self.config_preset_names.get(eid, set()):
            messagebox.showwarning(
                "Save preset",
                "“%s” is a built-in preset (config.py). Choose another name." % name)
            return
        lines = [ln.strip() for ln in
                 self.entry_boxes[eid].get("1.0", "end").splitlines() if ln.strip()]
        if not lines:
            messagebox.showwarning("Save preset", "The bullet box is empty.")
            return
        apply.set_user_preset(eid, name, lines)
        self.entry_presets[eid][name] = lines
        self.user_preset_names[eid].add(name)
        cb = self.entry_combos[eid]
        cb["values"] = list(self.entry_presets[eid].keys())
        cb.set(name)
        self._append("Saved preset “%s” (reusable across companies).\n" % name)

    def _delete_preset(self, eid):
        name = self.entry_combos[eid].get()
        if name == "default":
            messagebox.showinfo("Delete preset", "The default cannot be deleted.")
            return
        if name not in self.user_preset_names.get(eid, set()):
            messagebox.showinfo(
                "Delete preset",
                "“%s” is a built-in preset — edit config.py to change it." % name)
            return
        if not messagebox.askyesno("Delete preset", "Delete your preset “%s”?" % name):
            return
        apply.delete_user_preset(eid, name)
        self.entry_presets[eid].pop(name, None)
        self.user_preset_names[eid].discard(name)
        cb = self.entry_combos[eid]
        cb["values"] = list(self.entry_presets[eid].keys())
        cb.set("default")
        self._apply_preset(eid, "default")
        self._append("Deleted preset “%s”.\n" % name)

    def _load_default_profile(self):
        default = apply.CFG["profiles"][self._variant()].replace("{role}", self._role_title())
        self._set_text(self.profile, default)

    def _load_assembled_body(self):
        body = apply.build_cover_body_plain(
            self.company.get().strip() or "the company",
            self._role_title(), self._variant(),
            self.detail.get("1.0", "end").strip() or "your work",
            self.cover_custom.get("1.0", "end").strip(),
            self.cover_longer.get())
        self._set_text(self.cover_body, body)

    def _load_default_email(self):
        email = apply.render_cold_email(
            self.company.get().strip() or "the company", self._role_title(),
            self.detail.get("1.0", "end").strip() or "your work",
            self._entry_value(self.manager))
        self._set_text(self.email_box, email)

    # ---------------------------------------------------------- log/poll ----
    def _append(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.config(state="disabled")

    def clear_log(self):
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")

    def _poll(self):
        try:
            while True:
                item = self.queue.get_nowait()
                if isinstance(item, tuple):
                    tag, payload = item
                    if tag == "__DONE__":
                        self._on_done(payload)
                    elif tag == "__ERROR__":
                        self._on_error(payload)
                else:
                    self._append(str(item) + "\n")
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    # ----------------------------------------------------------- actions ----
    def _gather_bullets(self):
        """{entry_id: [lines]} only for entries edited away from their default."""
        overrides = {}
        for eid, box in self.entry_boxes.items():
            lines = [ln.strip() for ln in box.get("1.0", "end").splitlines() if ln.strip()]
            if lines and lines != self.entry_defaults[eid]:
                overrides[eid] = lines
        return overrides

    def on_generate(self):
        if self.running:
            return
        company = self.company.get().strip()
        detail = self.detail.get("1.0", "end").strip()
        cv_only = self.cv_only.get()
        if not company:
            messagebox.showwarning("Missing company", "Please enter a company name.")
            return
        if not cv_only and not detail:
            messagebox.showwarning(
                "Detail required",
                "Enter one genuine sentence about the company so you never send a "
                "generic application — or tick “CV only”.")
            return

        params = dict(
            company=company,
            role=self._variant(),
            detail=detail,
            manager=self._entry_value(self.manager),
            role_title=self._entry_value(self.role_title),
            cv_only=cv_only,
            profile=self.profile.get("1.0", "end").strip(),
            bullets=self._gather_bullets(),
            cover_custom=self.cover_custom.get("1.0", "end").strip(),
            cover_longer=self.cover_longer.get(),
            cover_body=self.cover_body.get("1.0", "end").strip(),
            email_override=self.email_box.get("1.0", "end").strip(),
        )

        self.clear_log()
        self.running = True
        self.generate_btn.config(state="disabled", text="Working…")
        self.open_btn.config(state="disabled")
        threading.Thread(target=self._worker, args=(params,), daemon=True).start()

    def _worker(self, params):
        try:
            result = apply.generate(log=self.queue.put, **params)
            self.queue.put(("__DONE__", result))
        except Exception as exc:
            self.queue.put(("__ERROR__", exc))

    def on_load(self):
        company = self.company.get().strip()
        if not company:
            messagebox.showinfo("Load saved", "Enter the company name first.")
            return
        data = apply.load_application(company)
        if not data:
            messagebox.showinfo("Load saved",
                                "No saved settings found for “%s”." % company)
            return
        # populate fields
        variant = data.get("role", "data")
        title = ROLE_CHOICES.get(variant)
        if title:
            self.role.set(title)
        self._set_text(self.detail, data.get("detail", ""))
        if data.get("manager"):
            self._set_entry(self.manager, data["manager"])
        if data.get("role_title"):
            self._set_entry(self.role_title, data["role_title"])
        self.cv_only.set(bool(data.get("cv_only", False)))
        self._set_text(self.profile, data.get("profile", ""))
        self.cover_longer.set(bool(data.get("cover_longer", True)))
        self._set_text(self.cover_custom, data.get("cover_custom", ""))
        self._set_text(self.cover_body, data.get("cover_body", ""))
        self._set_text(self.email_box, data.get("email_override", ""))
        self._reset_bullets()
        for eid, lines in (data.get("bullets") or {}).items():
            if eid in self.entry_boxes:
                self._set_text(self.entry_boxes[eid], "\n".join(lines))
        self._append("Loaded saved settings for “%s”.\n" % company)

    def on_open(self):
        open_path(self.last_outdir or apply.OUTPUT_ROOT)

    def on_edit_content(self):
        ContentEditor(self.root)

    def _on_done(self, result):
        self.running = False
        self.last_outdir = result.get("outdir")
        self.generate_btn.config(state="normal", text="Generate")
        self.open_btn.config(state="normal")

    def _on_error(self, exc):
        self.running = False
        self.generate_btn.config(state="normal", text="Generate")
        self._append("\nERROR: %s\n" % exc)
        messagebox.showerror("Generation failed", str(exc))


class ContentEditor(tk.Toplevel):
    """Structured editor for content.json (personal, roles, experience, education,
    skills). Saves to content.json; takes effect on the next launch."""

    PERSONAL_FIELDS = [
        ("name", "Name"), ("email", "Email"), ("phone", "Phone"),
        ("website", "Website (label)"), ("website_url", "Website URL"),
        ("linkedin_label", "LinkedIn label"), ("linkedin_url", "LinkedIn URL"),
        ("github_label", "GitHub label"), ("github_url", "GitHub URL"),
        ("location_line", "Location line"),
    ]

    def __init__(self, master):
        super().__init__(master)
        self.title("Edit content")
        self.minsize(780, 600)
        self.data = json.loads(json.dumps(apply.CFG))   # deep, mutable copy
        for key, default in (("personal", {}), ("role_titles", {}), ("profiles", {}),
                             ("experience", {}), ("experience_order", {}),
                             ("education", []), ("skills", []),
                             ("cover_letter", {}), ("cold_email", {})):
            self.data.setdefault(key, default)
        self._role_sel = None
        self._exp_sel = None
        self._edu_sel = None

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self._build_personal(nb)
        self._build_roles(nb)
        self._build_experience(nb)
        self._build_education(nb)
        self._build_skills(nb)

        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="Save content", command=self._save).pack(side="left")
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="left", padx=6)
        self.status = ttk.Label(
            bar, foreground="#555",
            text="Save writes content.json — restart Rapid Apply to apply.")
        self.status.pack(side="left", padx=10)

    @staticmethod
    def _set_text(widget, value):
        widget.delete("1.0", "end")
        widget.insert("1.0", value or "")

    # ---------------------------------------------------------- Personal ----
    def _build_personal(self, nb):
        tab = ttk.Frame(nb, padding=12)
        nb.add(tab, text="Personal")
        tab.columnconfigure(1, weight=1)
        self.personal_vars = {}
        for i, (key, label) in enumerate(self.PERSONAL_FIELDS):
            ttk.Label(tab, text=label).grid(row=i, column=0, sticky="w", padx=6, pady=3)
            var = tk.StringVar(value=str(self.data["personal"].get(key, "")))
            ttk.Entry(tab, textvariable=var).grid(row=i, column=1, sticky="ew", padx=6, pady=3)
            self.personal_vars[key] = var

    def _commit_personal(self):
        for key, var in self.personal_vars.items():
            self.data["personal"][key] = var.get().strip()

    # ------------------------------------------------------------- Roles ----
    def _build_roles(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="Roles")
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(0, weight=1)
        left = ttk.Frame(tab)
        left.grid(row=0, column=0, sticky="ns")
        self.roles_lb = tk.Listbox(left, width=18, exportselection=False)
        self.roles_lb.pack(fill="y", expand=True)
        self.roles_lb.bind("<<ListboxSelect>>", lambda e: self._roles_on_select())
        rb = ttk.Frame(left)
        rb.pack(fill="x", pady=4)
        ttk.Button(rb, text="+ Add", width=7, command=self._roles_add).pack(side="left")
        ttk.Button(rb, text="Delete", width=7, command=self._roles_delete).pack(side="left")

        form = ttk.Frame(tab)
        form.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        form.columnconfigure(1, weight=1)
        self.role_key = tk.StringVar()
        self.role_title = tk.StringVar()
        self.role_order = tk.StringVar()
        ttk.Label(form, text="Key").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.role_key).grid(row=0, column=1, sticky="ew", pady=2)
        ttk.Label(form, text="Title").grid(row=1, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.role_title).grid(row=1, column=1, sticky="ew", pady=2)
        ttk.Label(form, text="Profile").grid(row=2, column=0, sticky="nw")
        self.role_profile = tk.Text(form, height=5, wrap="word")
        self.role_profile.grid(row=2, column=1, sticky="ew", pady=2)
        ttk.Label(form, text="Exp. order").grid(row=3, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.role_order).grid(row=3, column=1, sticky="ew", pady=2)
        ttk.Label(form, foreground="#777",
                  text="profile may use {role}; order = comma-separated experience ids"
                  ).grid(row=4, column=1, sticky="w")
        ttk.Button(form, text="Update entry", command=self._roles_commit).grid(
            row=5, column=1, sticky="e", pady=6)
        self._roles_refresh()

    def _roles_keys(self):
        return list(self.data["role_titles"])

    def _roles_fill_listbox(self, select=None):
        self.roles_lb.delete(0, "end")
        for k in self._roles_keys():
            self.roles_lb.insert("end", k)
        if select in self._roles_keys():
            i = self._roles_keys().index(select)
            self.roles_lb.selection_clear(0, "end")
            self.roles_lb.selection_set(i)

    def _roles_refresh(self, select=None):
        self._roles_fill_listbox(select)
        keys = self._roles_keys()
        target = select if select in keys else (keys[0] if keys else None)
        if target:
            self.roles_lb.selection_set(keys.index(target))
            self._roles_load(target)
        else:
            self._role_sel = None

    def _roles_load(self, key):
        self._role_sel = key
        self.role_key.set(key)
        self.role_title.set(self.data["role_titles"].get(key, ""))
        self._set_text(self.role_profile, self.data["profiles"].get(key, ""))
        self.role_order.set(", ".join(self.data["experience_order"].get(key, [])))

    def _roles_on_select(self):
        sel = self.roles_lb.curselection()
        if not sel:
            return
        key = self.roles_lb.get(sel[0])
        if key == self._role_sel:
            return
        self._roles_commit()
        self._roles_load(key)

    def _roles_commit(self):
        old = self._role_sel
        if old is None:
            return
        new = self.role_key.get().strip() or old
        title = self.role_title.get().strip()
        profile = self.role_profile.get("1.0", "end").strip()
        order = [s.strip() for s in self.role_order.get().split(",") if s.strip()]
        if new != old:
            for d in ("role_titles", "profiles", "experience_order"):
                self.data[d].pop(old, None)
        self.data["role_titles"][new] = title
        self.data["profiles"][new] = profile
        self.data["experience_order"][new] = order
        self._role_sel = new
        self._roles_fill_listbox(select=new)

    def _roles_add(self):
        self._roles_commit()
        key, n = "role", 1
        while key in self.data["role_titles"]:
            n += 1
            key = "role%d" % n
        self.data["role_titles"][key] = "New Role"
        self.data["profiles"][key] = "{role} who ..."
        self.data["experience_order"][key] = list(self.data["experience"])
        self._roles_refresh(select=key)

    def _roles_delete(self):
        if self._role_sel is None:
            return
        if len(self.data["role_titles"]) <= 1:
            messagebox.showinfo("Roles", "Keep at least one role.")
            return
        for d in ("role_titles", "profiles", "experience_order"):
            self.data[d].pop(self._role_sel, None)
        self._role_sel = None
        self._roles_refresh()

    # -------------------------------------------------------- Experience ----
    def _build_experience(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="Experience")
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(0, weight=1)
        left = ttk.Frame(tab)
        left.grid(row=0, column=0, sticky="ns")
        self.exp_lb = tk.Listbox(left, width=18, exportselection=False)
        self.exp_lb.pack(fill="y", expand=True)
        self.exp_lb.bind("<<ListboxSelect>>", lambda e: self._exp_on_select())
        eb = ttk.Frame(left)
        eb.pack(fill="x", pady=4)
        ttk.Button(eb, text="+ Add", width=7, command=self._exp_add).pack(side="left")
        ttk.Button(eb, text="Delete", width=7, command=self._exp_delete).pack(side="left")

        form = ttk.Frame(tab)
        form.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        form.columnconfigure(1, weight=1)
        self.exp_id = tk.StringVar()
        self.exp_role = tk.StringVar()
        self.exp_tag = tk.StringVar()
        self.exp_company = tk.StringVar()
        self.exp_location = tk.StringVar()
        self.exp_dates = tk.StringVar()
        rows = [("Id", self.exp_id), ("Role", self.exp_role), ("Tag", self.exp_tag),
                ("Company", self.exp_company), ("Location", self.exp_location),
                ("Dates", self.exp_dates)]
        for i, (lbl, var) in enumerate(rows):
            ttk.Label(form, text=lbl).grid(row=i, column=0, sticky="w")
            ttk.Entry(form, textvariable=var).grid(row=i, column=1, sticky="ew", pady=2)
        ttk.Label(form, text="Bullets").grid(row=6, column=0, sticky="nw")
        self.exp_bullets = tk.Text(form, height=8, wrap="word")
        self.exp_bullets.grid(row=6, column=1, sticky="ew", pady=2)
        ttk.Label(form, foreground="#777", text="one bullet per line").grid(
            row=7, column=1, sticky="w")
        ttk.Button(form, text="Update entry", command=self._exp_commit).grid(
            row=8, column=1, sticky="e", pady=6)
        self._exp_refresh()

    def _exp_keys(self):
        return list(self.data["experience"])

    def _exp_fill_listbox(self, select=None):
        self.exp_lb.delete(0, "end")
        for k in self._exp_keys():
            self.exp_lb.insert("end", k)
        if select in self._exp_keys():
            self.exp_lb.selection_clear(0, "end")
            self.exp_lb.selection_set(self._exp_keys().index(select))

    def _exp_refresh(self, select=None):
        self._exp_fill_listbox(select)
        keys = self._exp_keys()
        target = select if select in keys else (keys[0] if keys else None)
        if target:
            self.exp_lb.selection_set(keys.index(target))
            self._exp_load(target)
        else:
            self._exp_sel = None
            self._exp_clear()

    def _exp_clear(self):
        for v in (self.exp_id, self.exp_role, self.exp_tag, self.exp_company,
                  self.exp_location, self.exp_dates):
            v.set("")
        self._set_text(self.exp_bullets, "")

    def _exp_load(self, key):
        self._exp_sel = key
        e = self.data["experience"].get(key, {})
        self.exp_id.set(key)
        self.exp_role.set(e.get("role", ""))
        self.exp_tag.set(e.get("tag", ""))
        self.exp_company.set(e.get("company", ""))
        self.exp_location.set(e.get("location", ""))
        self.exp_dates.set(e.get("dates", ""))
        self._set_text(self.exp_bullets, "\n".join(e.get("bullets", [])))

    def _exp_on_select(self):
        sel = self.exp_lb.curselection()
        if not sel:
            return
        key = self.exp_lb.get(sel[0])
        if key == self._exp_sel:
            return
        self._exp_commit()
        self._exp_load(key)

    def _exp_commit(self):
        old = self._exp_sel
        if old is None:
            return
        new = self.exp_id.get().strip() or old
        entry = dict(self.data["experience"].get(old, {}))
        entry["role"] = self.exp_role.get().strip()
        entry["tag"] = self.exp_tag.get().strip()
        entry["company"] = self.exp_company.get().strip()
        entry["location"] = self.exp_location.get().strip()
        entry["dates"] = self.exp_dates.get().strip()
        entry["bullets"] = [ln.strip() for ln in
                            self.exp_bullets.get("1.0", "end").splitlines() if ln.strip()]
        if new != old:
            self.data["experience"].pop(old, None)
            for k in self.data["experience_order"]:
                self.data["experience_order"][k] = [
                    new if x == old else x for x in self.data["experience_order"][k]]
        self.data["experience"][new] = entry
        self._exp_sel = new
        self._exp_fill_listbox(select=new)

    def _exp_add(self):
        self._exp_commit()
        key, n = "entry", 1
        while key in self.data["experience"]:
            n += 1
            key = "entry%d" % n
        self.data["experience"][key] = {
            "role": "New role", "tag": "", "company": "Company",
            "location": "", "dates": "", "bullets": ["Did something useful."]}
        for k in self.data["experience_order"]:
            self.data["experience_order"][k].append(key)
        self._exp_refresh(select=key)

    def _exp_delete(self):
        if self._exp_sel is None:
            return
        key = self._exp_sel
        self.data["experience"].pop(key, None)
        for k in self.data["experience_order"]:
            self.data["experience_order"][k] = [
                x for x in self.data["experience_order"][k] if x != key]
        self._exp_sel = None
        self._exp_refresh()

    # --------------------------------------------------------- Education ----
    def _build_education(self, nb):
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="Education")
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(0, weight=1)
        left = ttk.Frame(tab)
        left.grid(row=0, column=0, sticky="ns")
        self.edu_lb = tk.Listbox(left, width=24, exportselection=False)
        self.edu_lb.pack(fill="y", expand=True)
        self.edu_lb.bind("<<ListboxSelect>>", lambda e: self._edu_on_select())
        db = ttk.Frame(left)
        db.pack(fill="x", pady=4)
        ttk.Button(db, text="+ Add", width=7, command=self._edu_add).pack(side="left")
        ttk.Button(db, text="Delete", width=7, command=self._edu_delete).pack(side="left")

        form = ttk.Frame(tab)
        form.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        form.columnconfigure(1, weight=1)
        self.edu_degree = tk.StringVar()
        self.edu_school = tk.StringVar()
        self.edu_location = tk.StringVar()
        self.edu_dates = tk.StringVar()
        rows = [("Degree", self.edu_degree), ("School", self.edu_school),
                ("Location", self.edu_location), ("Dates", self.edu_dates)]
        for i, (lbl, var) in enumerate(rows):
            ttk.Label(form, text=lbl).grid(row=i, column=0, sticky="w")
            ttk.Entry(form, textvariable=var).grid(row=i, column=1, sticky="ew", pady=2)
        ttk.Label(form, text="Details").grid(row=4, column=0, sticky="nw")
        self.edu_details = tk.Text(form, height=6, wrap="word")
        self.edu_details.grid(row=4, column=1, sticky="ew", pady=2)
        ttk.Label(form, foreground="#777", text="**bold** works for inline labels").grid(
            row=5, column=1, sticky="w")
        ttk.Button(form, text="Update entry", command=self._edu_commit).grid(
            row=6, column=1, sticky="e", pady=6)
        self._edu_refresh()

    @staticmethod
    def _edu_label(e):
        return e.get("degree") or "(degree)"

    def _edu_refresh(self, select=None):
        self.edu_lb.delete(0, "end")
        for e in self.data["education"]:
            self.edu_lb.insert("end", self._edu_label(e))
        n = len(self.data["education"])
        idx = select if isinstance(select, int) and 0 <= select < n else (0 if n else None)
        if idx is not None:
            self.edu_lb.selection_clear(0, "end")
            self.edu_lb.selection_set(idx)
            self._edu_load(idx)
        else:
            self._edu_sel = None
            self._edu_clear()

    def _edu_clear(self):
        for v in (self.edu_degree, self.edu_school, self.edu_location, self.edu_dates):
            v.set("")
        self._set_text(self.edu_details, "")

    def _edu_load(self, idx):
        self._edu_sel = idx
        e = self.data["education"][idx]
        self.edu_degree.set(e.get("degree", ""))
        self.edu_school.set(e.get("school", ""))
        self.edu_location.set(e.get("location", ""))
        self.edu_dates.set(e.get("dates", ""))
        self._set_text(self.edu_details, e.get("details", ""))

    def _edu_on_select(self):
        sel = self.edu_lb.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx == self._edu_sel:
            return
        self._edu_commit()
        self._edu_load(idx)

    def _edu_commit(self):
        idx = self._edu_sel
        if idx is None or idx >= len(self.data["education"]):
            return
        e = self.data["education"][idx]
        e["degree"] = self.edu_degree.get().strip()
        e["school"] = self.edu_school.get().strip()
        e["location"] = self.edu_location.get().strip()
        e["dates"] = self.edu_dates.get().strip()
        e["details"] = self.edu_details.get("1.0", "end").strip()
        self.edu_lb.delete(idx, idx)
        self.edu_lb.insert(idx, self._edu_label(e))
        self.edu_lb.selection_set(idx)

    def _edu_add(self):
        self._edu_commit()
        self.data["education"].append(
            {"degree": "New degree", "school": "School", "location": "",
             "dates": "", "details": ""})
        self._edu_refresh(select=len(self.data["education"]) - 1)

    def _edu_delete(self):
        if self._edu_sel is None:
            return
        del self.data["education"][self._edu_sel]
        self._edu_sel = None
        self._edu_refresh()

    # ------------------------------------------------------------ Skills ----
    def _build_skills(self, nb):
        tab = ttk.Frame(nb, padding=12)
        nb.add(tab, text="Skills")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        ttk.Label(tab, text="One group per line —  Label: items").grid(
            row=0, column=0, sticky="w")
        self.skills_text = tk.Text(tab, height=10, wrap="word")
        self.skills_text.grid(row=1, column=0, sticky="nsew", pady=6)
        lines = ["%s: %s" % (g[0], g[1]) for g in self.data["skills"] if len(g) >= 2]
        self._set_text(self.skills_text, "\n".join(lines))

    def _commit_skills(self):
        out = []
        for ln in self.skills_text.get("1.0", "end").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            if ":" in ln:
                lbl, items = ln.split(":", 1)
                out.append([lbl.strip(), items.strip()])
            else:
                out.append([ln, ""])
        self.data["skills"] = out

    # -------------------------------------------------------------- Save ----
    def _save(self):
        self._commit_personal()
        self._roles_commit()
        self._exp_commit()
        self._edu_commit()
        self._commit_skills()
        try:
            apply.save_content(self.data)
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc))
            return
        self.status.config(text="Saved to content.json — restart Rapid Apply to apply.")
        messagebox.showinfo(
            "Saved", "Content saved to content.json.\n\n"
            "Close and reopen Rapid Apply for the changes to take effect.")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
