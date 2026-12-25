#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# -----------------------------------------------------------------------------
# md2ibm.py - Markdown -> semantic HTML5 in the style of an early-2000s
#             technical manual (outdented sans headings, serif body, ruled
#             notices, flat screen boxes, horizontal-rule tables), with an
#             optional paginated PDF (A4 or letter).
#
# Copyright (C) 2026 Rainer Tammer
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
# more details: <https://www.gnu.org/licenses/>.
#
# Documentation: README.md (installation on Linux and Windows, options,
# input reference, limits).
#
# The page design is loosely modelled on IBM technical manuals of the early
# 2000s. This project is not affiliated with, endorsed by or sponsored by
# International Business Machines Corporation. IBM is a trademark of
# International Business Machines Corporation. See "Notices" in README.md.
#
# Usage:   md2ibm.py README.md -o manual.html [--pdf manual.pdf] [options]
#          md2ibm.py -h | --help
#          md2ibm.py -V | --version
#
# Needs:   markdown-it-py            (parser, required)
#          PyYAML                    (front matter, optional)
#          mdit-py-plugins           (definition lists, optional)
#          @mermaid-js/mermaid-cli   (mmdc; ```mermaid -> inline SVG, optional)
#          weasyprint                (--pdf, optional)
#
# Input mapping
#   front matter / --title ...      -> <header class="ibm-cover"> (title page:
#                                      label and --logo on top, title in the
#                                      accent colour, number and edition below)
#   first H1                        -> h1.ibm-title (cover)
#   H2                              -> <section class="ibm-section"><h2>
#   > [!NOTE] / :::attention /
#   <note type="caution"> /
#   > **Lead-in.** text             -> <aside class="ibm-note ibm-note--TYPE">
#   ```syntax / ```railroad         -> <pre class="ibm-syntax">
#   ```mermaid                      -> <figure class="ibm-figure"> inline SVG
#   any other fence / indented code -> <pre class="ibm-screen">
#   "- `term` - text" lists, deflist-> <dl class="ibm-parml">
#   pipe tables                     -> <table class="ibm-table">
#
# render-doc directives (HTML comments, as used by the fetchconfig manuals)
#   ## Title {#id} {nav: x} {.cls}  -> explicit heading id / class
#   <!--nav-group: Name-->          -> part heading in the contents
#   <!--stats--> value | label      -> facts table ({version} = --doc-version)
#   <!--tabs--> <!--tab: Label-->   -> consecutive h4 blocks
#   <!--flag: TAG | REQ--> ...      -> <dl class="ibm-parml"> entry
#   <!--exit-list--> - N | text     -> <table class="ibm-exit">
#   [^N] and "[^N]: text" runs      -> numbered notes, set where they are defined
#   <!--MERMAID ... MERMAID-->      -> figure; the ```text fallback before it is dropped
#   - [ ] / - [x] items             -> check-box list
#   ![alt](local file)              -> embedded as a data: URI (self-contained HTML)
#   > [!warn] Title / [!plain]      -> notice with a bold lead-in title
#   ```railroad + diagram name      -> cached SVG from --syntax-cache
# -----------------------------------------------------------------------------
import argparse
import base64
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

# Kept in step with README.md and build-all.py by hand.
VERSION = "1.0"

esc = html.escape

# -----------------------------------------------------------------------------
# Stylesheet: the reference sheet (page size and copyright line are parameters),
# followed by the extensions the reference does not cover.
# -----------------------------------------------------------------------------
REFERENCE_CSS = r"""
:root {
  --ibm-blue: %(accent)s;
  --ibm-ink: #000000;
  --ibm-bg: #ffffff;
  --ibm-screen-bg: #f4f4f4;
  --ibm-border: #888888;
  --font-sans: Helvetica, "Helvetica Neue", Arial, sans-serif;
  --font-serif: "Times New Roman", Times, Georgia, serif;
  --font-mono: "Courier New", Courier, monospace;
  --margin-left-col: 13rem;
}

@page {
  size: %(page_size)s;
  margin: 0.9in 0.8in 0.9in 1.75in;
  @top-left {
    content: string(chapter-title);
    font-family: var(--font-sans);
    font-size: 8.5pt;
    border-bottom: 0.5pt solid #000;
    width: 100%%;
  }
  @bottom-left {
    content: "%(copyright)s";
    font-family: var(--font-sans);
    font-size: 8pt;
  }
  @bottom-right {
    content: counter(page);
    font-family: var(--font-sans);
    font-weight: bold;
    font-size: 9pt;
  }
}

* {
  box-sizing: border-box;
}

body {
  background: var(--ibm-bg);
  color: var(--ibm-ink);
  font-family: var(--font-serif);
  font-size: 10.5pt;
  line-height: 1.45;
  margin: 0 auto;
  max-width: 56rem;
  padding: 2rem 2rem 4rem calc(var(--margin-left-col) + 2rem);
}

/* Cover Header */
.ibm-cover {
  margin-left: calc(-1 * var(--margin-left-col));
  border-top: 6pt solid var(--ibm-blue);
  border-bottom: 2pt solid var(--ibm-ink);
  padding: 1.5rem 0 1.25rem 0;
  margin-bottom: 2.5rem;
}

.ibm-brand {
  font-family: var(--font-sans);
  font-weight: 900;
  font-size: 20pt;
  letter-spacing: 0.12em;
  color: var(--ibm-blue);
  margin-bottom: 0.25rem;
}

.ibm-doc-type {
  font-family: var(--font-sans);
  font-size: 9pt;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 1.5rem;
}

.ibm-title {
  font-family: var(--font-sans);
  font-size: 22pt;
  font-weight: 700;
  line-height: 1.15;
  margin: 0 0 0.5rem 0;
}

.ibm-subtitle {
  font-family: var(--font-sans);
  font-size: 12pt;
  font-weight: 400;
  margin: 0 0 1.5rem 0;
}

.ibm-pub-number {
  font-family: var(--font-mono);
  font-size: 9.5pt;
  font-weight: bold;
}

/* Outdented Headings & Rules */
h2 {
  string-set: chapter-title content();
  font-family: var(--font-sans);
  font-size: 14pt;
  font-weight: 700;
  margin: 2.25rem 0 0.75rem calc(-1 * var(--margin-left-col));
  padding-top: 0.4rem;
  border-top: 1.25pt solid var(--ibm-ink);
  page-break-after: avoid;
}

h3 {
  font-family: var(--font-sans);
  font-size: 11.5pt;
  font-weight: 700;
  margin: 1.5rem 0 0.5rem calc(-1 * var(--margin-left-col));
  page-break-after: avoid;
}

h4 {
  font-family: var(--font-sans);
  font-size: 10.5pt;
  font-weight: 700;
  margin: 1.1rem 0 0.35rem 0;
  page-break-after: avoid;
}

p {
  margin: 0 0 0.75rem 0;
}

/* Inline Code & UI Elements */
code, .ibm-cmd {
  font-family: var(--font-mono);
  font-size: 9.5pt;
}

.ibm-ui {
  font-family: var(--font-sans);
  font-weight: 700;
  font-size: 9.5pt;
}

/* Screen & Railroad Syntax Blocks */
.ibm-screen {
  background: var(--ibm-screen-bg);
  border: 0.75pt solid var(--ibm-border);
  font-family: var(--font-mono);
  font-size: 9pt;
  line-height: 1.35;
  padding: 0.65rem 0.85rem;
  margin: 0.9rem 0;
  overflow-x: auto;
  page-break-inside: avoid;
}

.ibm-syntax {
  background: transparent;
  border-left: 2pt solid var(--ibm-ink);
  font-family: var(--font-mono);
  font-size: 9pt;
  line-height: 1.25;
  padding: 0.4rem 0 0.4rem 0.75rem;
  margin: 0.9rem 0;
  overflow-x: auto;
  page-break-inside: avoid;
}

/* Admonitions (Note, Attention, Caution, Danger) */
.ibm-note {
  border-top: 1pt solid var(--ibm-ink);
  border-bottom: 1pt solid var(--ibm-ink);
  padding: 0.55rem 0;
  margin: 1rem 0;
  page-break-inside: avoid;
}

.ibm-note--danger,
.ibm-note--caution {
  border: 1.5pt solid var(--ibm-ink);
  padding: 0.65rem 0.8rem;
}

.ibm-note-label {
  font-family: var(--font-sans);
  font-weight: 700;
  font-size: 9.5pt;
  margin-right: 0.4rem;
}

/* Parameter Lists */
.ibm-parml {
  margin: 0.75rem 0;
}

.ibm-pt {
  font-family: var(--font-mono);
  font-weight: 700;
  font-size: 9.5pt;
  margin-top: 0.5rem;
}

.ibm-pd {
  margin: 0.15rem 0 0.5rem 1.5rem;
}

/* Tables */
.ibm-table {
  width: 100%%;
  border-collapse: collapse;
  margin: 1rem 0;
  font-size: 9.5pt;
  page-break-inside: avoid;
}

.ibm-table th {
  font-family: var(--font-sans);
  font-weight: 700;
  text-align: left;
  border-top: 1.5pt solid var(--ibm-ink);
  border-bottom: 1pt solid var(--ibm-ink);
  padding: 0.4rem 0.5rem;
}

.ibm-table td {
  vertical-align: top;
  border-bottom: 0.5pt solid #cccccc;
  padding: 0.4rem 0.5rem;
}

.ibm-table tbody tr:last-child td {
  border-bottom: 1.5pt solid var(--ibm-ink);
}

/* Responsive fallback for narrow screens */
@media screen and (max-width: 768px) {
  body {
    padding: 1.25rem;
  }
  .ibm-cover, h2, h3 {
    margin-left: 0;
  }
}

@media print {
  body {
    max-width: none;
    padding: 0;
  }
  .ibm-cover, h2, h3 {
    margin-left: -1.15in;
  }
}
"""

