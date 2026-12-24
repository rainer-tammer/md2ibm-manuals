#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# -----------------------------------------------------------------------------
# build-all.py - run md2ibm.py over every .md file of the listed repositories,
#                once per page size.
#
# Copyright (C) 2026 Rainer Tammer
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version. It is distributed WITHOUT ANY WARRANTY; see the GNU
# General Public License for details: <https://www.gnu.org/licenses/>.
#
# Output:  <out>/<project>/<size>/<path of the .md, suffix replaced>.html|.pdf
#          <out>/MANIFEST.txt (document, title, pages per size)
#
# Usage:   build-all.py --repos DIR --out DIR [--sizes a4,letter] [--jobs N]
#                       [--only PROJECT] [--no-pdf]
#          build-all.py -h | --help | -V | --version
#
# --repos is the directory that holds the checkouts named in PROJECTS.
# Version, copyright line and cover texts per project are set in PROJECTS.
# Title page: label DOC_TYPE, title colour ACCENT, logo.svg beside this script.
# Commit, date and branch are read from git.
# -----------------------------------------------------------------------------
import argparse
import concurrent.futures
import datetime
import os
import re
import subprocess
import sys
import tempfile

VERSION = "1.0"              # kept in step with md2ibm.py by hand
HERE = os.path.dirname(os.path.abspath(__file__))
CONVERTER = os.path.join(HERE, "md2ibm.py")
SIZES = ("a4", "letter")

PROJECTS = {
    "decode_cer": {
        "version": "1.4.6", "prefix": "DCER", "author": "Rainer Tammer",
        "copyright": "© Copyright Rainer Tammer 2021, 2026",
        "base_url": "https://github.com/rainer-tammer/decode_cer/blob/%(branch)s/",
        "readme_subtitle": "Certificate Toolbox: Installation, Configuration, and Reference",
    },
    "fetchconfig": {
        "version": "9.80", "prefix": "FCFG", "author": "Everton da Silva Marques, Rainer Tammer and others",
        "copyright": "© Copyright 2006, 2026 Everton da Silva Marques, Rainer Tammer and others",
        "base_url": "https://github.com/rainer-tammer/fetchconfig/blob/%(branch)s/",
        "readme_subtitle": "Network Device Configuration Backup: Installation, Usage, and Reference",
    },
    "fetchconfig-web": {
        "version": "2.19", "prefix": "FCWB", "author": "Rainer Tammer",
        "copyright": "© Copyright Rainer Tammer 2026",
        "base_url": "https://github.com/rainer-tammer/fetchconfig-web/blob/%(branch)s/",
        "readme_subtitle": "Web Front End for fetchconfig: Installation, Configuration, and Reference",
    },
}
DOC_TYPE = "Documentation"
LOGO = os.path.join(HERE, "logo.svg")      # title-page logo, used when the file exists
ACCENT = "#0056b3"                         # title colour (the logo's blue)

# Source defects that change the rendering (also on GitHub). Applied to a
# temporary copy; a replacement whose left side is not found is skipped.
PATCHES = {
    ("decode_cer", "README.md"): [
        # "+ " at line start opens a nested list
        ('a newly generated private key is HTTPS\n  + "Allow conversion" gated',
         'a newly generated private key is\n  HTTPS + "Allow conversion" gated'),
        # unescaped "|" inside a code span splits the table cell
        ("**`decode_cer vX.Y.Z | openssl vX.Y.Z`**", "**`decode_cer vX.Y.Z \\| openssl vX.Y.Z`**"),
    ],
}
# decode_cer cb4cb80 (1.4.6): README.md is UTF-8 encoded twice. Every byte of a
# non-ASCII character was read as Latin-1 and written as UTF-8 again, so an em
# dash arrives as U+00E2 U+0080 U+0094. One replacement per affected character.
PATCHES[("decode_cer", "README.md")] += [
    (c.encode("utf-8").decode("latin-1"), c)
    for c in "\u2014\u2192\u2026\u00a7\u2713\u2013\u00b7\u2194\u26a0\u2265"
             "\u2717\u2264\u00a9\u21e5\u21d2\u00f6\u00fc\u00e4\u00df"]


def git(repo, *args):
    out = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, timeout=60)
    return out.stdout.strip() if out.returncode == 0 else ""


def documents(repo):
    """Every .md below repo (hidden directories skipped), README.md first."""
    found = []
    for d, dirs, files in os.walk(repo):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        found += [os.path.relpath(os.path.join(d, f), repo) for f in files if f.lower().endswith(".md")]
    return sorted(found, key=lambda p: (p != "README.md", p.count(os.sep), p.lower()))