EXTENSION_CSS = r"""
/* ==========================================================================
   Extensions (not part of the reference sheet): contents, figures, lists,
   long-block pagination, screen sizes from the type rules, link colours.
   ========================================================================== */
html { -webkit-text-size-adjust: 100%%; text-size-adjust: 100%%; }

h1, h2, h3, h4, .ibm-table th, .ibm-note-label { letter-spacing: -0.01em; }
h1 code, h2 code, h3 code, h4 code { font-size: 0.92em; font-weight: 700; }

a { color: var(--ibm-blue); }
hr { border: 0; border-top: 0.5pt solid var(--ibm-ink); margin: 1.5rem 0; }
ul, ol { margin: 0 0 0.75rem 0; padding-left: 1.35rem; }
li { margin: 0 0 0.3rem 0; }
li > ul, li > ol { margin: 0.3rem 0 0.3rem 0; }
ul ul { list-style: "\2013\00a0\00a0"; }
li > p { margin-bottom: 0.35rem; }
blockquote { margin: 0.9rem 0 0.9rem 1.5rem; }
img { max-width: 100%%; height: auto; }
p, li, dd { orphans: 2; widows: 2; }
.ibm-lead { page-break-after: avoid; }

/* Cover extras */
.ibm-logo-bar { line-height: 1.1; }
.ibm-logo { float: right; margin: 0 0 0.5rem 1.5rem; }
.ibm-title { color: var(--ibm-blue); }

/* Open title page (default): label and logo on top, large title, no frame */
.ibm-cover.ibm-cover--open {
  border-top: 0; border-bottom: 0.5pt solid var(--ibm-ink); padding: 0.5rem 0 1.25rem 0;
}
.ibm-cover--open .ibm-logo-bar { min-height: 0.8in; margin-bottom: 2.25rem; }
.ibm-cover--open .ibm-doc-type { margin: 0; padding-top: 0.24in; }
.ibm-cover--open .ibm-brand { font-size: 12pt; margin: 0; padding-top: 0.1in; }
.ibm-cover--open .ibm-brand + .ibm-doc-type { padding-top: 0.05in; }
.ibm-cover--open .ibm-title { font-size: 30pt; margin-bottom: 0.9rem; }
.ibm-cover--open .ibm-subtitle { font-size: 13pt; max-width: 34rem; margin-bottom: 2.5rem; }
.ibm-cover-foot { display: flex; justify-content: space-between; align-items: flex-end; }
.ibm-cover-foot .ibm-edition { margin: 0 2rem 0 0; }
.ibm-cover-foot .ibm-pub-number { font-size: 8.5pt; font-weight: normal; white-space: nowrap; margin-left: auto; }
.ibm-edition {
  font-family: var(--font-sans);
  font-size: 8.5pt;
  margin: 0.9rem 0 0 0;
  max-width: 34rem;
}

/* Contents */
.ibm-toc ol { list-style: none; margin: 0 0 2rem 0; padding: 0; }
.ibm-toc li { margin: 0; font-family: var(--font-sans); font-size: 9.5pt; line-height: 1.5; }
.ibm-toc li.ibm-toc-l1 { font-weight: 700; margin-top: 0.3rem; }
.ibm-toc li.ibm-toc-l2 { padding-left: 1.25rem; }
.ibm-toc li.ibm-toc-part {
  font-size: 8.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
  border-bottom: 0.5pt solid var(--ibm-ink); margin: 0.9rem 0 0.2rem 0; page-break-after: avoid;
}
.ibm-toc li.ibm-toc-part:first-child { margin-top: 0; }
.ibm-toc a { color: inherit; text-decoration: none; }
.ibm-toc a:hover { text-decoration: underline; }

/* Notices: block variant, and the remaining notice types */
.ibm-note-text > p:first-child { display: inline; }
div.ibm-note-text { display: contents; }
div.ibm-note-text > :last-child { margin-bottom: 0; }
div.ibm-note-text > p:first-child + * { margin-top: 0.5rem; }
.ibm-note--danger .ibm-note-label,
.ibm-note--caution .ibm-note-label { text-transform: uppercase; }

/* Parameter lists: glossary-style (non-code) terms are set in sans */
.ibm-pt code { font-weight: 700; }
.ibm-pt--term { font-family: var(--font-sans); }
.ibm-pt { page-break-after: avoid; }
.ibm-pq { font-family: var(--font-sans); font-weight: 400; font-size: 8.5pt; margin-left: 0.6em; }
.ibm-pq code { font-size: 8.5pt; font-weight: 400; }
.ibm-flags > .ibm-pt { margin-top: 0.9rem; }

/* Numbered notes ("[^N]: text" definitions) and their references */
.ibm-fnref { font-family: var(--font-sans); font-size: 0.7em; line-height: 0; }
.ibm-fnref a { text-decoration: none; }
.ibm-fn { margin: 0.75rem 0 1rem 0; font-size: 9.5pt; }
.ibm-fn-label { font-family: var(--font-sans); font-weight: 700; font-size: 9.5pt; margin: 0 0 0.3rem 0; }
.ibm-fn ol { margin: 0; padding-left: 1.6rem; }
.ibm-fn li { margin-bottom: 0.3rem; }
.ibm-fn code { font-size: 8.5pt; }

/* Check-box lists */
ul.ibm-tasks { list-style: none; padding-left: 0.2rem; }
li.ibm-task { list-style: none; }
.ibm-box {
  display: inline-block; width: 8pt; height: 8pt; border: 0.75pt solid var(--ibm-ink);
  margin-right: 5pt; vertical-align: -1pt; text-align: center;
  font: 700 7pt/7pt Helvetica, Arial, sans-serif;
}

/* Exit / return code lists */
.ibm-exit { border-collapse: collapse; margin: 0.35rem 0 0.75rem 0; }
.ibm-exit th {
  font-family: var(--font-mono); font-weight: 700; font-size: 9.5pt;
  text-align: right; vertical-align: top; white-space: nowrap; padding: 0.1rem 0.8rem 0.1rem 0;
}
.ibm-exit td { vertical-align: top; padding: 0.1rem 0; }
.ibm-exit tr { page-break-inside: avoid; }
.ibm-pd > :last-child { margin-bottom: 0; }

/* Tables */
.ibm-table-wrap { overflow-x: auto; margin: 1rem 0; }
.ibm-table-wrap > .ibm-table { margin: 0; }
.ibm-table td code, .ibm-table th code { font-size: 8.5pt; }
.ibm-table code.ibm-brk { overflow-wrap: anywhere; }
.ibm-table code.ibm-nb { white-space: nowrap; }
.ibm-table tr { page-break-inside: avoid; }
.ibm-table--long { page-break-inside: auto; }
.ibm-table--dense th, .ibm-table--dense td { padding-left: 0.3rem; padding-right: 0.3rem; }
.ibm-table--dense th code { font-size: 8pt; }
.ibm-table--facts { width: auto; min-width: 60%%; }
.ibm-table--facts th {
  border-top: 0; border-bottom: 0.5pt solid #cccccc; white-space: nowrap; padding-right: 1.5rem;
}
.ibm-table--facts tr:first-child > * { border-top: 1.5pt solid var(--ibm-ink); }
.ibm-table--facts tbody tr:last-child > th { border-bottom: 1.5pt solid var(--ibm-ink); }

/* Screen blocks */
.ibm-screen code, .ibm-syntax code { font-size: inherit; }
.ibm-screen--long { page-break-inside: auto; }
.ibm-wrap { display: none; }                 /* print-only line break inside an overlong line */

/* Figures (line art rendered from diagram source) */
.ibm-figure { margin: 1.1rem 0 1.25rem 0; page-break-inside: avoid; }
.ibm-figure-art { overflow-x: auto; }
.ibm-figure svg { display: block; height: auto; }
.ibm-figure figcaption {
  font-family: var(--font-sans);
  font-size: 9pt;
  margin-top: 0.5rem;
}
.ibm-figure-label { font-weight: 700; }
figure.ibm-syntax { margin-left: 0; margin-right: 0; }
figure.ibm-syntax figcaption code { font-size: 8.5pt; }
.ibm-print-only { display: none; }

@media screen {
  body { font-size: 15px; }
  code, .ibm-cmd, .ibm-pt, .ibm-ui { font-size: 13.5px; }
  .ibm-screen, .ibm-syntax { font-size: 13px; }
  .ibm-table { font-size: 13.5px; }
  .ibm-table td code, .ibm-table th code { font-size: 12.5px; }
  p code, li code, dd code, .ibm-note code { overflow-wrap: anywhere; }
  .ibm-figure svg { width: var(--sw); min-width: min(var(--smin), var(--sw)); max-width: 100%%; }
}
@media screen and (min-width: 769px) {
  .ibm-section > p, .ibm-section > ul, .ibm-section > ol,
  .ibm-section > dl, .ibm-section > blockquote, .ibm-section > .ibm-note { max-width: 65ch; }
  .ibm-toc { margin-bottom: 3rem; }
}
@media screen and (max-width: 768px) {
  .ibm-pd { margin-left: 1rem; }
  .ibm-brand { font-size: 15pt; }
  .ibm-cover--open .ibm-title { font-size: 22pt; }
  .ibm-cover-foot { display: block; }
  .ibm-cover-foot .ibm-pub-number { margin-top: 0.6rem; }
  .ibm-title { font-size: 19pt; }
}

@page :first {
  @top-left { content: none; border-bottom: none; }
  @bottom-left { content: none; }
  @bottom-right { content: none; }
}
@page {
  @top-left { vertical-align: bottom; padding-bottom: 3pt; margin-bottom: 0.3in;
              margin-left: -1.15in; width: %(wide_w).2fin; }
  @bottom-left { vertical-align: top; padding-top: 0.25in; }
  @bottom-right { vertical-align: top; padding-top: 0.25in; }
}
@page ibm-landscape {
  size: %(page_size)s landscape;
  margin: 0.9in 0.8in 0.9in 0.8in;
  @top-left { margin-left: 0; width: 100%%; }
}

@media print {
  a { color: inherit; text-decoration: none; }
  .ibm-screen-only { display: none; }
  .ibm-print-only { display: block; }

  /* Cover on a page of its own, contents on the next */
  .ibm-cover { margin-top: 1.6in; page-break-after: always; }
  .ibm-cover.ibm-cover--open {
    border-bottom: 0; margin-top: 0.35in; padding: 0; position: relative; height: %(cover_h).2fin;
  }
  .ibm-cover--open .ibm-logo-bar { margin-bottom: 1.05in; }
  .ibm-cover--open .ibm-title { font-size: 32pt; }
  .ibm-cover--open .ibm-cover-foot { position: absolute; left: 0; right: 0; bottom: 0; }
  .ibm-toc { page-break-after: always; }
  .ibm-toc--short { page-break-after: auto; margin-bottom: 0.4in; }
  .ibm-toc h2 { margin-top: 0; }
  .ibm-toc li { font-size: 9pt; line-height: 1.38; }
  .ibm-toc li.ibm-toc-l1 { margin-top: 0.12rem; }
  .ibm-toc a { display: block; }
  .ibm-toc a::after { content: leader(dotted) target-counter(attr(href url), page); font-weight: 400; }
  .ibm-section:first-child > :first-child { margin-top: 0; }

  /* Long lines wrap instead of running off the sheet */
  .ibm-screen { white-space: pre-wrap; overflow-wrap: anywhere; overflow: visible; }
  .ibm-screen--fit { font-size: var(--fs, 8pt); padding-left: 0.5rem; padding-right: 0.5rem; }
  .ibm-wrap { display: inline; }
  .ibm-table-wrap, .ibm-figure-art { overflow: visible; }
  .ibm-table thead { display: table-header-group; }

  .ibm-figure svg { width: var(--pw); height: var(--ph); }
  .ibm-figure--wide, figure.ibm-syntax.ibm-figure--wide { margin-left: -1.15in; }
  /* Wide figure on a portrait page: art and caption turned 90 degrees counter-clockwise
     (top of the figure at the left edge). Header and footer are page margin boxes and stay. */
  .ibm-figure--rotated { position: relative; height: var(--rs); }
  .ibm-figure--rotated.ibm-figure--alone { page-break-before: always; }
  .ibm-figure--rotated .ibm-figure-turn {
    position: absolute; left: 0; top: 0; width: var(--rl);
    transform-origin: 0 0; transform: translate(0, var(--rl)) rotate(-90deg);
  }
  .ibm-figure--landscape, .ibm-lead--landscape { page: ibm-landscape; }
  .ibm-figure--landscape svg { margin-left: var(--pml); }
}
"""

# -----------------------------------------------------------------------------
# Notices
# -----------------------------------------------------------------------------
# Text the converter adds itself, by document language (--lang / front matter "lang").
# The first two letters select the set; an unknown language gets the English one.
LABELS = {
    "en": {"contents": "Contents", "figure": "Figure", "part": "Part %d of %d", "syntax": "Syntax diagram",
           "note": "Note:", "tip": "Tip:", "important": "Important:", "attention": "Attention:",
           "restriction": "Restriction:", "caution": "Caution:", "danger": "Danger:"},
    "de": {"contents": "Inhaltsverzeichnis", "figure": "Abbildung", "part": "Teil %d von %d",
           "syntax": "Syntaxdiagramm",
           "note": "Hinweis:", "tip": "Tipp:", "important": "Wichtig:", "attention": "Achtung:",
           "restriction": "Einschr\u00e4nkung:", "caution": "Vorsicht:", "danger": "Gefahr:"},
}
TEXT = dict(LABELS["en"])                    # labels of the document being converted, set by convert()


def set_language(lang):
    """Select the label set for a document language such as "de" or "de-DE"."""
    TEXT.clear()
    TEXT.update(LABELS.get(str(lang or "en")[:2].lower(), LABELS["en"]))


NOTE_TYPES = {
    # source keyword -> (css modifier, printed label)
    "note": ("note", "Note:"),
    "tip": ("tip", "Tip:"),
    "hint": ("tip", "Tip:"),
    "important": ("important", "Important:"),
    "attention": ("attention", "Attention:"),
    "warning": ("attention", "Attention:"),
    "restriction": ("restriction", "Restriction:"),
    "caution": ("caution", "Caution:"),
    "danger": ("danger", "Danger:"),
    # German source keywords
    "hinweis": ("note", "Note:"),
    "anmerkung": ("note", "Note:"),
    "tipp": ("tip", "Tip:"),
    "wichtig": ("important", "Important:"),
    "achtung": ("attention", "Attention:"),
    "warnung": ("attention", "Attention:"),
    "einschr\u00e4nkung": ("restriction", "Restriction:"),
    "vorsicht": ("caution", "Caution:"),
    "gefahr": ("danger", "Danger:"),
}
NOTE_KEYS = "|".join(NOTE_TYPES)
# "> [!type]" markers accept a few more spellings; "plain" is a box without a label
ALERT_TYPES = dict(NOTE_TYPES, warn=("attention", "Attention:"), info=("note", "Note:"),
                   plain=("plain", None), box=("plain", None), neutral=("plain", None))
# inline HTML that is passed through; any other <word> in prose is a placeholder, not markup
INLINE_HTML = {"a", "abbr", "b", "br", "cite", "code", "del", "dfn", "em", "i", "ins", "kbd", "mark",
               "q", "s", "samp", "small", "span", "strong", "sub", "sup", "u", "var", "wbr"}
BLOCK_HTML = INLINE_HTML | {"div", "p", "table", "thead", "tbody", "tr", "td", "th", "ul", "ol", "li",
                            "dl", "dt", "dd", "pre", "blockquote", "figure", "figcaption", "img",
                            "hr", "details", "summary", "section", "aside", "h1", "h2", "h3", "h4"}
DIRECTIVE_RE = re.compile(r"^\s*<!--\s*(tab:|flag:|nav-group:|/?(?:stats|tabs|flag|exit-list|footnotes)(?=\s*-->))(.*?)-->\s*$")


def normalise_directives(text, version=None):
    """Put every render-doc directive comment on a line of its own between blank
    lines (so it parses as a block at any depth), turn the stats block into a
    facts table and tab labels into h4 headings. Fences are skipped."""
    out, fence, stats, notes, diagram = [], None, None, False, None
    for line in text.split("\n"):
        if diagram is not None:                          # inside <!--MERMAID ... MERMAID-->
            if line.strip() == "MERMAID-->":
                out += ["", "```mermaid comment"] + diagram + ["```", ""]
                diagram = None
            else:
                diagram.append(line)
            continue
        if fence is None and stats is None and line.strip() == "<!--MERMAID":
            diagram = []
            continue
        m = FENCE_RE.match(line)
        fn = None if fence else re.match(r"^\[\^(\d+)\]:[ \t]+(\S.*)$", line)
        if fn:                                           # run of "[^N]: text" definitions
            if not notes:
                out += ["", "<!--footnotes-->", ""]
                notes = True
            out.append("- %s | %s" % fn.groups())
            continue
        if notes:
            if line.strip() and line[:1] in " \t":        # continuation of the last definition
                out.append("  " + line.strip())
                continue
            out += ["", "<!--/footnotes-->", ""]
            notes = False
        if fence:
            out.append(line)
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) and not m.group(3).strip():
                fence = None
            continue
        if m and stats is None:
            fence = m.group(2)
            out.append(line)
            continue
        d = DIRECTIVE_RE.match(line)
        key = d.group(1) if d else None
        if stats is not None:
            if key == "/stats":
                rows = "".join("<tr><th scope=\"row\">%s</th><td>%s</td></tr>\n" % (esc(lab), esc(val))
                               for val, lab in stats)
                if rows:
                    out += ["", '<table class="ibm-table ibm-table--facts"><tbody>', rows.rstrip("\n"),
                            "</tbody></table>", ""]
                stats = None
            elif "|" in line:
                val, lab = (x.strip() for x in line.split("|", 1))
                if "{version}" in val:
                    if not version:
                        continue
                    val = val.replace("{version}", version)
                stats.append((val, lab[:1].upper() + lab[1:]))
            continue
        if key == "stats":
            stats = []
        elif key in ("tabs", "/tabs"):
            out.append("")
        elif key == "tab:":
            out += ["", "#### %s" % d.group(2).strip(), ""]
        elif key:
            out += ["", line.strip(), ""]
        else:
            out.append(line)
    if notes:
        out += ["", "<!--/footnotes-->", ""]
    return "\n".join(out)

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")


def split_front_matter(text):
    """Return (meta dict, body). YAML front matter delimited by --- lines."""
    if not text.startswith("---"):
        return {}, text
    m = re.match(r"^---[ \t]*\n(.*?)\n(?:---|\.\.\.)[ \t]*\n", text, re.S)
    if not m:
        return {}, text
    raw, body = m.group(1), text[m.end():]
    try:
        import yaml
        meta = yaml.safe_load(raw) or {}
        if not isinstance(meta, dict):
            return {}, text
    except ImportError:
        meta = {}
        for line in raw.splitlines():
            if ":" in line and not line.lstrip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip("'\"")
    except Exception:
        return {}, text
    return {str(k).lower().replace("-", "_"): v for k, v in meta.items()}, body


def normalise_notices(text):
    """Rewrite :::type containers and <note type="..."> elements as GitHub-style
    alert blockquotes so the parser sees one notice syntax. Fences are skipped."""
    out, fence, box = [], None, False
    for line in text.split("\n"):
        m = FENCE_RE.match(line)
        if fence:
            out.append(("> " + line) if box else line)
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) \
                    and not m.group(3).strip():
                fence = None
            continue
        if m:
            fence = m.group(2)
            out.append(("> " + line) if box else line)
            continue
        if box:
            if line.strip() == ":::":
                box = False
                out.append("")
            else:
                out.append(("> " + line).rstrip())
            continue
        c = re.match(r"^:::+\s*\{?\.?(%s)\}?\s*(.*)$" % NOTE_KEYS, line, re.I)
        if c:
            box = True
            out += ["", "> [!%s]" % c.group(1).upper()]
            if c.group(2).strip():
                out.append("> **%s**" % c.group(2).strip())
            continue
        out.append(line)
    text = "\n".join(out)

    def dita(m):
        kind = (m.group(1) or "note").lower()
        kind = kind if kind in NOTE_TYPES else "note"
        body = m.group(2).strip().split("\n")
        return "\n\n> [!%s]\n%s\n\n" % (kind.upper(), "\n".join("> " + b.strip() for b in body))

    parts = re.split(r"(^\s*(?:`{3,}|~{3,}).*?^\s*(?:`{3,}|~{3,})\s*$)", text, flags=re.S | re.M)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"<note(?:\s+type=[\"']?(\w+)[\"']?)?\s*>(.*?)</note>",
                          dita, parts[i], flags=re.S | re.I)
    return "".join(parts)


# -----------------------------------------------------------------------------
# Diagrams: ```mermaid -> monochrome inline SVG, paginated for print
# -----------------------------------------------------------------------------
MERMAID_CONFIG = {
    "theme": "base",
    # Mermaid 12 defaults to the ELK layout and the "neo" look; dagre and
    # "classic" keep the compact line art (and the output of Mermaid 11)
    "layout": "dagre",
    "look": "classic",
    "htmlLabels": False,
    # black line art for every diagram type (flowchart, state, sequence, ER)
    "themeVariables": {
        "fontFamily": "Helvetica, Arial, sans-serif",
        "fontSize": "13px",
        "primaryColor": "#ffffff",
        "primaryTextColor": "#000000",
        "primaryBorderColor": "#000000",
        "lineColor": "#000000",
        "secondaryColor": "#ffffff",
        "tertiaryColor": "#ffffff",
        "edgeLabelBackground": "#ffffff",
        "clusterBkg": "#ffffff",
        "clusterBorder": "#000000",
        "background": "#ffffff",
        "mainBkg": "#ffffff",
        "nodeBorder": "#000000",
        "titleColor": "#000000",
        "noteBkgColor": "#ffffff",
        "noteBorderColor": "#000000",
        "noteTextColor": "#000000",
        "actorBkg": "#ffffff",
        "actorBorder": "#000000",
        "actorTextColor": "#000000",
        "actorLineColor": "#000000",
        "signalColor": "#000000",
        "signalTextColor": "#000000",
        "labelBoxBkgColor": "#ffffff",
        "labelBoxBorderColor": "#000000",
        "labelTextColor": "#000000",
        "loopTextColor": "#000000",
        "activationBkgColor": "#f2f2f2",
        "activationBorderColor": "#000000",
        "sequenceNumberColor": "#ffffff",
        "altBackground": "#ffffff",
        "compositeBackground": "#ffffff",
        "compositeTitleBackground": "#ffffff",
        "compositeBorder": "#000000",
        "transitionColor": "#000000",
        "transitionLabelColor": "#000000",
        "stateLabelColor": "#000000",
        "stateBkg": "#ffffff",
        "stateBorder": "#000000",
        "specialStateColor": "#000000",
        "innerEndBackground": "#000000",
        "labelBackgroundColor": "#ffffff",
        "secondaryBorderColor": "#000000",
        "tertiaryBorderColor": "#000000",
        "secondaryTextColor": "#000000",
        "tertiaryTextColor": "#000000",
        "textColor": "#000000",
        "attributeBackgroundColorOdd": "#ffffff",
        "attributeBackgroundColorEven": "#f2f2f2",
        "rowOdd": "#ffffff",
        "rowEven": "#f2f2f2"
    },
    # minNodeWidth: Mermaid 12 widens every node to 120px unless told otherwise
    "flowchart": {"htmlLabels": False, "curve": "basis", "nodeSpacing": 28,
                  "rankSpacing": 34, "padding": 8, "useMaxWidth": False,
                  "wrappingWidth": 270, "minNodeWidth": 0},
    # Mermaid 12 reads the spacing of state diagrams from this section (Mermaid 11:
    # from "flowchart") and wraps their labels at 120px unless told otherwise
    "state": {"useMaxWidth": False, "nodeSpacing": 28, "rankSpacing": 34,
              "wrappingWidth": 270, "minNodeWidth": 0},
    "er": {"useMaxWidth": False},
    # railroad-ebnf: keywords (rounded) and rule names (square) differ by shape only
    "railroad": {"terminalFill": "#ffffff", "nonTerminalFill": "#ffffff",
                 "commentFill": "#ffffff", "specialFill": "#ffffff", "strokeWidth": 1.25},
    "sequence": {"useMaxWidth": False, "mirrorActors": False,
                 "actorFontFamily": "Helvetica, Arial, sans-serif", "actorFontSize": 13,
                 "noteFontFamily": "Helvetica, Arial, sans-serif", "noteFontSize": 13,
                 "messageFontFamily": "Helvetica, Arial, sans-serif", "messageFontSize": 13},
}
SVG_NS = "http://www.w3.org/2000/svg"
PAGE_SIZES = {"letter": (8.5, 11.0), "a4": (8.27, 11.69)}
MIN_SCALE = 0.62          # 13px diagram text never prints below about 6pt
PX = 96.0