def build(job):
    """One document in every requested size. Returns (project, rel, title, {size: pages}, error)."""
    project, repo, rel, seq, info, sizes, out, pdf = job
    cfg = PROJECTS[project]
    src = os.path.join(repo, rel)
    text = open(src, encoding="utf-8").read()
    tmp = None
    for old, new in PATCHES.get((project, rel.replace(os.sep, "/")), []):
        text = text.replace(old, new)
    if text != open(src, encoding="utf-8").read():
        tmp = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        tmp.write(text)
        tmp.close()
    heading = re.search(r"(?m)^# +(.+?)\s*$", text)
    title = re.sub(r"\s*\{[^{}]*\}\s*$", "", heading.group(1)) if heading else rel
    version = cfg["version"]
    legal = re.match(r"(?i)(license|copying)", os.path.basename(rel))
    number = "%s-%s-%02d" % (cfg["prefix"], version.replace(".", "").zfill(4), seq)
    branch = (", branch " + info["branch"]) if info["branch"] not in ("", "main", "master") else ""
    edition = "%s. This edition applies to Version %s of %s. Generated from %s%s, commit %s (%s)." % (
        datetime.date.today().strftime("%B %Y"), version, project, rel.replace(os.sep, "/"),
        branch, info["commit"], info["date"])
    cmd = [sys.executable, CONVERTER, tmp.name if tmp else src, "--doc-path", src, "--source-root", repo,
           "--local-docs", "--base-url", cfg["base_url"] % {"branch": info["branch"] or "main"},
           "--doc-type", DOC_TYPE, "--accent", ACCENT, "--author", cfg["author"],
           "--doc-number", number, "--doc-version", version, "--edition", edition,
           # licence texts are not the project's own work: no copyright claim in their footer
           "--copyright", ("%s Version %s" % (project, version)) if legal else cfg["copyright"]]
    if os.path.isfile(LOGO):
        cmd += ["--logo", LOGO]
    if rel == "README.md":
        cmd += ["--title", project, "--subtitle", cfg["readme_subtitle"]]
    else:
        cmd += ["--subtitle", "%s Version %s" % (project, version)]
    pages, error = {}, ""
    try:
        for size in sizes:
            stem = os.path.join(out, project, size, os.path.splitext(rel)[0])
            os.makedirs(os.path.dirname(stem), exist_ok=True)
            run = cmd + ["--page-size", size, "-o", stem + ".html"] + (["--pdf", stem + ".pdf"] if pdf else [])
            res = subprocess.run(run, capture_output=True, text=True, timeout=1800)
            m = re.search(r"\((\d+) pages\)", res.stdout)
            pages[size] = int(m.group(1)) if m else 0
            warn = [x for x in res.stderr.splitlines() if x.startswith("md2ibm:")]
            if res.returncode != 0 or warn:
                error = (res.stderr.strip().splitlines() or ["exit %d" % res.returncode])[-1] \
                    if res.returncode != 0 else "; ".join(warn)
                if res.returncode != 0:
                    break
    finally:
        if tmp:
            os.unlink(tmp.name)
    return project, rel, title, pages, error


def main():
    ap = argparse.ArgumentParser(description="Convert every .md of the configured repositories with md2ibm.py",
                                 epilog="Copyright (C) 2026 Rainer Tammer, GNU GPL version 3 or later.")
    ap.add_argument("-V", "--version", action="version", version="build-all.py " + VERSION)
    ap.add_argument("--repos", required=True, help="directory holding the repository checkouts")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--sizes", default="a4,letter", help="comma-separated page sizes (a4, letter)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--only", action="append", choices=sorted(PROJECTS), help="build only this project (repeatable)")
    ap.add_argument("--no-pdf", action="store_true", help="HTML only")
    args = ap.parse_args()

    sizes = [x.strip().lower() for x in args.sizes.split(",") if x.strip()]
    if not sizes or any(x not in SIZES for x in sizes):
        ap.error("--sizes: choose from %s" % ", ".join(SIZES))
    if not os.path.isdir(args.repos):
        ap.error("--repos: not a directory: %s" % args.repos)
    if args.jobs < 1:
        ap.error("--jobs must be at least 1")
    if not os.path.isfile(CONVERTER):
        ap.error("md2ibm.py not found beside this script")

    jobs = []
    for project in args.only or sorted(PROJECTS):
        repo = os.path.join(os.path.abspath(args.repos), project)
        if not os.path.isdir(repo):
            ap.error("repository not found: %s" % repo)
        commit, date = (git(repo, "log", "-1", "--format=%h|%ad", "--date=short").split("|") + ["", ""])[:2]
        info = {"commit": commit or "unknown", "date": date or "unknown",
                "branch": git(repo, "branch", "--show-current")}
        for seq, rel in enumerate(documents(repo)):
            jobs.append((project, repo, rel, seq, info, sizes, os.path.abspath(args.out), not args.no_pdf))

    results, failed = [], 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for project, rel, title, pages, error in pool.map(build, jobs):
            results.append((project, rel, title, pages))
            state = "FAILED: " + error if error and not all(pages.get(s) for s in sizes) and not args.no_pdf \
                else ("warning: " + error if error else "ok")
            failed += state.startswith("FAILED")
            print("%-16s %-46s %s  %s" % (project, rel, " ".join("%s=%s" % (s, pages.get(s, "-")) for s in sizes), state),
                  flush=True)

    manifest = os.path.join(args.out, "MANIFEST.txt")
    old = {}
    if os.path.isfile(manifest) and args.only:               # keep the rows of projects not rebuilt
        for line in open(manifest, encoding="utf-8").read().splitlines()[2:]:
            if line.split("\t")[0] not in args.only:
                old[tuple(line.split("\t")[:2])] = line
    rows = dict(old)
    for project, rel, title, pages in results:
        rows[(project, rel)] = "\t".join([project, rel.replace(os.sep, "/"), title] + [str(pages.get(s, "")) for s in sizes])
    with open(manifest, "w", encoding="utf-8") as f:
        f.write("\t".join(["project", "document", "title"] + ["pages_" + s for s in sizes]) + "\n")
        f.write("\t".join(["-------", "--------", "-----"] + ["-----" for _ in sizes]) + "\n")
        f.write("\n".join(rows[k] for k in sorted(rows, key=lambda k: (k[0], k[1] != "README.md", k[1].lower()))) + "\n")
    print("%d documents, %d failed, manifest: %s" % (len(results), failed, manifest))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