class Diagrams:
    def __init__(self, args, srcdir):
        self.mmdc = None if args.no_mermaid else (args.mmdc or shutil.which("mmdc"))
        # Chrome refuses its sandbox for root on Linux; elsewhere it stays on unless asked
        self.no_sandbox = args.chrome_no_sandbox or (hasattr(os, "geteuid") and os.geteuid() == 0)
        self.chrome = args.chrome or next(
            (p for p in map(shutil.which, ("google-chrome", "chromium", "chromium-browser")) if p), None)
        self.cache = args.cache_dir or os.path.join(tempfile.gettempdir(), "md2ibm-cache")
        pw, ph = PAGE_SIZES[args.page_size.lower()]
        self.col_w = pw - 0.8 - 1.75                 # reading column, inches
        self.wide_w = self.col_w + 1.15              # column + heading outdent
        self.fig_h = ph - 1.8 - 0.8                  # page body minus figure margins and caption
        self.land_w = ph - 1.6
        self.land_h = pw - 1.8 - 0.8
        self.rotate = getattr(args, "wide_figures", "rotate") != "landscape"
        self.turn_len = ph - 1.8 - 0.45              # rotated figure: room along the page (body minus margins)
        self.turn_cap = 0.5                          # rotated figure: caption and its gap, across the page
        self.count = 0
        self.syntax_dir = args.syntax_cache or os.path.join(srcdir, "tools", "syntax-cache")
        if not self.mmdc and not args.no_mermaid:
            print("md2ibm: mmdc not found - mermaid blocks are kept as source", file=sys.stderr)

    @staticmethod
    def prepare(source):
        """SVG-text labels (needed for print) are not HTML: mermaid leaves
        entities such as &rarr; undecoded and drops a bare '>'. Decode the
        former and write the latter as mermaid's own #gt; / #lt; escapes."""
        def label(m):
            parts = re.split(r"(<br\s*/?>)", m.group(1))
            for i in range(0, len(parts), 2):
                p = re.sub(r"&(?!lt;|gt;|amp;|quot;)#?\w+;", lambda e: html.unescape(e.group(0)), parts[i])
                p = p.replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&")
                parts[i] = p.replace(">", "#gt;").replace("<", "#lt;")
            return '"' + "".join(parts) + '"'
        return re.sub(r'"([^"\n]*)"', label, source)

    def render(self, source, svg_id):
        """Run mermaid-cli (cached). Returns SVG text or None."""
        source = self.prepare(source)
        key = hashlib.sha1((json.dumps(MERMAID_CONFIG, sort_keys=True) + source).encode()).hexdigest()
        os.makedirs(self.cache, exist_ok=True)
        cached = os.path.join(self.cache, key + ".svg")
        if not os.path.exists(cached):
            with tempfile.TemporaryDirectory() as tmp:
                src, cfg, pp = (os.path.join(tmp, n) for n in ("d.mmd", "c.json", "p.json"))
                open(src, "w", encoding="utf-8").write(source)
                json.dump(MERMAID_CONFIG, open(cfg, "w"))
                pcfg = {"args": ["--disable-gpu"] + (["--no-sandbox"] if self.no_sandbox else [])}
                if self.chrome:
                    pcfg["executablePath"] = self.chrome
                json.dump(pcfg, open(pp, "w"))
                made = os.path.join(tmp, "d.svg")
                cmd = [self.mmdc, "-q", "-p", pp, "-c", cfg, "-i", src, "-o", made,
                       "-b", "white", "--svgId", "MD2IBMID"]
                try:
                    subprocess.run(cmd, check=True, capture_output=True, timeout=180)
                    part = "%s.%d.tmp" % (cached, os.getpid())
                    shutil.copyfile(made, part)
                    os.replace(part, cached)                 # atomic: parallel runs share the cache
                except Exception as e:                       # noqa: BLE001
                    print("md2ibm: mermaid render failed: %s" % e, file=sys.stderr)
                    return None
        svg = open(cached, encoding="utf-8").read()
        return self.clean(svg).replace("MD2IBMID", svg_id)

    @staticmethod
    def clean(svg):
        """Opaque edge-label plates, and drop ids nothing refers to (mermaid
        repeats them, which is invalid once several diagrams share a page)."""
        used = set(re.findall(r"url\(#([^)\"']+)\)", svg)) | set(re.findall(r"href=\"#([^\"]+)\"", svg))
        used.add("MD2IBMID")
        svg = re.sub(r"\s(?:id|data-id|data-et|data-node|data-look|data-points)=\"([^\"]*)\"",
                     lambda m: m.group(0) if (m.group(0).lstrip().startswith("id=") and m.group(1) in used) else "",
                     svg)
        extra = ("#MD2IBMID .edgeLabel rect{opacity:1;fill:#ffffff;}"
                 "#MD2IBMID .node rect,#MD2IBMID .node polygon,#MD2IBMID .node path,"
                 "#MD2IBMID .node circle,#MD2IBMID .cluster rect{stroke-width:1px;}"
                 "#MD2IBMID .flowchart-link{stroke-width:1px;}")
        if 'aria-roledescription="sequence"' in svg[:600]:
            svg = svg.replace("font-size: 16px", "font-size: 13px")
        return svg.replace("</style>", extra + "</style>", 1)

    @staticmethod
    def geometry(svg):
        m = re.search(r"viewBox=\"([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)\"", svg)
        return tuple(float(v) for v in m.groups())

    @staticmethod
    def path_ys(d):
        """y coordinates of an SVG path made of absolute commands (M L H V C S Q T A Z)."""
        ys, step = [], {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7}
        for cmd, args in re.findall(r"([MLHVCSQTAZ])([^MLHVCSQTAZ]*)", d or ""):
            nums = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", args)]
            n = step.get(cmd)
            if not n or cmd == "H":
                continue
            for i in range(0, len(nums) - n + 1, n):
                ys += [nums[i]] if cmd == "V" else nums[i + 1:i + n:2] if cmd != "A" else [nums[i + 6]]
        return ys

    @staticmethod
    def blocked_bands(svg):
        """y-intervals occupied by node shapes and edge labels (cuts must avoid them).
        In a railroad-ebnf diagram every rule is one interval."""
        bands = []
        root = ET.fromstring(svg)

        def tr(el):
            m = re.search(r"translate\(\s*([-\d.eE]+)(?:[ ,]+([-\d.eE]+))?", el.get("transform") or "")
            return (float(m.group(1)), float(m.group(2) or 0)) if m else (0.0, 0.0)

        def walk(el, oy, inside):
            tag = el.tag.split("}")[-1]
            if tag in ("defs", "style", "marker"):
                return
            cls = el.get("class") or ""
            oy += tr(el)[1]
            if tag == "g":
                if re.search(r"\b(node|edgeLabel|cluster-label)\b", cls):
                    inside = True
                elif re.search(r"\brailroad-rule\b", cls):
                    inside = "rule"
            elif inside:
                try:
                    if tag == "rect" and el.get("height"):
                        y, h = float(el.get("y") or 0), float(el.get("height"))
                        if h > 0:
                            bands.append((oy + y, oy + y + h))
                    elif tag == "polygon":
                        ys = [float(p) for p in re.findall(r"[-\d.eE]+", el.get("points") or "")][1::2]
                        if ys:
                            bands.append((oy + min(ys), oy + max(ys)))
                    elif tag in ("circle", "ellipse"):
                        r = float(el.get("r") or el.get("ry") or 0)
                        cy = float(el.get("cy") or 0)
                        bands.append((oy + cy - r, oy + cy + r))
                    elif tag == "path":
                        ys = Diagrams.path_ys(el.get("d")) if inside == "rule" else \
                            [float(p) for p in re.findall(r"[-\d.eE]+", el.get("d") or "")][1::2]
                        if ys:
                            bands.append((oy + min(ys), oy + max(ys)))
                except ValueError:
                    pass
            for child in el:
                walk(child, oy, inside)

        walk(root, 0.0, False)
        bands.sort()
        merged = []
        for a, b in bands:
            a, b = a - 9, b + 9
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return merged

    def cuts(self, svg, y0, h, n):
        """n-1 cut lines, each in the gap between ranks nearest to an even split."""
        gaps, prev = [], y0
        for a, b in self.blocked_bands(svg):
            if a > prev:
                gaps.append((prev, a))
            prev = max(prev, b)
        if y0 + h > prev:
            gaps.append((prev, y0 + h))
        out = []
        for k in range(1, n):
            want = y0 + h * k / n
            spots = [min(max(want, a), b) for a, b in gaps]
            out.append(min(spots, key=lambda y: abs(y - want)) if spots else want)
        return sorted(set(out))

    RAILROAD_CSS = ("svg.railroad-diagram{background-color:#ffffff;}"
                    "svg.railroad-diagram path{stroke-width:1.25;stroke:#000000;fill:none;}"
                    "svg.railroad-diagram text{font-family:'Courier New',Courier,'Liberation Mono',monospace;"
                    "font-size:14px;font-weight:bold;text-anchor:middle;fill:#000000;stroke:none;}"
                    "svg.railroad-diagram text.label{text-anchor:start;}"
                    "svg.railroad-diagram text.comment{font-size:12px;font-weight:normal;font-style:italic;}"
                    "svg.railroad-diagram g.non-terminal text{font-weight:normal;font-style:italic;}"
                    "svg.railroad-diagram rect{stroke-width:1.25;stroke:#000000;fill:#ffffff;}"
                    "svg.railroad-diagram rect.group-box{stroke-dasharray:6 4;fill:none;}")

    def syntax(self, name, caption_html, lead_in=0):
        """A ```railroad fence that names a pre-generated diagram: embed
        <syntax-cache>/<name>.svg restyled as black line art. None if not cached.
        lead_in: length (chars) of the introducing paragraph kept on the same page."""
        safe = re.sub(r"[^A-Za-z0-9_.-]", "", name or "").lstrip(".")
        path = os.path.join(self.syntax_dir, safe + ".svg")
        if not safe or not os.path.isfile(path):
            return None
        svg = open(path, encoding="utf-8").read()
        start = svg.find("<svg")
        if start < 0 or "<script" in svg.lower():
            return None
        svg = re.sub(r"<style.*?</style>", "", svg[start:], flags=re.S)
        svg = re.sub(r"(<svg[^>]*>)", lambda m: m.group(1) + "<style>" + self.RAILROAD_CSS + "</style>", svg, count=1)
        try:
            w, h = self.geometry(svg)[2:]
        except AttributeError:
            return None
        inset = (0.75 * REM + 2.0) / 72.0                    # left padding and rule of .ibm-syntax
        fit = min(1.0, (self.col_w - inset) * PX / w)
        classes = ["ibm-figure", "ibm-syntax"]
        if fit < 0.7:                                        # use the heading outdent as well
            fit = min(1.0, (self.wide_w - inset) * PX / w)
            classes.append("ibm-figure--wide")
        # a tall diagram is scaled to one page, with its caption and lead-in
        cap = len(re.sub(r"<[^>]+>", "", caption_html or ""))
        room = self.fig_h + 0.8 - 0.55 - (cap // 80 + 1) * 0.18 * bool(cap) \
            - ((lead_in // 88 + 1) * 0.215 + 0.2) * bool(lead_in)
        if h / PX * fit > room:
            fit = room * PX / h
            if "ibm-figure--wide" in classes and w / PX * fit <= self.col_w - inset:
                classes.remove("ibm-figure--wide")
        style = "--sw:%.0fpx;--smin:%.0fpx;--pw:%.3fin;--ph:%.3fin;" % (
            w, min(w, max(320, 0.72 * w)), w / PX * fit, h / PX * fit)
        cap = "<figcaption>%s</figcaption>\n" % caption_html if caption_html else ""
        return ('<figure class="%s" aria-label="%s" style="%s">\n'
                '<div class="ibm-figure-art">%s</div>\n%s</figure>\n'
                % (" ".join(classes), esc(TEXT["syntax"]), style, svg.strip(), cap))

    def figure(self, source, caption, lead_in=0.0):
        """Return HTML for one diagram, or None when it cannot be rendered.
        lead_in: length (chars) of the introducing paragraph kept on the same page."""
        chars = lead_in
        height = lambda width: (chars // int(88 * width / 5.95) + 1) * 0.215 + 0.2 if chars else 0.0  # noqa: E731
        lead_in = height(self.col_w)
        if not self.mmdc:
            return None
        self.count += 1
        num = self.count
        svg = self.render(source, "ibm-fig-%d" % num)
        if svg is None:
            self.count -= 1
            return None
        vx, vy, w, h = self.geometry(svg)
        win, hin = w / PX, h / PX
        label = "%s %d" % (TEXT["figure"], num)
        cap = (". " + caption) if caption else "."
        screen = "--sw:%.0fpx;--smin:%.0fpx;" % (w, min(w, max(320, 0.72 * w)))

        def one(svg_text, classes, scale, part=None, fid=None):
            pw_in = self.geometry(svg_text)[2] / PX * scale
            style = screen + "--pw:%.3fin;--ph:%.3fin;" % (pw_in, self.geometry(svg_text)[3] / PX * scale)
            if "ibm-figure--landscape" in classes:
                style += "--pml:%.3fin;" % max(0.0, (self.land_w - pw_in) / 2)
            suffix = (" (" + TEXT["part"] % part + ")") if part else ""
            body = ('<div class="ibm-figure-art">%s</div>\n'
                    '<figcaption><span class="ibm-figure-label">%s%s</span>%s</figcaption>\n'
                    % (svg_text, label, suffix, esc(cap) if part is None or part[0] == 1 or caption else "."))
            if "ibm-figure--rotated" in classes:
                # --rl: length of the turned block along the page; --rs: height the figure
                # reserves on the page (never less than the block is deep before it is turned,
                # so nothing of it reaches past the page end during layout)
                across = self.geometry(svg_text)[3] / PX * scale + self.turn_cap
                style += "--rl:%.3fin;--rs:%.3fin;" % (pw_in, max(pw_in, across))
                body = '<div class="ibm-figure-turn">\n%s</div>\n' % body
            return '<figure class="%s"%s style="%s">\n%s</figure>\n' % (
                " ".join(classes), ' id="%s"' % fid if fid else "", style, body)

        fid = "figure-%d" % num
        fig_h = self.fig_h - lead_in
        solo = []                                            # set: the lead-in cannot share the page
        if min(1.0, self.wide_w / win, fig_h / hin) < MIN_SCALE:
            fig_h = self.fig_h                               # needs the whole page
            solo = ["ibm-figure--alone"] if lead_in else []
        fit_col = min(1.0, self.col_w / win, fig_h / hin)
        fit_wide = min(1.0, self.wide_w / win, fig_h / hin)
        if fit_col >= MIN_SCALE:
            return one(svg, ["ibm-figure"] + solo, fit_col, fid=fid)
        if fit_wide >= MIN_SCALE:
            return one(svg, ["ibm-figure", "ibm-figure--wide"] + solo, fit_wide, fid=fid)
        width_scale = min(1.0, self.wide_w / win)
        if width_scale >= MIN_SCALE and len(self.blocked_bands(svg)) > 2:   # too tall: continue over pages
            wide = self.col_w / win < MIN_SCALE
            scale = width_scale if wide else min(1.0, self.col_w / win)
            room = (self.fig_h - lead_in) * PX               # printed px per page
            n = 2                                            # fewest pages that keep the text size
            while True:
                ys = [vy] + self.cuts(svg, vy, h, n) + [vy + h]
                fit = min(scale, room / max(b - a for a, b in zip(ys, ys[1:])))
                if fit >= max(MIN_SCALE, 0.8 * scale) or n >= 8:
                    break
                n += 1
            scale = fit
            out = [one(svg, ["ibm-figure", "ibm-screen-only"], scale, fid=fid)]
            total = len(ys) - 1
            for i in range(total):
                top = ys[i] - (6 if i else 0)                # small overlap keeps arrowheads whole
                bottom = ys[i + 1] + (6 if i + 1 < total else 0)
                part = re.sub(r"viewBox=\"[^\"]+\"", 'viewBox="%.2f %.2f %.2f %.2f"' % (vx, top, w, bottom - top), svg, count=1)
                part = re.sub(r"(<svg[^>]*?\s)height=\"[^\"]+\"", r'\1height="%.2f"' % (bottom - top), part, count=1)
                part = part.replace("ibm-fig-%d" % num, "ibm-fig-%dp%d" % (num, i + 1))
                classes = ["ibm-figure", "ibm-print-only"] + (["ibm-figure--wide"] if wide else [])
                out.append(one(part, classes, scale, part=(i + 1, total)))
            return "".join(out)
        if self.rotate:
            # Portrait page, figure and caption turned 90 degrees counter-clockwise. The
            # lead-in stays upright above the figure when that costs at most 25% of its size;
            # a figure that takes the whole page leaves the rest of the page before it empty.
            deep = self.wide_w - self.turn_cap               # room across the page, with the outdent
            alone = min(1.0, self.turn_len / win, deep / hin)
            fit_turn = min(1.0, (self.turn_len - lead_in - 0.2) / win, deep / hin)
            classes = ["ibm-figure", "ibm-figure--rotated"]
            if fit_turn < 0.75 * alone:
                fit_turn = alone
                classes.append("ibm-figure--alone")
            if hin * fit_turn + self.turn_cap > self.col_w:  # deeper than the column: use the outdent
                classes.append("ibm-figure--wide")
            if fit_turn > fit_wide:
                return one(svg, classes, fit_turn, fid=fid)
            return one(svg, ["ibm-figure", "ibm-figure--wide"] + solo, fit_wide, fid=fid)
        alone = min(1.0, self.land_w / win, self.land_h / hin)
        fit_land = min(1.0, self.land_w / win, (self.land_h - height(self.land_w)) / hin)
        if fit_land < 0.8 * alone:                           # lead-in would cost too much size
            fit_land = alone
            classes = ["ibm-figure", "ibm-figure--landscape", "ibm-figure--alone"]
        else:
            classes = ["ibm-figure", "ibm-figure--landscape"]
        if fit_land > fit_wide:
            return one(svg, classes, fit_land, fid=fid)
        return one(svg, ["ibm-figure", "ibm-figure--wide"] + solo, fit_wide, fid=fid)


# -----------------------------------------------------------------------------
# AST -> HTML
# -----------------------------------------------------------------------------
class Converter:
    def __init__(self, args, meta, srcpath):
        self.args, self.meta = args, meta
        self.docdir = os.path.dirname(os.path.abspath(srcpath))
        self.srcdir = os.path.abspath(args.source_root or self.docdir)
        self.diagrams = Diagrams(args, self.srcdir)
        self.slugs = {}
        self.captions = {}
        self.in_table = False
        self.inset = 0.0             # pt by which enclosing lists, boxes etc. narrow the text column
        self.in_head = False         # header row of a many-column table: names may wrap
        self.group = None            # pending <!--nav-group--> label
        self.md = None               # parser, set by convert() (inline fragments)
        self.toc = []
        self.shift = 0
        self.title_html = None

    # ---- helpers -----------------------------------------------------------
    @staticmethod
    def kids(block):
        """Inline children of a paragraph/heading/cell, without the empty text
        nodes the tokenizer leaves in front of leading markup."""
        if not block.children or block.children[0].type != "inline":
            return []
        return [c for c in block.children[0].children if not (c.type == "text" and not c.content)]

    def text(self, node):
        if node.type in ("text", "code_inline"):
            return node.content
        if node.type in ("softbreak", "hardbreak"):
            return " "
        if node.type == "image":
            return node.content or ""
        return "".join(self.text(c) for c in node.children)

    def slug(self, text):
        s = re.sub(r"[^\w\- ]", "", text.strip().lower(), flags=re.U).replace(" ", "-")
        n = self.slugs.get(s, 0)
        self.slugs[s] = n + 1
        return s if n == 0 else "%s-%d" % (s, n)

    def href(self, url):
        """Relative links. With --local-docs a link to another Markdown document
        (or its rendered .html twin) points at that document's manual beside this
        one. Anything else is resolved against --base-url; a link that only names
        a file is looked up in the source tree."""
        if not url or url.startswith("#") or re.match(r"^[a-z][a-z0-9+.\-]*:", url, re.I) or url.startswith("//"):
            return url
        path, frag = (url.split("#", 1) + [""])[:2]
        frag = ("#" + frag) if frag else ""
        stem, ext = os.path.splitext(path)
        if self.args.local_docs and ext.lower() in (".md", ".html") \
                and os.path.isfile(os.path.join(self.docdir, stem + ".md")):
            return stem + ".html" + frag
        base = self.args.base_url
        if not base:
            return url
        target = os.path.normpath(os.path.join(self.docdir, path))
        if not os.path.exists(target):
            name, hits = os.path.basename(path), []
            for d, dirs, files in os.walk(self.srcdir):
                dirs[:] = [x for x in dirs if not x.startswith(".")]
                if name in files:
                    hits.append(os.path.join(d, name))
            if len(hits) == 1:
                target = hits[0]
        rel = os.path.relpath(target, self.srcdir).replace(os.sep, "/")
        if rel.startswith("../"):                        # outside the tree: leave as written
            return url
        return base.rstrip("/") + "/" + rel + frag

    IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                   ".svg": "image/svg+xml", ".webp": "image/webp"}

    def image(self, src):
        """Local image -> data: URI so the HTML stays self-contained. Only files
        inside the source tree, of a known type and at most 8 MiB, are read."""
        if not src or re.match(r"^[a-z][a-z0-9+.\-]*:", src, re.I) or src.startswith("//"):
            return src
        path = os.path.realpath(os.path.join(self.docdir, src.split("#")[0].split("?")[0]))
        mime = self.IMAGE_TYPES.get(os.path.splitext(path)[1].lower())
        inside = path.startswith(os.path.realpath(self.srcdir) + os.sep)
        if not (mime and inside and os.path.isfile(path) and os.path.getsize(path) <= 8 << 20):
            return src
        with open(path, "rb") as f:
            return "data:%s;base64,%s" % (mime, base64.b64encode(f.read()).decode("ascii"))

    # ---- inline ------------------------------------------------------------
    def inline(self, nodes):
        return "".join(self.inl(n) for n in nodes)

    def inl(self, n):
        t = n.type
        if t == "text":
            out = re.sub(r"\[\^(\d+)\]", r'<sup class="ibm-fnref"><a href="#fn-\1">\1</a></sup>',
                         esc(n.content, quote=False))
            if self.in_head:                             # narrow column heads: fetch_<wbr>timeout
                out = re.sub(r"(?<=[A-Za-z0-9][_/])(?=[A-Za-z0-9])", "<wbr>", out)
            return out
        if t == "code_inline":
            if self.in_table:
                # short identifiers stay whole; long ones may break after _ / ; : = , . -
                if len(n.content) <= 20 and not self.in_head:
                    return '<code class="ibm-nb">%s</code>' % esc(n.content, quote=False)
                parts = re.split(r"(?<=[_/;:=,.\-])(?=[\w$'\\*<{(])", n.content)
                cls = ' class="ibm-brk"' if max(map(len, parts)) > 24 else ""
                return "<code%s>%s</code>" % (cls, "<wbr>".join(esc(x, quote=False) for x in parts))
            return "<code>%s</code>" % esc(n.content, quote=False)
        if t == "softbreak":
            return "\n"
        if t == "hardbreak":
            return "<br>\n"
        if t == "em":
            return "<em>%s</em>" % self.inline(n.children)
        if t == "strong":
            return "<strong>%s</strong>" % self.inline(n.children)
        if t == "s":
            return "<del>%s</del>" % self.inline(n.children)
        if t == "link":
            title = n.attrs.get("title")
            return '<a href="%s"%s>%s</a>' % (esc(self.href(n.attrs.get("href", ""))),
                                              ' title="%s"' % esc(title) if title else "",
                                              self.inline(n.children))
        if t == "image":
            return '<img src="%s" alt="%s">' % (esc(self.image(n.attrs.get("src", ""))), esc(self.text(n)))
        if t == "html_inline":
            m = re.match(r"^</?([A-Za-z][A-Za-z0-9-]*)", n.content)
            return n.content if m and m.group(1).lower() in INLINE_HTML else esc(n.content, quote=False)
        if t == "inline":
            return self.inline(n.children)
        return self.inline(n.children) if n.children else esc(getattr(n, "content", "") or "")

    # ---- blocks ------------------------------------------------------------
    def span(self, text):
        """Inline Markdown fragment (directive arguments, captions) -> HTML."""
        tree = SyntaxTreeNode(self.md.parseInline(text))
        return self.inline(self.kids(tree)) if tree.children else ""

    @staticmethod
    def regroup(nodes):
        """Fold the render-doc directive comments into nodes of their own:
        navgroup, flaglist (adjacent flag cards) and exitlist."""
        def directive(n):
            if n.type != "html_block":
                return None, None
            m = DIRECTIVE_RE.match(n.content.strip())
            return (m.group(1), m.group(2).strip()) if m else (None, None)

        out, i = [], 0
        while i < len(nodes):
            n = nodes[i]
            key, arg = directive(n)
            if key == "nav-group:":
                out.append(_Syn("navgroup", label=arg))
            elif key in ("flag:", "exit-list", "footnotes"):
                end = "/flag" if key == "flag:" else "/" + key
                j = i + 1
                while j < len(nodes) and directive(nodes[j])[0] != end:
                    j += 1
                inner = Converter.regroup(nodes[i + 1:j])
                if key == "flag:":
                    tag, req = (arg.split("|", 1) + [""])[:2]
                    card = _Syn("flag", tag=tag.strip(), req=req.strip(), children=inner)
                    if out and out[-1].type == "flaglist":
                        out[-1].children.append(card)
                    else:
                        out.append(_Syn("flaglist", children=[card]))
                else:
                    out.append(_Syn("exitlist" if key == "exit-list" else "fnlist", children=inner))
                i = j
            elif key in ("/flag", "/exit-list", "/footnotes", "tabs", "/tabs", "stats", "/stats", "tab:"):
                pass                                     # stray marker
            else:
                out.append(n)
            i += 1
        return out

    def flags(self, n):
        out = ['<dl class="ibm-parml ibm-flags">\n']
        for card in n.children:
            req = ' <span class="ibm-pq">%s</span>' % self.span(card.req) if card.req else ""
            out.append('<dt class="ibm-pt">%s%s</dt>\n<dd class="ibm-pd">%s</dd>\n'
                       % (esc(card.tag, quote=False), req, self.within("dd", card.children).strip()))
        return "".join(out) + "</dl>\n"

    def pairs(self, n):
        """Rows of a "- KEY | text" list: [(key_html or None, text_html)], or None
        when the node is not exactly one bullet list."""
        if len(n.children) != 1 or n.children[0].type != "bullet_list":
            return None
        rows = []
        for li in n.children[0].children:
            inl = self.kids(li.children[0]) if li.children and li.children[0].type == "paragraph" else []
            cut = next((k for k, c in enumerate(inl) if c.type == "text" and "|" in c.content), None)
            if cut is None:
                rows.append((None, self.blocks(li.children).strip()))
                continue
            left, right = inl[cut].content.split("|", 1)
            key = (self.inline(inl[:cut]) + esc(left, quote=False)).strip()
            text = (self.inl(_Text(right)) + self.inline(inl[cut + 1:])).strip()
            more = self.blocks(li.children[1:]).strip()
            rows.append((key, text + (("\n" + more) if more else "")))
        return rows

    def exits(self, n):
        """"- CODE | text" items -> two-column code table."""
        rows = self.pairs(n)
        if rows is None:
            return self.blocks(n.children)
        body = "".join('<tr><td colspan="2">%s</td></tr>\n' % t if k is None else
                       '<tr><th scope="row">%s</th><td>%s</td></tr>\n' % (k, t) for k, t in rows)
        return '<table class="ibm-exit"><tbody>\n%s</tbody></table>\n' % body

    def footnotes(self, n):
        """Run of "[^N]: text" definitions -> numbered notes at that place."""
        rows = self.pairs(n)
        if rows is None:
            return self.blocks(n.children)
        items = "".join('<li%s>%s</li>\n' % (' id="fn-%s" value="%s"' % (k, k) if k and k.isdigit() else "", t)
                        for k, t in rows)
        return ('<div class="ibm-fn">\n<p class="ibm-fn-label">Notes:</p>\n<ol>\n%s</ol>\n</div>\n' % items)

    def within(self, kind, nodes):
        """blocks() for the content of a container that narrows the text column."""
        self.inset += INSET[kind]
        try:
            return self.blocks(nodes)
        finally:
            self.inset -= INSET[kind]

    def blocks(self, nodes):
        out = []
        nodes = self.regroup(list(nodes))
        self.scan(nodes)
        for i, n in enumerate(nodes):
            out.append(self.block(n, nodes[i - 1] if i else None,
                                  nodes[i + 1] if i + 1 < len(nodes) else None))
            self.fallback_dropped(out, n, nodes[i - 1] if i else None)
            self.lead_follows(out)
        return "".join(out)

    @staticmethod
    def fallback_dropped(out, n, prev):
        """A <!--MERMAID--> figure replaces the ASCII rendition fenced right before it."""
        if len(out) > 1 and prev is not None and prev.type == "fence" and n.type == "fence" \
                and (n.info or "").strip() == "mermaid comment" \
                and (prev.info or "").strip().lower() in ("", "text") \
                and out[-1].startswith("<figure") and out[-2].startswith('<pre class="ibm-screen'):
            del out[-2]

    @staticmethod
    def lead_follows(out):
        """A figure set on a landscape page takes its lead-in paragraph along. A portrait
        figure that takes a page of its own releases it: kept together, the last lines of
        the paragraph would move to a page of their own."""
        if len(out) < 2 or not out[-2].startswith('<p class="ibm-lead">'):
            return
        cls = re.match(r'<figure class="([^"]*)"', out[-1])
        cls = cls.group(1).split() if cls else []
        if "ibm-figure--landscape" in cls:
            out[-2] = out[-2].replace('class="ibm-lead"', 'class="ibm-lead ibm-lead--landscape"', 1)
        elif "ibm-figure--alone" in cls:
            out[-2] = out[-2].replace('<p class="ibm-lead">', "<p>", 1)

    @staticmethod
    def is_diagram(n):
        return n is not None and n.type == "fence" and (n.info or "").strip().lower().startswith("mermaid")

    def scan(self, nodes):
        """Caption for each diagram: the bold lead-in of the nearest preceding
        paragraph in the same section ("**Input pipeline.** Pasted text ...")."""
        found = None
        for n in nodes:
            if n.type == "heading":
                found = re.sub(r"\s*\{[^{}]*\}\s*$", "", self.text(n.children[0]) if n.children else "")
                found = re.sub(r"^\s*\d+(\.\d+)*[.)]?\s+", "", found).strip() or None
            elif n.type == "paragraph":
                inl = self.kids(n)
                if inl and inl[0].type == "strong" and re.search(r"[.:]\s*$", self.text(inl[0])):
                    found = self.text(inl[0]).strip().rstrip(".:").strip()
            elif self.is_diagram(n):
                self.captions[id(n)] = found
                found = None

    def leads(self, n, nxt):
        """True when paragraph n introduces the block after it (keep together)."""
        if nxt is None or n.type != "paragraph":
            return False
        inl = self.kids(n)
        if self.is_diagram(nxt):
            return bool(inl) and inl[0].type == "strong"
        return nxt.type in ("fence", "code_block", "table", "bullet_list", "ordered_list") \
            and self.text(n.children[0]).rstrip().endswith(":")

    def block(self, n, prev=None, nxt=None):
        t = n.type
        if t == "paragraph":
            body = self.inline(self.kids(n))
            if getattr(n, "hidden", False):
                return body + "\n"
            return "<p%s>%s</p>\n" % (' class="ibm-lead"' if self.leads(n, nxt) else "", body)
        if t == "heading":
            return self.heading(n)
        if t == "bullet_list":
            params = self.parml(n)
            if params:
                return params
            body = self.items(n)
            tasks = body.count('<li class="ibm-task">') == len(n.children)
            return "<ul%s>\n%s</ul>\n" % (' class="ibm-tasks"' if tasks else "", body)
        if t == "ordered_list":
            start = n.attrs.get("start")
            return "<ol%s>\n%s</ol>\n" % (' start="%s"' % start if start not in (None, 1) else "", self.items(n))
        if t == "blockquote":
            return self.notice(n)
        if t in ("fence", "code_block"):
            return self.code(n, prev)
        if t == "table":
            return self.table(n)
        if t == "hr":
            return "<hr>\n"
        if t == "html_block":
            m = re.match(r"^\s*</?([A-Za-z][A-Za-z0-9-]*)", n.content)
            if n.content.lstrip().startswith("<!--") or (m and m.group(1).lower() in BLOCK_HTML):
                return n.content
            return "<p>%s</p>\n" % esc(n.content.strip(), quote=False)   # "<placeholder> ..." line
        if t == "navgroup":
            self.group = n.label
            return ""
        if t == "flaglist":
            return self.flags(n)
        if t == "exitlist":
            return self.exits(n)
        if t == "fnlist":
            return self.footnotes(n)
        if t == "dl":
            out = ['<dl class="ibm-parml">\n']
            for c in n.children:
                if c.type == "dt":
                    out.append('<dt class="ibm-pt ibm-pt--term">%s</dt>\n' % self.inline(self.kids(c)))
                else:
                    out.append('<dd class="ibm-pd">%s</dd>\n' % self.within("dd", c.children).strip())
            return "".join(out) + "</dl>\n"
        return self.blocks(n.children) if n.children else ""

    TASK = re.compile(r"^(<p>)?\[([ xX])\][ \t]+")

    def items(self, n):
        out = []
        for li in n.children:
            body = self.within("li", li.children).strip()
            m = self.TASK.match(body)
            if m:                                        # "- [ ] open" / "- [x] done"
                box = '<span class="ibm-box%s">%s</span>' % ((" ibm-box--on", "x") if m.group(2) != " " else ("", ""))
                out.append('<li class="ibm-task">%s%s%s</li>\n' % (m.group(1) or "", box, body[m.end():]))
            else:
                out.append("<li>%s</li>\n" % body)
        return "".join(out)

    def heading(self, n):
        level = min(6, int(n.tag[1]) + self.shift)
        inl = self.kids(n)
        hid = cls = None
        while inl and inl[-1].type == "text":                # trailing {#id} {nav: x} {.class}
            m = re.search(r"\s*\{(#[\w-]+|nav:[^{}]*|\.[\w-]+)\}\s*$", inl[-1].content)
            if not m:
                break
            if m.group(1).startswith("#"):
                hid = m.group(1)[1:]
            elif m.group(1).startswith("."):
                cls = m.group(1)[1:]
            inl = inl[:-1] + ([_Text(inl[-1].content[:m.start()])] if inl[-1].content[:m.start()] else [])
        text = "".join(self.text(c) for c in inl)
        if hid and hid not in self.slugs:
            self.slugs[hid] = 1
        else:
            hid = self.slug(text)
        body = self.inline(inl).rstrip()
        if level == 2 and self.group:
            self.toc.append((0, None, esc(self.group, quote=False)))
            self.group = None
        if level in (2, 3) and level - 1 <= self.args.toc_depth and len(text.strip()) > 1:
            self.toc.append((level - 1, hid, body))
        return '<h%d id="%s"%s>%s</h%d>\n' % (level, esc(hid), ' class="%s"' % esc(cls) if cls else "", body, level)

    # "- `param` - description" lists become parameter definition lists
    SEP = re.compile(r"^\s*(?:[\u2014\u2013:]|-(?=\s))\s*")

    def parml(self, n):
        rows = []
        for li in n.children:
            if not li.children or li.children[0].type != "paragraph":
                return None
            inl = self.kids(li.children[0])
            if len(inl) < 2 or inl[0].type not in ("strong", "code_inline") or inl[1].type != "text":
                return None
            m = self.SEP.match(inl[1].content)
            if not m or not inl[1].content[m.end():].strip() and len(inl) == 2:
                return None
            rows.append((li, inl, m.end()))
        if len(rows) < 2 and not (rows and re.match(r"^\s*[\u2014\u2013]", rows[0][1][1].content)):
            return None                                  # a lone item only with a dash separator
        out = ['<dl class="ibm-parml">\n']
        for li, inl, cut in rows:
            term = inl[0]
            is_code = term.type == "code_inline" or (
                len(term.children) == 1 and term.children[0].type == "code_inline")
            term_html = (esc(self.text(term), quote=False) if is_code
                         else self.inline(term.children))
            rest = esc(inl[1].content[cut:], quote=False) + self.inline(inl[2:])
            more = self.within("dd", li.children[1:]).strip()
            out.append('<dt class="ibm-pt%s">%s</dt>\n<dd class="ibm-pd">%s%s</dd>\n' % (
                "" if is_code else " ibm-pt--term", term_html, rest.strip(),
                ("\n" + more) if more else ""))
        return "".join(out) + "</dl>\n"

    def notice(self, n):
        kids = list(n.children)
        kind = None
        first = self.kids(kids[0]) if kids and kids[0].type == "paragraph" else None
        lead = list(first) if first else []
        title = ""
        if lead and lead[0].type == "text":
            m = re.match(r"^\[!(\w+)\][ \t]*", lead[0].content)
            if m and m.group(1).lower() in ALERT_TYPES:
                kind = m.group(1).lower()
                rest = lead[0].content[m.end():]
                lead = lead[1:]
                brk = next((k for k, c in enumerate(lead) if c.type == "softbreak"), len(lead))
                head_nodes = ([_Text(rest)] if rest else []) + lead[:brk]   # "[!note] Title" line
                lead = lead[brk + 1:]
                title = self.inline(head_nodes).strip()
        if kind is None and lead and lead[0].type == "strong":
            word = self.text(lead[0]).strip()
            m = re.match(r"^(%s)\b" % NOTE_KEYS, word, re.I)
            kind = m.group(1).lower() if m else "note"
            if m and not word[m.end():].strip(" .:!"):        # "**Note:** text" - label only
                lead = lead[1:]
                if lead and lead[0].type == "text":
                    lead[0] = _Text(lead[0].content.lstrip(" :"))
        if kind is None:
            return "<blockquote>\n%s</blockquote>\n" % self.within("blockquote", kids)
        mod, label = ALERT_TYPES[kind]
        if label is not None:
            label = TEXT[mod]                            # printed in the document language
        head = self.inline(lead).strip()
        if title and label is None:
            label, title = title.rstrip(":") + ":", ""           # plain box: the title is the label
        if title:
            stop = "" if re.search(r"[.!?:]$", re.sub(r"<[^>]+>", "", title)) else "."
            head = ("<strong>%s%s</strong> %s" % (title, stop, head)).strip()
        rest = kids[1:] if first is not None else kids
        tail = (self.within("box", rest) if mod in ("danger", "caution") else self.blocks(rest)).strip()
        if tail:
            text = '<div class="ibm-note-text">%s%s</div>' % ("<p>%s</p>\n" % head if head else "", tail)
        else:
            text = '<span class="ibm-note-text">%s</span>' % head
        lab = '  <span class="ibm-note-label">%s</span>\n' % label if label else ""
        return '<aside class="ibm-note ibm-note--%s" role="note">\n%s  %s\n</aside>\n' % (mod, lab, text)

    def code(self, n, prev):
        info = (n.info or "").strip().split()[0].lower() if n.type == "fence" and n.info else ""
        body = n.content.rstrip("\n")
        if info == "mermaid":
            caption, lead_in = self.captions.get(id(n)), 0.0
            if prev is not None and prev.type == "paragraph" and self.leads(prev, n):
                lead_in = len(self.text(prev.children[0]))      # characters in the lead-in paragraph
            fig = self.diagrams.figure(body, caption, lead_in)
            if fig:
                return fig
        if info == "railroad":
            lines = body.split("\n")
            lead_in = len(self.text(prev.children[0])) \
                if prev is not None and prev.type == "paragraph" and self.leads(prev, n) else 0
            fig = self.diagrams.syntax(lines[0].strip(),
                                       self.span(" ".join(x.strip() for x in lines[1:] if x.strip())), lead_in)
            if fig:
                return fig
        if info in ("syntax", "railroad"):
            return ('<pre class="ibm-syntax" aria-label="%s"><code>%s</code></pre>\n'
                    % (esc(TEXT["syntax"]), esc(body, quote=False)))
        lang = ' data-lang="%s"' % esc(info) if info else ""
        avail = self.diagrams.col_w * 72 - self.inset        # width of the block in print, pt
        return screen_html(body, avail, lang, body.count("\n") >= 34, min_size=self.args.code_min_size)

    def table(self, n):
        self.in_table = True
        try:
            return self._table(n)
        finally:
            self.in_table = False

    def _table(self, n):
        out, rows = [], 0
        cols = max((len(tr.children) for part in n.children for tr in part.children), default=0)
        for part in n.children:
            self.in_head = part.type == "thead" and cols >= 7
            out.append("<%s>\n" % part.type)
            for tr in part.children:
                rows += 1
                cells = []
                for c in tr.children:
                    style = c.attrs.get("style")
                    cells.append("<%s%s>%s</%s>" % (c.type, ' style="%s"' % esc(style) if style else "",
                                                    self.inline(self.kids(c)), c.type))
                out.append("<tr>%s</tr>\n" % "".join(cells))
            out.append("</%s>\n" % part.type)
        self.in_head = False
        cls = "ibm-table" + (" ibm-table--long" if rows > 12 else "") + (" ibm-table--dense" if cols >= 7 else "")
        return '<div class="ibm-table-wrap"><table class="%s">\n%s</table></div>\n' % (cls, "".join(out))

    # ---- document ----------------------------------------------------------
    def body(self, root):
        nodes = list(root.children)
        h1 = [n for n in nodes if n.type == "heading" and n.tag == "h1"]
        if len(h1) == 1 and nodes and nodes[0] is h1[0]:
            self.title_html = self.inline(self.kids(h1[0]))
            self.title_text = "".join(self.text(c) for c in self.kids(h1[0]))
            nodes = nodes[1:]
        elif h1:
            self.shift = 1                              # several H1: treat them as chapters
        major = "h%d" % (2 - self.shift)
        nodes = self.regroup(nodes)
        self.scan(nodes)
        sections, cur, prev = [], [], None
        own_toc = set()
        if not self.args.no_toc and not self.args.keep_contents:
            for i, n in enumerate(nodes):                # an H2 "Contents" holding only link lists
                if n.type == "heading" and n.tag == major and re.match(
                        r"(?i)^((table of )?contents|inhalt(sverzeichnis)?)\s*(\{[^{}]*\}\s*)*$",
                        self.text(n.children[0]).strip()):
                    j = i + 1
                    while j < len(nodes) and not (nodes[j].type == "heading" and nodes[j].tag == major):
                        j += 1
                    if all(x.type in ("bullet_list", "ordered_list", "navgroup", "hr") or
                           (x.type == "paragraph" and len(self.text(x.children[0])) < 120)
                           for x in nodes[i + 1:j]):
                        own_toc.update(id(x) for x in nodes[i:j] if x.type not in ("navgroup", "hr"))
        for i, n in enumerate(nodes):
            if id(n) in own_toc:
                continue
            nxt = nodes[i + 1] if i + 1 < len(nodes) else None
            if n.type == "hr" and (nxt is None or (nxt.type == "heading" and nxt.tag == major) or not cur):
                continue                                 # rule only separates chapters: the h2 draws it
            if n.type == "heading" and n.tag == major:
                if cur:
                    sections.append(cur)
                cur, prev = [], None
            cur.append(self.block(n, prev, nxt))
            self.fallback_dropped(cur, n, prev)
            self.lead_follows(cur)
            prev = n
        if cur:
            sections.append(cur)
        return "".join('<section class="ibm-section">\n%s</section>\n' % "".join(s) for s in sections)

    def cover(self):
        g = lambda k, d="": str(getattr(self.args, k, None) or self.meta.get(k) or d)   # noqa: E731
        text = lambda k: esc(g(k), quote=False)                                         # noqa: E731
        title = text("title") if g("title") else (self.title_html or "Untitled")
        is_open = g("cover", "open") != "frame"
        logo = g("logo")
        if logo and not os.path.isabs(logo) and not os.path.isfile(logo):
            logo = os.path.join(self.docdir, logo)       # front matter: relative to the document
        bar = [load_logo(logo, getattr(self.args, "logo_viewbox", None))] if logo else []
        if g("brand"):                                   # shown only when asked for
            bar.append('<div class="ibm-brand">%s</div>' % text("brand"))
        doc_type = '<div class="ibm-doc-type">%s</div>' % text("doc_type") if g("doc_type") else ""
        number = '<div class="ibm-pub-number">%s</div>' % text("doc_number") if g("doc_number") else ""
        edition = '<p class="ibm-edition">%s</p>' % text("edition") if g("edition") else ""
        out = ['<header class="ibm-cover%s">\n' % (" ibm-cover--open" if is_open else "")]
        if is_open:
            out.append('  <div class="ibm-logo-bar">%s%s</div>\n' % ("".join(bar), doc_type))
        else:
            out.append('  <div class="ibm-logo-bar">%s</div>\n' % "".join(bar))
            out.append("  %s\n" % doc_type if doc_type else "")
        out.append('  <h1 class="ibm-title">%s</h1>\n' % title)
        if g("subtitle"):
            out.append('  <p class="ibm-subtitle">%s</p>\n' % text("subtitle"))
        if is_open and (number or edition):
            out.append('  <div class="ibm-cover-foot">%s%s</div>\n' % (edition, number))
        elif number or edition:
            out.append("  %s\n  %s\n" % (number, edition))
        out.append("</header>\n")
        return "".join(out)

    def contents(self):
        if self.args.no_toc or not self.toc:
            return ""
        rows = "".join('<li class="ibm-toc-part">%s</li>\n' % t if lv == 0 else
                       '<li class="ibm-toc-l%d"><a href="#%s">%s</a></li>\n' % (lv, esc(i), t)
                       for lv, i, t in self.toc)
        short = " ibm-toc--short" if len(self.toc) <= 10 else ""
        return ('<nav class="ibm-toc%s" aria-label="%s">\n<h2 id="ibm-contents">%s</h2>\n'
                "<ol>\n%s</ol>\n</nav>\n" % (short, esc(TEXT["contents"]), esc(TEXT["contents"], quote=False), rows))


# ---- code blocks in print ---------------------------------------------------
REM = 12.0                                   # pt; root font size the stylesheet's rem refers to
CODE_SIZE = 9.0                              # pt; regular size of a screen block
CODE_MIN_SIZE = 6.5                          # pt; default of --code-min-size
CODE_WRAP_SIZE = 8.0                         # pt; largest size of a block that has lines to break
MONO_ADVANCE = 0.6                           # character advance / font size (Courier metrics)
INSET = {"li": 1.35 * REM, "dd": 1.5 * REM, "blockquote": 1.5 * REM, "box": 2 * (0.8 * REM + 1.5)}
WRAP_RE = re.compile(r'<span class="ibm-wrap">[^<]*</span>')
SCREEN_RE = re.compile(r'<pre class="ibm-screen(?: ibm-screen--fit)?( ibm-screen--long)?"( data-lang="[^"]*")?'
                       r'(?: style="[^"]*")?><code>(.*?)</code></pre>', re.S)


def cells(text):
    """Width of text in character cells of a monospaced font."""
    if text.isascii():
        return len(text)
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def code_cols(avail, size, advance=MONO_ADVANCE):
    """Characters per line of a screen block that is avail pt wide (border box) at size pt."""
    frame = 2 * (0.85 if size == CODE_SIZE else 0.5) * REM + 1.5             # padding and border
    return int((avail - frame) / (advance * size) + 1e-6)


def wrap_line(line, cols):
    """Split a line wider than cols at blanks (else after a separator, else hard).
    Continuation lines are indented four columns beyond the line's own indent."""
    indent = len(line) - len(line.lstrip(" "))
    lead = " " * min(indent + 4, max(cols // 2, 1))
    parts, rest, limit = [], line, cols
    while cells(rest) > limit and limit > 4:
        start = len(rest) - len(rest.lstrip(" "))               # never break inside the indentation
        cut, soft, hard, width = None, None, 1, 0
        for i, c in enumerate(rest):
            w = cells(c)
            if width + w > limit:
                break
            width += w
            hard = i + 1
            if i >= start and c == " " and i + 1 < len(rest) and rest[i + 1] != " ":
                cut = i + 1                                     # the blank stays on the upper line
            elif i > start and c in "/,;:&|=)" and i + 1 < len(rest):
                soft = i + 1
        cut = cut or soft or hard
        parts.append(rest[:cut])
        rest, limit = rest[cut:], cols - len(lead)
    parts.append(rest)
    return parts, lead


def screen_html(body, avail, lang="", long_block=False, advance=MONO_ADVANCE, min_size=CODE_MIN_SIZE):
    """<pre class="ibm-screen"> for a code block that has avail pt of width in print.
    The font size drops from 9pt in half-point steps to min_size until every line fits.
    Lines that do not fit at min_size are broken at blanks; the breaks exist in print only,
    and a block with such lines is set at 8pt or smaller."""
    raw = body.split("\n")
    lines = [x.expandtabs(8) for x in raw]
    widths = [cells(x) for x in lines]
    min_size = min(max(min_size, 4.0), CODE_SIZE)
    sizes = [CODE_SIZE - 0.5 * k for k in range(int((CODE_SIZE - min_size) * 2 + 1e-6) + 1)]
    if sizes[-1] > min_size:
        sizes.append(min_size)
    floor = code_cols(avail, min_size, advance)
    fitting = [w for w in widths if w <= floor]
    size = min(CODE_WRAP_SIZE, CODE_SIZE) if min_size <= CODE_WRAP_SIZE else min_size
    if fitting:
        size = next(z for z in sizes if max(fitting) <= code_cols(avail, z, advance))
        if len(fitting) < len(widths):
            size = min(size, max(CODE_WRAP_SIZE, min_size))
    cols = code_cols(avail, size, advance)
    out = []
    for text, line, width in zip(raw, lines, widths):
        if width <= cols:
            out.append(esc(text, quote=False))
            continue
        parts, lead = wrap_line(line, cols)
        out.append(('<span class="ibm-wrap">\n%s</span>' % lead).join(esc(x, quote=False) for x in parts))
    fit = size != CODE_SIZE
    cls = "ibm-screen" + (" ibm-screen--fit" if fit else "") + (" ibm-screen--long" if long_block else "")
    style = ' style="--fs:%gpt"' % size if fit else ""
    return '<pre class="%s"%s%s><code>%s</code></pre>\n' % (cls, lang, style, "\n".join(out))


def measure_screens(document):
    """Layout facts of every <pre class="ibm-screen"> of a rendered document, in
    document order: [{"avail": pt, "lines": rendered, "expected": lines, "page": n}],
    and the measured character advance / font size of the monospaced font."""
    from weasyprint.formatting_structure import boxes
    found, order, advance = {}, [], None
    for number, page in enumerate(document.pages, 1):
        root = page._page_box
        if not order:
            top = next((b for b in root.descendants() if b.element_tag == "html" and b.element is not None), None)
            if top is None:
                return [], None
            order = [e for e in top.element.iter()
                     if isinstance(e.tag, str) and e.tag.split("}")[-1] == "pre"
                     and "ibm-screen" in (e.get("class") or "").split()
                     and len(e) and e[0].tag.split("}")[-1] == "code"]
        for box in root.descendants():
            if box.element_tag != "pre" or not isinstance(box, boxes.BlockBox) or box.element is None:
                continue
            rec = found.setdefault(id(box.element), {"avail": box.border_width() * 0.75, "lines": 0, "page": number})
            for line in box.children:
                if not isinstance(line, boxes.LineBox):
                    continue
                rec["lines"] += 1
                if advance is None:
                    for t in line.descendants():
                        if isinstance(t, boxes.TextBox) and t.text.isascii() and "\t" not in t.text \
                                and len(t.text.rstrip()) > 20:
                            ratio = t.width / len(t.text) / t.style["font_size"]
                            if 0.45 < ratio < 0.75:                  # else: not a plain run of characters
                                advance = MONO_ADVANCE if abs(ratio - MONO_ADVANCE) < 0.002 else ratio
                            break
    out = []
    for e in order:
        rec = found.get(id(e))
        if rec is None:
            return [], None
        rec["expected"] = "".join(e.itertext()).rstrip("\n").count("\n") + 1
        out.append(rec)
    return out, advance


def refit_screens(doc, facts, advance, min_size=CODE_MIN_SIZE):
    """Rebuild every screen block of the HTML for the width it really has on the page."""
    if len(SCREEN_RE.findall(doc)) != len(facts):
        return doc
    it = iter(facts)

    def again(m):
        body = html.unescape(WRAP_RE.sub("", m.group(3)))
        return screen_html(body, next(it)["avail"], m.group(2) or "", bool(m.group(1)), advance, min_size)[:-1]

    return SCREEN_RE.sub(again, doc)


FIGURE_RE = re.compile(r'<figure class="([^"]*)"([^>]*?) style="([^"]*)"')
SYNTAX_MIN = 0.57         # 14px syntax-diagram text never prints below about 6pt
FILL_FREE = 1 / 3.0       # a page counts as left open when this share of it is empty
FILL_ABOVE = 0.22         # share of a page that heading and lead-in above the figure may take


def measure_figures(document):
    """Layout facts of every figure of a rendered document, in document order:
    [{"page": n, "height": px with margins and caption, "above": px between the
    top of the page and the figure, "free": px left empty at the end of the page
    before, "body": px height of the text area}]."""
    from weasyprint.formatting_structure import boxes
    out, seen, end = [], set(), None
    for number, page in enumerate(document.pages, 1):
        root = page._page_box
        top = root.content_box_y()
        area = next((c for c in root.children if not isinstance(c, boxes.MarginBox)), None)
        if area is None:
            return []
        figures, last = [], top
        for box in area.descendants():
            if isinstance(box, boxes.LineBox):
                last = max(last, box.position_y + box.height)
            elif box.element_tag == "figure" and isinstance(box, boxes.BlockBox) and box.element is not None:
                last = max(last, box.position_y + box.margin_height())
                if id(box.element) not in seen:
                    seen.add(id(box.element))
                    figures.append(box)
        for box in sorted(figures, key=lambda b: b.position_y):
            out.append({"page": number, "height": box.margin_height(), "above": box.position_y - top,
                        "free": 0.0 if end is None else end, "body": root.height})
        end = max(0.0, top + root.height - last)
    return out


def fill_pages(doc, pdf, render, limit=12):
    """A figure that starts a page while the page before it is left at least one
    third empty is scaled down until it fits there, as long as its text stays at
    about 6pt or above. Only a heading and a lead-in may stand above the figure;
    turned and continued figures stay as they are. One figure at a time: the
    result is laid out again and kept only if the figure really moved up.
    Returns (doc, pdf, number of figures scaled down)."""
    tried, moved = set(), 0
    for _ in range(limit):
        facts = measure_figures(pdf)
        tags = [m for m in FIGURE_RE.finditer(doc) if "ibm-screen-only" not in m.group(1).split()]
        if not facts or len(facts) != len(tags):
            break
        for i, (fact, m) in enumerate(zip(facts, tags)):
            cls = set(m.group(1).split())
            size = re.search(r"--sw:([\d.]+)px;.*?--pw:([\d.]+)in;--ph:([\d.]+)in", m.group(3))
            if i in tried or size is None or fact["free"] < FILL_FREE * fact["body"] \
                    or fact["above"] > FILL_ABOVE * fact["body"] \
                    or cls & {"ibm-figure--rotated", "ibm-figure--landscape", "ibm-print-only"}:
                continue
            natural, pw, ph = (float(v) for v in size.groups())
            art = ph * PX
            k = (fact["free"] - fact["above"] - (fact["height"] - art) - 14.0) / art
            if not 0.0 < k < 1.0 or pw * PX / natural * k < (SYNTAX_MIN if "ibm-syntax" in cls else MIN_SCALE):
                continue
            tried.add(i)
            style = m.group(3).replace("--pw:%sin;--ph:%sin" % size.groups()[1:],
                                       "--pw:%.3fin;--ph:%.3fin" % (pw * k, ph * k))
            trial = doc[:m.start(3)] + style + doc[m.end(3):]
            laid = render(trial)
            after = measure_figures(laid)
            if len(after) == len(facts) and after[i]["page"] < fact["page"]:
                doc, pdf, moved = trial, laid, moved + 1
            break
        else:
            break
    return doc, pdf, moved


WHITE = {"white", "#fff", "#ffffff", "rgb(255,255,255)"}


def svg_drawing_box(svg):
    """Bounding box (x, y, w, h) of what an SVG actually draws, so a logo that
    sits in one corner of a large canvas is cropped to itself. Handles the basic
    shapes under translate() transforms; white fills without stroke (background
    plates) are ignored. Returns None when the extent cannot be determined
    (text, images, other transforms, relative path commands)."""
    try:
        root = ET.fromstring(svg)
    except ET.ParseError:
        return None
    boxes = []

    def num(el, key, default=0.0):
        m = re.match(r"\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)", el.get(key) or "")
        return float(m.group(1)) if m else default

    def walk(el, ox, oy, fill, stroke, width):
        tag = el.tag.split("}")[-1] if isinstance(el.tag, str) else ""
        if tag in ("defs", "style", "metadata", "title", "desc", "clipPath", "mask", "symbol",
                   "marker", "linearGradient", "radialGradient", "pattern", ""):
            return
        if el.get("transform"):
            m = re.fullmatch(r"\s*translate\(\s*([-\d.eE]+)(?:[ ,]+([-\d.eE]+))?\s*\)\s*", el.get("transform"))
            if not m:
                raise ValueError("transform")
            ox, oy = ox + float(m.group(1)), oy + float(m.group(2) or 0)
        fill = (el.get("fill") or fill).strip().lower()
        stroke = (el.get("stroke") or stroke).strip().lower()
        width = num(el, "stroke-width", width)
        pts = None
        if tag == "rect":
            x, y = num(el, "x"), num(el, "y")
            pts = [(x, y), (x + num(el, "width"), y + num(el, "height"))]
        elif tag in ("circle", "ellipse"):
            rx, ry = (num(el, "r"),) * 2 if tag == "circle" else (num(el, "rx"), num(el, "ry"))
            pts = [(num(el, "cx") - rx, num(el, "cy") - ry), (num(el, "cx") + rx, num(el, "cy") + ry)]
        elif tag == "line":
            pts = [(num(el, "x1"), num(el, "y1")), (num(el, "x2"), num(el, "y2"))]
        elif tag in ("polygon", "polyline", "path"):
            data = el.get("points") or el.get("d") or ""
            if tag == "path" and re.search(r"[a-zHVAhva]", re.sub(r"[zZ]", "", data)):
                raise ValueError("path")                 # relative or one-axis commands: not bounded here
            v = [float(x) for x in re.findall(r"[-+]?[\d.]+(?:[eE][-+]?\d+)?", data)]
            pts = list(zip(v[0::2], v[1::2]))
        elif tag in ("text", "image", "use", "foreignObject"):
            raise ValueError(tag)
        if pts and not (fill in WHITE and stroke in ("", "none")) and not (fill == "none" and stroke in ("", "none")):
            pad = width / 2 if stroke not in ("", "none") else 0.0
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            boxes.append((ox + min(xs) - pad, oy + min(ys) - pad, ox + max(xs) + pad, oy + max(ys) + pad))
        for child in el:
            walk(child, ox, oy, fill, stroke, width)

    try:
        walk(root, 0.0, 0.0, "black", "", 1.0)
    except ValueError:
        return None
    if not boxes:
        return None
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    if x1 <= x0 or y1 <= y0:
        return None
    pad = 0.02 * max(x1 - x0, y1 - y0)
    return x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad


def load_logo(path, viewbox=None):
    """Title-page logo as HTML, 0.75in high. An SVG is inlined and cropped to its
    drawing (or to viewbox, "x y w h"); a raster image becomes a data: URI.
    Active content in an SVG is refused."""
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path) or os.path.getsize(path) > 2 << 20:
        sys.exit("md2ibm: --logo: not a file of at most 2 MiB: %s" % path)
    if ext != ".svg":
        mime = Converter.IMAGE_TYPES.get(ext)
        if not mime:
            sys.exit("md2ibm: --logo: unsupported image type: %s" % path)
        with open(path, "rb") as f:
            return '<img class="ibm-logo" style="height:0.75in" alt="" src="data:%s;base64,%s">' % (
                mime, base64.b64encode(f.read()).decode("ascii"))
    svg = open(path, encoding="utf-8").read()
    svg = re.sub(r"<!--.*?-->", "", svg[max(svg.find("<svg"), 0):], flags=re.S).strip()
    if not svg.startswith("<svg") or re.search(
            r"<script|<foreignObject|<iframe|\son\w+\s*=|javascript:|(?:href|src)\s*=\s*[\"'](?!#)", svg, re.I):
        sys.exit("md2ibm: --logo: not an SVG, or it holds scripts or external references: %s" % path)
    box = None
    if viewbox:
        box = tuple(float(x) for x in viewbox.replace(",", " ").split())
    box = box or svg_drawing_box(svg)
    if not box:
        m = re.search(r"viewBox=\"([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)\"", svg)
        if not m:
            sys.exit("md2ibm: --logo: SVG has no viewBox and its extent is not computable; use --logo-viewbox")
        box = tuple(float(x) for x in m.groups())
    height = 0.75
    width = height * box[2] / box[3]
    if width > 2.4:                                      # very wide marks: limit the width instead
        width, height = 2.4, 2.4 * box[3] / box[2]
    head, rest = svg.split(">", 1)
    head = re.sub(r"\s(?:width|height|viewBox|class|style|role|aria-label)=\"[^\"]*\"", "", head)
    return ('%s class="ibm-logo" role="img" aria-label="Logo" viewBox="%.2f %.2f %.2f %.2f" '
            'style="width:%.3fin;height:%.3fin">%s' % ((head,) + tuple(box) + (width, height, rest)))


class _Syn:
    """Synthetic block node produced by Converter.regroup()."""
    tag = info = content = ""
    hidden = False

    def __init__(self, type, children=None, **kw):
        self.type, self.children = type, children or []
        self.__dict__.update(kw)


class _Text:
    """Stand-in text node for rewritten notice lead-ins."""
    type, children = "text", []

    def __init__(self, content):
        self.content = content


def convert(src_text, args, srcpath):
    meta, text = split_front_matter(src_text)
    set_language(getattr(args, "lang", None) or meta.get("lang"))
    text = normalise_directives(text, args.doc_version or meta.get("version"))
    text = normalise_notices(text)
    md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    try:
        from mdit_py_plugins.deflist import deflist_plugin
        md.use(deflist_plugin)
    except ImportError:
        pass
    tree = SyntaxTreeNode(md.parse(text))
    conv = Converter(args, meta, srcpath)
    conv.md = md
    body = conv.body(tree)
    g = lambda k, d="": str(getattr(args, k, None) or meta.get(k) or d)       # noqa: E731
    title = g("title") or getattr(conv, "title_text", "") or "Untitled"
    pw = PAGE_SIZES[args.page_size.lower()][0]
    css_args = {"wide_w": pw - 0.8 - 1.75 + 1.15, "page_size": args.page_size.lower() if args.page_size.lower() == "letter" else "A4",
                "copyright": g("copyright").replace("\\", "\\\\").replace('"', '\\"')}
    css_args["accent"] = g("accent", "#003399")
    css_args["cover_h"] = PAGE_SIZES[args.page_size.lower()][1] - 1.8 - 0.35 - 0.15   # title page body, inches
    if not re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", css_args["accent"]):
        sys.exit("md2ibm: accent colour must be #rgb or #rrggbb: %s" % css_args["accent"])
    css = (REFERENCE_CSS + EXTENSION_CSS) % css_args
    head = ['<!DOCTYPE html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n' % esc(g("lang", "en")),
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n',
            "<title>%s</title>\n" % esc(title + (": " + g("subtitle") if g("subtitle") else ""), quote=False)]
    if g("author"):
        head.append('<meta name="author" content="%s">\n' % esc(g("author")))
    head.append('<meta name="generator" content="md2ibm.py">\n')
    head.append("<style>%s</style>\n</head>\n<body>\n" % css)
    doc = "".join(head) + conv.cover() + conv.contents() + \
        '<main class="ibm-manual-body">\n%s</main>\n</body>\n</html>\n' % body
    return fix_anchors(doc)


def fix_anchors(doc):
    """Point "#fragment" links that match no id at the id that differs only in
    punctuation (a link written "#keys-in-1.50" for the heading id "keys-in-150").
    Links without any such id are reported."""
    ids = set(re.findall(r'\sid="([^"]+)"', doc))
    plain = {}
    for i in ids:
        plain.setdefault(re.sub(r"[^a-z0-9]", "", i.lower()), []).append(i)
    missing = set()

    def link(m):
        frag = html.unescape(m.group(1))
        if frag in ids:
            return m.group(0)
        hit = plain.get(re.sub(r"[^a-z0-9]", "", frag.lower()), [])
        if len(hit) == 1:
            return 'href="#%s"' % esc(hit[0])
        missing.add(frag)
        return m.group(0)

    doc = re.sub(r'href="#([^"]+)"', link, doc)
    for frag in sorted(missing):
        print("md2ibm: link target not found: #%s" % frag, file=sys.stderr)
    return doc


def main():
    ap = argparse.ArgumentParser(
        description="Markdown to early-2000s technical-manual HTML/PDF",
        epilog="Documentation: README.md. Copyright (C) 2026 Rainer Tammer, GNU GPL version 3 or later. "
               "Not affiliated with IBM; IBM is a trademark of International Business Machines "
               "Corporation (see Notices in README.md).")
    ap.add_argument("-V", "--version", action="version", version="md2ibm.py " + VERSION)
    ap.add_argument("--print-mermaid-config", action="store_true",
                    help="print the mermaid configuration (JSON) used for diagrams and exit")
    ap.add_argument("input", nargs="?", help="Markdown file")
    ap.add_argument("-o", "--output", help="HTML output (default: input name with .html)")
    ap.add_argument("--pdf", help="also write a PDF through WeasyPrint")
    for opt in ("title", "subtitle", "doc-number", "doc-type", "brand", "author",
                "copyright", "edition", "lang"):
        ap.add_argument("--" + opt, help="cover / metadata field (overrides front matter)")
    ap.add_argument("--wide-figures", choices=["rotate", "landscape"], default="rotate",
                    help="print: a diagram much wider than tall is turned 90 degrees on a portrait page "
                         "(rotate, default; header and footer stay upright) or set on a landscape page")
    ap.add_argument("--code-min-size", type=float, default=CODE_MIN_SIZE, metavar="PT",
                    help="print: smallest font size of a code block. A block shrinks from 9pt until its "
                         "lines fit; lines too long for this size are broken at blanks (default %(default)s)")
    ap.add_argument("--logo", help="title-page logo, top right: SVG (inlined, cropped to its drawing) or PNG/JPEG/GIF/WebP")
    ap.add_argument("--logo-viewbox", metavar='"X Y W H"', help="crop an SVG logo to this viewBox instead of its drawing")
    ap.add_argument("--accent", metavar="#RRGGBB", help="accent colour: title, links, frame bar (default #003399)")
    ap.add_argument("--cover", choices=["open", "frame"], default=None,
                    help="title page: open (default; label and logo on top, large title, number bottom right) "
                         "or frame (title block between a colour bar and a rule)")
    ap.add_argument("--base-url", help="prefix for relative links, e.g. a repository blob URL")
    ap.add_argument("--source-root", help="tree searched for relative link targets (default: input's directory)")
    ap.add_argument("--doc-path", help="file the input stands for when it is a preprocessed copy "
                                       "(links and images resolve as if the input were this file)")
    ap.add_argument("--local-docs", action="store_true",
                    help="links to sibling .md/.html documents point at their manuals (same relative path, .html)")
    ap.add_argument("--page-size", default="letter", type=str.lower, choices=["letter", "a4"],
                    help="print page size: letter (default) or a4")
    ap.add_argument("--toc-depth", type=int, default=2, help="1 = chapters, 2 = chapters and sections")
    ap.add_argument("--no-toc", action="store_true")
    ap.add_argument("--keep-contents", action="store_true",
                    help="keep a hand-written 'Contents' section in addition to the generated one")
    ap.add_argument("--no-mermaid", action="store_true", help="keep mermaid blocks as source")
    ap.add_argument("--mmdc", help="path to mermaid-cli")
    ap.add_argument("--chrome", help="browser binary for mermaid-cli (default: google-chrome/chromium on PATH, "
                                     "else the browser mermaid-cli's puppeteer installed)")
    ap.add_argument("--chrome-no-sandbox", action="store_true",
                    help="start the browser without its sandbox (implied when running as root on Linux)")
    ap.add_argument("--cache-dir", help="where rendered diagrams are cached")
    ap.add_argument("--doc-version", help="value for {version} in a <!--stats--> block")
    ap.add_argument("--syntax-cache", help="directory of pre-generated railroad SVGs "
                                           "(default: <source-root>/tools/syntax-cache)")
    args = ap.parse_args()
    if args.print_mermaid_config:
        print(json.dumps(MERMAID_CONFIG, indent=2))
        return
    if not args.input:
        ap.error("input file missing")
    if not os.path.isfile(args.input):
        ap.error("input file not found: %s" % args.input)
    for opt in ("source_root", "syntax_cache"):
        if getattr(args, opt) and not os.path.isdir(getattr(args, opt)):
            ap.error("--%s: not a directory: %s" % (opt.replace("_", "-"), getattr(args, opt)))
    if args.logo and not os.path.isfile(args.logo):
        ap.error("--logo: file not found: %s" % args.logo)
    if args.logo_viewbox:
        try:
            box = [float(x) for x in args.logo_viewbox.replace(",", " ").split()]
        except ValueError:
            box = []
        if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
            ap.error('--logo-viewbox: four numbers "X Y W H" with W and H above 0')
    if not 4.0 <= args.code_min_size <= CODE_SIZE:
        ap.error("--code-min-size: a size from 4 to %g (pt)" % CODE_SIZE)
    if args.toc_depth not in (1, 2):
        ap.error("--toc-depth must be 1 or 2")

    src = open(args.input, encoding="utf-8").read()
    out = args.output or os.path.splitext(args.input)[0] + ".html"
    doc = convert(src, args, args.doc_path or args.input)
    pdf = None
    if args.pdf:
        import weasyprint
        base = os.path.dirname(os.path.abspath(args.doc_path or args.input))
        pdf = weasyprint.HTML(string=doc, base_url=base).render()
        # Code blocks are sized from the page geometry. Check them against the real
        # layout and rebuild them once if a container was narrower than assumed.
        facts, advance = measure_screens(pdf)
        if facts:
            fitted = refit_screens(doc, facts, advance or MONO_ADVANCE, args.code_min_size)
            if fitted != doc:
                doc = fitted
                pdf = weasyprint.HTML(string=doc, base_url=base).render()
                facts, advance = measure_screens(pdf)
        # A figure that starts a page and leaves the page before it open is scaled
        # down to fit there, within the 6pt limit.
        doc, pdf, moved = fill_pages(doc, pdf, lambda d: weasyprint.HTML(string=d, base_url=base).render())
        if moved:
            facts, advance = measure_screens(pdf)
        if facts:
            for f in facts:
                if f["lines"] > f["expected"]:
                    print("md2ibm: warning: code block on page %d wraps (%d lines set as %d)"
                          % (f["page"], f["expected"], f["lines"]), file=sys.stderr)
    open(out, "w", encoding="utf-8").write(doc)
    print("wrote %s (%d bytes)" % (out, len(doc.encode("utf-8"))))
    if pdf is not None:
        pdf.write_pdf(args.pdf)
        print("wrote %s (%d pages)" % (args.pdf, len(pdf.pages)))


if __name__ == "__main__":
    main()
