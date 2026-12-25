# md2ibm -- Markdown to technical-manual HTML and PDF

Converts a Markdown file into one self-contained HTML5 file styled like an
early-2000s technical manual (outdented sans-serif headings, serif body, ruled
notices, flat screen boxes, horizontal-rule tables), and optionally into a
paginated PDF in A4 or letter. `build-all.py` runs it over every `.md` file of
a set of repositories.

The page design is loosely modelled on IBM technical manuals of that time. The
project is not affiliated with IBM (see [Notices](#notices)).

Version 1.0. Copyright (C) 2026 Rainer Tammer. GNU General Public License,
version 3 or later (see [License](#license)).

## Synopsis

```sh
md2ibm.py INPUT.md [-o OUT.html] [--pdf OUT.pdf] [--page-size a4|letter] [options]
md2ibm.py -h | --help
md2ibm.py -V | --version
md2ibm.py --print-mermaid-config

build-all.py --repos DIR --out DIR [--sizes a4,letter] [--jobs N] [--only PROJECT] [--no-pdf]
```

Without `-o` the HTML is written beside the input (`INPUT.html`). The HTML is
always written; the PDF only with `--pdf`.

## Requirements

| Component | Needed for | Minimum | Tested with |
|---|---|---|---|
| Python | everything | 3.10 | 3.13.18 |
| markdown-it-py | parsing (required) | 4.x needs Python 3.10 | 4.2.0 |
| mdit-py-plugins | definition lists (optional) | | 0.7.0 |
| PyYAML | YAML front matter (optional) | | 6.0.3 |
| WeasyPrint | `--pdf` (optional) | Python 3.10, Pango 1.44 | 70.0 |
| Node.js | mermaid-cli | 22.13 | 22.23.5 |
| @mermaid-js/mermaid-cli (`mmdc`) | diagrams (optional) | | 12.2.0 |
| Mermaid | drawn by mermaid-cli | | 12.4.1 |
| Chrome or Chromium | mermaid-cli renders in it | | Chrome for Testing 158 |
| Fonts | print | see [Fonts](#5-fonts) | Liberation, TeX Gyre Heros |

What is missing is skipped, not fatal: without PyYAML front matter is read as
plain `key: value` lines, without mdit-py-plugins definition lists stay
paragraphs, without `mmdc` a diagram is printed as its source text (or as the
ASCII rendition the document carries). `--pdf` without WeasyPrint is an error.

The converter was developed and tested on Linux (Ubuntu 24.04). The Windows
steps below follow the installation instructions of the upstream projects. The
SLES steps follow the SUSE package lists for 15 SP7. The converter itself has
not been run on Windows or on SLES.

## Installation on Linux

### 1. Python and the Pango libraries

WeasyPrint draws text with Pango. With the Python wheels only the runtime
libraries are needed, no compiler.

Debian 11 or later:

```sh
apt install python3-pip python3-venv libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0
```

Ubuntu 20.04 or later:

```sh
apt install python3-pip python3-venv libpango-1.0-0 libharfbuzz0b \
    libpangoft2-1.0-0 libharfbuzz-subset0
```

Fedora 39 or later:

```sh
dnf install python-pip pango
```

Arch:

```sh
pacman -S python-pip pango
```

SLES 15 SP7: see [Installation on SLES 15 SP7](#installation-on-sles-15-sp7).

Other distributions (openSUSE and SLES are not covered by the WeasyPrint
documentation): install Python 3.10 or later with `venv` and `pip`, and the
runtime packages that provide `libpango-1.0`, `libpangoft2-1.0`, `libharfbuzz`
and `libharfbuzz-subset`. Check the versions:

```sh
python3 --version        # 3.10 or later
pango-view --version     # 1.44 or later (pango-view may be in a separate tools package)
```

### 2. Python packages

```sh
python3 -m venv ~/md2ibm-venv
. ~/md2ibm-venv/bin/activate
pip install markdown-it-py mdit-py-plugins PyYAML weasyprint
weasyprint --info
```

`weasyprint --info` prints the WeasyPrint, Python and Pango versions. If it
fails with `cannot load library ...`, a Pango library from step 1 is missing.

### 3. Node.js and mermaid-cli (diagrams)

mermaid-cli 12.2.0 requires Node.js 22.13 or later. Distribution packages are
often older. Check, and take a current LTS from <https://nodejs.org> if needed:

```sh
node --version
```

mermaid-cli and Mermaid are two packages. mermaid-cli 12.2.0 accepts every
Mermaid 12 from 12.2.0 on, and `npm install -g @mermaid-js/mermaid-cli` takes
the newest of them at install time. A directory that names both packages pins
the pair:

```sh
mkdir -p ~/md2ibm-mermaid && cd ~/md2ibm-mermaid
npm init -y
npm install --save-exact @mermaid-js/mermaid-cli@12.2.0 mermaid@12.4.1
npm ls mermaid                        # every line: mermaid@12.4.1
export PATH="$HOME/md2ibm-mermaid/node_modules/.bin:$PATH"
mmdc --version                        # 12.2.0
```

`mmdc --version` prints the mermaid-cli version, `npm ls mermaid` the Mermaid
version that draws the diagrams. `md2ibm.py` and `build-all.py` take `mmdc`
from `PATH`, so put the `export` line into the shell profile.
`md2ibm.py --mmdc ~/md2ibm-mermaid/node_modules/.bin/mmdc` names the binary
without `PATH`. `package.json` and `package-lock.json` in the directory record
the versions, and `npm ci` restores them on another machine.

mermaid-cli 11.16 (Mermaid 11.16.1; Node.js 18.19, or 20.0 and later) still
works with the built-in diagram configuration.

### 4. The browser for mermaid-cli

mermaid-cli drives a headless Chrome through puppeteer. There are two ways to
provide the browser.

**Puppeteer's own Chrome (default).** `npm install` downloads a Chrome build
into `~/.cache/puppeteer` (`PUPPETEER_CACHE_DIR` moves it). Nothing else to do.
If it was not downloaded during the install, run in the directory of step 3:

```sh
npx puppeteer browsers install
```

**An installed Chrome or Chromium.** Use this when the download is not
possible (proxy, air gap). Skip the download at install time (step 3) and
name the binary when converting:

```sh
PUPPETEER_SKIP_DOWNLOAD=1 npm install --save-exact \
    @mermaid-js/mermaid-cli@12.2.0 mermaid@12.4.1
md2ibm.py README.md --chrome /usr/bin/chromium --pdf README.pdf
```

Without `--chrome`, `md2ibm.py` takes the first of `google-chrome`,
`chromium`, `chromium-browser` found on `PATH`, else puppeteer's own.
The mermaid-cli documentation notes that puppeteer is only guaranteed to work
with the Chrome build it downloads itself.

**Sandbox.** Chrome does not start with its sandbox as root. `md2ibm.py` adds
`--no-sandbox` by itself when it runs as root. As a normal user the sandbox
stays on. If Chrome still fails with `Failed to launch chrome` or a sandbox
message (containers, restricted user namespaces), add `--chrome-no-sandbox`.

### 5. Fonts

The stylesheet asks for Helvetica/Arial, Times New Roman and Courier New. On
Linux install metric-compatible replacements:

```sh
apt install fonts-liberation          # Debian, Ubuntu
dnf install liberation-fonts          # Fedora
fc-match Helvetica; fc-match "Times New Roman"; fc-match "Courier New"
```

`fc-match` shows what will be used. Check marks, arrows and similar symbols
fall back to any installed font that has them (DejaVu covers them). Diagram
text is laid out by Chrome and printed by WeasyPrint, so both must resolve
`Helvetica, Arial, sans-serif` to the same font. On one machine they do.

### 6. Test

```sh
md2ibm.py --version
md2ibm.py README.md -o /tmp/README.html --pdf /tmp/README.pdf --page-size a4
```

Expected output: `wrote /tmp/README.html (N bytes)` and
`wrote /tmp/README.pdf (N pages)`. A line starting with `md2ibm:` on stderr is
a warning (diagram not rendered, link target not found).

## Installation on SLES 15 SP7

Package and module names are taken from the SUSE update announcements and the
SUSE Package Hub lists for 15 SP7. The steps have not been run on a SLES
system. `SUSEConnect` and `zypper` run as `root`.

SLES 15 has Python 3.6 as `python3` and no Node.js or Chromium in the base
product.

| Needed | Packages | Source |
|---|---|---|
| Python 3.13 | `python313`, `python313-pip` | Python 3 Module |
| Pango, HarfBuzz | `libpango-1_0-0`, `libharfbuzz0`, `libharfbuzz-subset0` | Basesystem Module |
| Node.js 22 | `nodejs22`, `npm22`, `nodejs-common` | Web and Scripting Module |
| Chromium | `chromium` | SUSE Package Hub |
| Fonts | `liberation-fonts`, `dejavu-fonts` | SLES repositories |

`zypper search-packages NAME` shows which module provides a package, including
modules that are not activated.

### 1. Modules

```sh
SUSEConnect --list-extensions
SUSEConnect -p sle-module-python3/15.7/x86_64
SUSEConnect -p sle-module-web-scripting/15.7/x86_64
SUSEConnect -p PackageHub/15.7/x86_64
```

`--list-extensions` prints the activation command of every module for the
installed architecture. Use those lines if they differ from the ones above.

Package Hub is needed for Chromium only (step 4). Its packages are built by the
openSUSE community and are not covered by SUSE support.

### 2. Python 3.13, Pango and the Python packages

```sh
zypper in python313 python313-pip libpango-1_0-0 libharfbuzz0 libharfbuzz-subset0
python3.13 --version
rpm -q libpango-1_0-0         # 1.44 or later
```

`libpango-1_0-0` contains `libpango-1.0` and `libpangoft2-1.0`. The system
`python3` (3.6) is too old and stays as it is. Call the new interpreter as
`python3.13`.

```sh
python3.13 -m venv ~/md2ibm-venv
. ~/md2ibm-venv/bin/activate
pip install markdown-it-py mdit-py-plugins PyYAML weasyprint
weasyprint --info
```

Package Hub also has `python311-weasyprint` 60.2. It is not used here: the
converter is tested with WeasyPrint 70, and the other Python packages have to
be in the same interpreter.

### 3. Node.js

```sh
zypper in nodejs22 npm22 nodejs-common
node --version                # v22.13 or later
```

mermaid-cli 12.2.0 requires Node.js 22.13. The module carries 22.15.1 or later
(SUSE-SU-2025:01879-1).

The SUSE binaries are versioned: `node22`, `npm22`, `npx22`. `nodejs-common`
provides `node`, `npm` and `npx` without the suffix. `mmdc` starts through
`node`, so the unversioned name is required.

### 4. The browser and mermaid-cli

With Chromium from Package Hub, puppeteer's own download is skipped:

```sh
zypper in chromium
mkdir -p ~/md2ibm-mermaid && cd ~/md2ibm-mermaid
npm init -y
PUPPETEER_SKIP_DOWNLOAD=1 npm install --save-exact \
    @mermaid-js/mermaid-cli@12.2.0 mermaid@12.4.1
npm ls mermaid                        # every line: mermaid@12.4.1
export PATH="$HOME/md2ibm-mermaid/node_modules/.bin:$PATH"
mmdc --version                        # 12.2.0
```

The directory pins mermaid-cli and Mermaid as described in
[Node.js and mermaid-cli](#3-nodejs-and-mermaid-cli-diagrams).

`md2ibm.py` finds `chromium` on `PATH` by itself. `--chrome /usr/bin/chromium`
names it explicitly. The dependencies of the package bring the graphics
libraries a headless browser needs on a server without a desktop.

If `zypper` cannot resolve the dependencies of `chromium` (the Package Hub
report for 15 SP7 listed the build of version 139 with an unresolved
`libffmpeg.so`), use puppeteer's Chrome instead. Download it in the same
directory, list the libraries the downloaded Chrome does not find, and install
each one by its capability:

```sh
npx puppeteer browsers install
ldd ~/.cache/puppeteer/chrome/*/chrome-linux64/chrome | grep 'not found'
zypper in -C 'libgbm.so.1()(64bit)'
```

`libgbm.so.1` is an example. Repeat the last command with every name the `ldd`
line prints.

Sandbox and `--chrome-no-sandbox`: as in
[The browser for mermaid-cli](#4-the-browser-for-mermaid-cli).

### 5. Fonts

```sh
zypper in liberation-fonts dejavu-fonts
fc-match Helvetica; fc-match "Times New Roman"; fc-match "Courier New"
```

All three `fc-match` lines must name a Liberation font.

### 6. Test

As in [Test](#6-test), with the virtual environment of step 2 active.

## Installation on Windows

### 1. Python

Install the "Python Install Manager" from the Microsoft Store (the route the
WeasyPrint documentation names), or the installer from <https://www.python.org>.
Python 3.10 or later.

### 2. Pango through MSYS2

Install MSYS2 from <https://www.msys2.org> with the default options. Open the
**MSYS2 UCRT64** shell and run:

```sh
pacman -S mingw-w64-ucrt-x86_64-pango
```

Close the shell.

### 3. Python packages

In a Command Prompt:

```cmd
python -m venv venv
venv\Scripts\activate.bat
python -m pip install markdown-it-py mdit-py-plugins PyYAML weasyprint
python -m weasyprint --info
```

If `--info` reports that a DLL cannot be loaded, tell WeasyPrint where MSYS2
put them (adjust the path if MSYS2 is not in `C:\msys64`):

```cmd
set WEASYPRINT_DLL_DIRECTORIES=C:\msys64\ucrt64\bin
```

WeasyPrint also publishes a standalone Windows executable with each release.
`md2ibm.py` imports WeasyPrint as a Python module, so the executable alone does
not serve `--pdf`. It can convert the HTML that `md2ibm.py` wrote:
`weasyprint.exe manual.html manual.pdf`.

### 4. Node.js and mermaid-cli

Install the Node.js LTS from <https://nodejs.org> (or
`winget install OpenJS.NodeJS.LTS`), open a new Command Prompt, then:

```cmd
node --version
mkdir "%USERPROFILE%\md2ibm-mermaid"
cd /d "%USERPROFILE%\md2ibm-mermaid"
npm init -y
npm install --save-exact @mermaid-js/mermaid-cli@12.2.0 mermaid@12.4.1
npm ls mermaid
set PATH=%USERPROFILE%\md2ibm-mermaid\node_modules\.bin;%PATH%
mmdc --version
```

mermaid-cli 12.2.0 requires Node.js 22.13 or later. `npm ls mermaid` has to
show `mermaid@12.4.1` on every line, `mmdc --version` prints 12.2.0. The
directory pins both packages as described for Linux in
[Node.js and mermaid-cli](#3-nodejs-and-mermaid-cli-diagrams). `set PATH`
holds for the open Command Prompt. Add the directory to the user `Path`
variable (System Properties, Environment Variables) to keep it.

### 5. The browser

As on Linux: puppeteer downloads its own Chrome during `npm install`. To use an
installed Chrome instead, set the variable before the `npm install` of step 4:

```cmd
set PUPPETEER_SKIP_DOWNLOAD=1
npm install --save-exact @mermaid-js/mermaid-cli@12.2.0 mermaid@12.4.1
python md2ibm.py README.md --pdf README.pdf ^
    --chrome "C:\Program Files\Google\Chrome\Application\chrome.exe"
```

### 6. Fonts and test

Arial, Times New Roman and Courier New are part of Windows. Test:

```cmd
python md2ibm.py --version
python md2ibm.py README.md -o README.html --pdf README.pdf --page-size a4
```

## Diagrams: Mermaid to image

`md2ibm.py` turns each Mermaid block into an SVG with mermaid-cli and embeds it
in the HTML. No script and no network access is needed to view the result.

For every diagram it runs:

```sh
mmdc -q -p PUPPETEER.json -c MERMAID.json -i DIAGRAM.mmd -o DIAGRAM.svg -b white --svgId ID
```

- `MERMAID.json` is the built-in black-on-white configuration: theme `base`,
  layout `dagre`, look `classic`, white fills, black strokes, Helvetica 13px,
  SVG text labels (no HTML labels, which the PDF engine cannot draw), curved
  edges, no minimum node width. Print it with
  `md2ibm.py --print-mermaid-config`.
- `PUPPETEER.json` carries the browser path (`--chrome`) and the sandbox switch.
- Rendered SVGs are cached by content in `--cache-dir` (default: `md2ibm-cache`
  in the system temporary directory). A second run, or the second page size,
  does not start the browser again.

The same conversion by hand, to SVG, PNG or PDF:

```sh
md2ibm.py --print-mermaid-config > mermaid.json
mmdc -c mermaid.json -i diagram.mmd -o diagram.svg -b white
mmdc -c mermaid.json -i diagram.mmd -o diagram.png -b white
mmdc -c mermaid.json -i diagram.mmd -o diagram.pdf
```

As root add a puppeteer file: `echo '{"args":["--no-sandbox"]}' > p.json` and
`mmdc -p p.json ...`.

Mermaid 12 changed its defaults: ELK layout instead of dagre, the `neo` look,
and nodes at least 120px wide. Without a configuration the same source gives a
larger diagram with right-angled edges. The built-in configuration sets
`layout: dagre`, `look: classic` and `minNodeWidth: 0`, and repeats the
flowchart spacing and wrapping width in the `state` section, which Mermaid 12
reads for state diagrams. Diagrams keep the size they had with Mermaid 11. The
label of a curved edge can sit at a different point of the edge.

Tested diagram types: `flowchart`, `stateDiagram-v2`, `sequenceDiagram`,
`erDiagram`, `railroad-ebnf-beta`. In a railroad-ebnf diagram keywords
(rounded boxes) and rule names (square boxes) are both drawn white and differ
by shape only.

How a figure is placed in print:

| Case | Placement |
|---|---|
| Fits the text column | In the column, at most natural size |
| Wider than the column | Across column and heading margin |
| Taller than a page (flowchart, state diagram) | Continued: "Figure 5 (Part 1 of 2)", cut between two ranks |
| Taller than a page (railroad-ebnf) | Continued in the same way, cut between two rules |
| Much wider than tall | Turned 90 degrees on the portrait page, see [Wide figures](#wide-figures) |
| Otherwise | Scaled to the page |

Diagram text is not printed below about 6pt unless the diagram cannot be split
(sequence and ER diagrams). Large ER diagrams therefore print small.

A paragraph that opens with bold text and stands directly before a diagram is
its lead-in and stays on the page of the figure. The figure is sized to leave
room for it. A figure that needs the whole page releases the lead-in: the
paragraph ends on the page before, and the figure starts the next page.

With `--pdf` the finished layout is checked for pages that a figure leaves
open. A figure that starts a page while at least one third of the page before
it is empty is scaled down until it fits there. Three conditions apply:

- The text stays at about 6pt or above (scale 0.62 for Mermaid diagrams, 0.57
  for railroad diagrams from the syntax cache).
- Only a heading and a lead-in stand above the figure on its page.
- The figure is neither turned nor continued over several pages.

Each change is laid out again and kept only if the figure moved to the page
before. A figure that would have to shrink further stays on its own page.

### Wide figures

`--wide-figures rotate` (default): a diagram that is much wider than tall stays
on a portrait page. The diagram and its caption are turned 90 degrees
counter-clockwise, so the top of the figure is at the left edge of the page and
the sheet is turned clockwise to read it. Running header, footer and page
number are not turned. Every page of the PDF has the same orientation, which
keeps two-sided printing simple.

| Item | Behaviour |
|---|---|
| Direction | Counter-clockwise on every page, front and back alike |
| Caption | Turned with the diagram, below it (at the right of the page) |
| Lead-in paragraph | Upright, above the figure on the same page. If that would cost more than 25% of the figure size, the figure takes a page of its own |
| Text after the figure | Continues on the same page when room is left |
| Width across the page | The text column, plus the heading margin when the figure needs it |
| Size check | A figure is only turned when that prints it larger than upright across column and heading margin |

`--wide-figures landscape`: the figure and its lead-in paragraph are set on a
landscape page of their own (`@page ibm-landscape`), with header and footer
along the long edge. The PDF then mixes portrait and landscape pages.

The HTML on screen is the same in both modes. In the HTML a turned figure is
`<figure class="ibm-figure ibm-figure--rotated">` with diagram and caption in
`<div class="ibm-figure-turn">`.

The caption is the bold lead-in of the nearest preceding paragraph
(`**Input pipeline.** Pasted text ...`), else the section heading.

## Options

| Option | Meaning |
|---|---|
| `-o FILE` | HTML output. Default: input name with `.html` |
| `--pdf FILE` | Also write a PDF (WeasyPrint) |
| `--page-size a4\|letter` | Print page size. Default `letter`. Also sets figure sizes and code-block widths, so build HTML and PDF with the same value |
| `--title`, `--subtitle` | Title page: title (printed in the accent colour) and subtitle. Default title: the first H1 |
| `--doc-type` | Title page: label at the top left, e.g. `Documentation` |
| `--logo FILE` | Title page: logo at the top right, 0.75in high. SVG (inlined, cropped to what it draws) or PNG, JPEG, GIF, WebP. At most 2 MiB. An SVG with scripts or external references is refused |
| `--logo-viewbox "X Y W H"` | Crop an SVG logo to this viewBox instead of the computed one |
| `--accent #RRGGBB` | Accent colour: title, links, frame bar. Default `#003399` |
| `--wide-figures rotate\|landscape` | Print: placement of a diagram much wider than tall. `rotate` (default) turns it on a portrait page, `landscape` sets it on a landscape page. See [Wide figures](#wide-figures) |
| `--code-min-size PT` | Print: smallest font size of a code block, 4 to 9. Default `6.5`. See [Code blocks](#code-blocks) |
| `--cover open\|frame` | Title page layout, see [Title page](#title-page). Default `open` |
| `--brand` | Title page: optional name line above the label. Not printed unless given |
| `--doc-number` | Publication number on the cover |
| `--edition` | Edition notice on the cover |
| `--author` | HTML/PDF author metadata |
| `--copyright` | Footer text, bottom left of every page |
| `--lang` | Document language: `lang` attribute and the language of the labels the converter adds, see [Language](#language). Default `en` |
| `--doc-version` | Value for `{version}` in a `<!--stats-->` block |
| `--toc-depth 1\|2` | Contents: chapters, or chapters and sections (default 2) |
| `--no-toc` | No generated contents |
| `--keep-contents` | Keep a hand-written `## Contents` list. By default it is dropped in favour of the generated one |
| `--base-url URL` | Prefix for relative links (for example a repository blob URL) |
| `--source-root DIR` | Tree searched for link targets and the syntax cache. Default: the input's directory |
| `--local-docs` | Links to sibling `.md` or `.html` documents point at their manuals (same relative path, `.html`) |
| `--doc-path FILE` | The input is a preprocessed copy of FILE: links and images resolve as for FILE |
| `--no-mermaid` | Do not render diagrams |
| `--mmdc PATH` | mermaid-cli binary. Default: `mmdc` on `PATH` |
| `--chrome PATH` | Browser for mermaid-cli |
| `--chrome-no-sandbox` | Start the browser without sandbox (implied for root on Linux) |
| `--cache-dir DIR` | Diagram cache |
| `--syntax-cache DIR` | Pre-generated railroad SVGs. Default: `<source-root>/tools/syntax-cache` |
| `--print-mermaid-config` | Print the diagram configuration as JSON and exit |
| `-V`, `--version` | Print the version and exit |
| `-h`, `--help` | Print the option summary and exit |

Cover and metadata options override YAML front matter with the keys `title`,
`subtitle`, `doc_number`, `doc_type`, `logo`, `accent`, `cover`, `brand`, `author`, `copyright`,
`edition`, `lang`, `version`.

## Input reference

Standard Markdown (CommonMark) with pipe tables and strikethrough.

| Input | Output |
|---|---|
| Front matter, cover options | `<header class="ibm-cover">`, see [Title page](#title-page) |
| First `#` heading | Cover title. With several `#` headings each becomes a chapter |
| `##` | Chapter: `<section class="ibm-section">`, ruled heading in the margin, running header |
| `###` | Heading in the margin |
| `####` | Heading in the text column |
| `> [!NOTE]`, `:::attention`, `<note type="caution">` | `<aside class="ibm-note ibm-note--TYPE">` |
| `> **Lead-in.** text` | Note with that lead-in |
| Plain `>` quotation | `<blockquote>` |
| ```` ```syntax ````, ```` ```railroad ```` with text | `<pre class="ibm-syntax">` |
| ```` ```mermaid ```` | Figure (see above) |
| Other fences, indented code | `<pre class="ibm-screen">` |
| `- **term** -- text` lists (dash or colon), definition lists | `<dl class="ibm-parml">` |
| Pipe tables | `<table class="ibm-table">`, header repeated on every page |
| `- [ ]`, `- [x]` | Check-box list |
| `![alt](file)` | Local images are embedded as `data:` URIs (inside the source tree, at most 8 MiB) |
| Inline HTML: `<br>`, `<kbd>`, `<sub>`, `<sup>` and similar | Passed through |
| Any other `<word>` in prose | Printed as text (placeholders such as `<repository>`) |

Notice types: `note`, `tip`, `important`, `attention`, `warning`, `warn`,
`restriction`, `caution`, `danger`, and `plain` (box without label).
A title after the marker (`> [!warn] Secrets in clear`) becomes a bold lead-in.

### render-doc directives

The markup of the fetchconfig documentation renderer (`render-doc.py`) is
understood as well:

| Input | Output |
|---|---|
| `## Title {#id} {nav: Short} {.class}` | Heading id and class. `nav` is ignored |
| `<!--nav-group: Name-->` | Part heading in the contents |
| `<!--stats-->` with `value \| label` lines | Facts table. `{version}` is replaced by `--doc-version` |
| `<!--tabs-->`, `<!--tab: Label-->` | Consecutive blocks, one `####` heading per tab |
| `<!--flag: TAG \| REQ-->` ... `<!--/flag-->` | Parameter list entry, REQ beside the flag |
| `<!--exit-list-->` with `- CODE \| text` items | Exit-code table |
| `[^N]` and a run of `[^N]: text` lines | Numbered notes at the place of the definitions |
| ```` ```railroad ```` naming a diagram | `<syntax-cache>/NAME.svg`, restyled black on white. Following lines are the caption |
| `<!--MERMAID` ... `MERMAID-->` | Figure. The ` ```text ` fallback fenced directly before it is dropped when the figure renders |

## Language

`--lang` (or `lang` in the front matter) sets the `lang` attribute of the HTML
and selects the labels the converter adds itself. The first two letters count,
so `de` and `de-DE` are the same. Label sets exist for `en` and `de`; any other
language gets the English labels.

| Label | `en` | `de` |
|---|---|---|
| Contents heading | Contents | Inhaltsverzeichnis |
| Figure caption | Figure 1 | Abbildung 1 |
| Split figure | (Part 1 of 2) | (Teil 1 von 2) |
| Notice labels | Note: Tip: Important: Attention: Restriction: Caution: Danger: | Hinweis: Tipp: Wichtig: Achtung: Einschränkung: Vorsicht: Gefahr: |

The cover texts (`--doc-type`, `--subtitle`, `--edition`, `--copyright`) are not
translated; pass them in the language of the document.

A notice is recognised by an English or a German keyword at the start of its
bold lead-in, whatever the document language: `note`, `tip`, `hint`,
`important`, `attention`, `warning`, `restriction`, `caution`, `danger`, and
`hinweis`, `anmerkung`, `tipp`, `wichtig`, `achtung`, `warnung`,
`einschränkung`, `vorsicht`, `gefahr`. A hand-written section named `Inhalt`
or `Inhaltsverzeichnis` is replaced by the generated contents in the same way
as `Contents`.

Text is not hyphenated in any language.

## Page sizes and print layout

`--page-size a4` or `--page-size letter` (default). The value sets the `@page`
size in the embedded stylesheet, the print dimensions of every figure and the
font step of wide code blocks. A PDF made by a browser from the HTML uses the
size the HTML was built with.

Page geometry: margins 0.9in top and bottom, 0.8in right, 1.75in left.
Chapter and section headings start 1.15in left of the text column. Running
header: current chapter. Footer: `--copyright` text and page number. Title page
and contents are on pages of their own (a contents list of up to ten entries
shares the page with the text).

### Title page

`--cover open` (default):

| Position | Content |
|---|---|
| Top left | `--doc-type` label, with `--brand` above it when given |
| Top right | `--logo` |
| Below | Title in the accent colour, 32pt, then the subtitle |
| Bottom left | `--edition` |
| Bottom right | `--doc-number` |

`--cover frame` is the earlier layout: the same elements as one block between
an accent-coloured bar and a black rule, title at 22pt, number and edition
directly under the subtitle.

The author is not printed on the title page. It is written to the HTML and PDF
metadata, and the `--copyright` text appears in the footer of the other pages.

An SVG logo is cropped to the bounding box of its shapes, so a mark that sits in
one corner of a larger canvas is shown at full size. White fills without stroke
(background plates) do not count. The box is computed for `rect`, `circle`,
`ellipse`, `line`, `polygon`, `polyline` and paths with absolute `M L C S Q T`
commands, under `translate()` transforms. For anything else (text, images,
other transforms) the file's own `viewBox` is used. Set `--logo-viewbox` to
choose the crop yourself.

### Code blocks

Code blocks print at 9pt. A block with a line that does not fit is set smaller,
in steps of 0.5pt down to `--code-min-size` (default 6.5pt), until no line
wraps. Columns of a block in the text column:

| Size | 9pt | 8.5pt | 8pt | 7.5pt | 7pt | 6.5pt |
|---|---|---|---|---|---|---|
| letter | 75 | 81 | 86 | 92 | 98 | 106 |
| a4 | 72 | 78 | 82 | 88 | 94 | 102 |

A block inside a list item, a parameter description, a quotation or a boxed
notice is narrower. The width such a container takes away is subtracted (three
columns at 9pt for one list level).

A line that does not fit at the minimum size is broken:

1. at the last blank that fits,
2. without a blank, after the last `/ , ; : & | = )` that fits,
3. else at the column limit.

Continuation lines are indented four columns beyond the indent of the line. A
block with broken lines prints at 8pt or smaller. The breaks exist in print
only (`<span class="ibm-wrap">`, hidden on screen), so text copied from the
HTML keeps the source lines.

With `--pdf` the blocks are checked against the page layout. If a block is
narrower than computed, all blocks are rebuilt for their measured width and the
document is laid out a second time. A block that still wraps is reported as
`warning: code block on page N wraps`.

## Batch conversion

`build-all.py` converts every `.md` file below each repository listed in its
`PROJECTS` table, once per page size, two documents in parallel by default.

```sh
build-all.py --repos ~/src --out ~/manuals
build-all.py --repos ~/src --out ~/manuals --sizes a4 --only fetchconfig
```

`--repos` is the directory that holds the checkouts. Output:

```
<out>/<project>/<size>/<path of the .md>.html
<out>/<project>/<size>/<path of the .md>.pdf
<out>/MANIFEST.txt
```

Title page for all documents: label `DOC_TYPE` (`Documentation`), accent colour
`ACCENT`, and `logo.svg` beside the script as logo when that file exists.

Per project the table sets version, copyright line, base URL and the README
subtitle. Commit, date and branch come from git. Document numbers are
`PREFIX-VERSION-NN`, README first. Licence texts (`LICENSE*`, `COPYING*`) get
the project name and version in the footer instead of the copyright line.
Links between documents stay inside the output tree (`--local-docs`).

`PATCHES` holds source corrections that are applied to a temporary copy before
converting. A correction whose text is no longer found is skipped.

Exit status: 0, or 1 if a document failed. Warnings from `md2ibm.py` are shown
per document and do not fail the build.

## Limits

- Input is Markdown. DITA and other XML sources are not read. Only the
  `<note type="...">` element is recognised inside Markdown.
- PDF output is produced by WeasyPrint. Printing the HTML from a browser works,
  but browsers do not implement running chapter headers (`string-set`), so the
  header stays empty there.
- Figures do not float. A figure that does not fit the rest of a page moves to
  the next page and leaves the space above it empty, unless it can be scaled
  down to fit (see [Diagrams](#diagrams-mermaid-to-image)).
- Notices, code blocks and tables of up to 12 rows are not split across pages.
  One that does not fit the rest of a page moves to the next page as a whole.
- Sequence and ER diagrams are not continued over several pages. They are
  scaled to one page.
- A railroad diagram from the syntax cache is scaled to the text column plus
  heading margin, and to one page when it is taller than a page. It is neither
  turned nor continued, so a very wide or very tall diagram prints small.
- A diagram is laid out by Chrome and printed by WeasyPrint. Different fonts
  for `Helvetica, Arial, sans-serif` on the two sides can make labels touch
  their boxes.
- Code block widths assume a monospaced font with Courier metrics (character
  advance 0.6 em). Without `--pdf` there is no layout check: a browser that
  prints with a wider monospaced font can still wrap lines.
- Headings are not numbered. There is no index and no list of figures.
- Remote images are linked, not embedded.
- Raw HTML blocks in the source are passed through unchanged and unchecked.
  Convert only documents you trust.
- Not tested on SLES, Windows and macOS.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `md2ibm: mmdc not found - mermaid blocks are kept as source` | mermaid-cli is not on `PATH`. Install it or pass `--mmdc` |
| `md2ibm: mermaid render failed` | Browser did not start or the diagram has a syntax error. Run the `mmdc` command from [Diagrams](#diagrams-mermaid-to-image) by hand. As root or in a container try `--chrome-no-sandbox` |
| `md2ibm: link target not found: #x` | A `#x` link has no matching heading in the source. Links that differ from a heading id only in punctuation are repaired silently |
| `cannot load library ...` from WeasyPrint | Pango libraries missing (Linux step 1) or not found (Windows: `WEASYPRINT_DLL_DIRECTORIES`) |
| Squares instead of characters in the PDF | No installed font has the character. Install a font that covers it |
| Diagram labels are cut or overlap their boxes | Chrome and WeasyPrint use different fonts. Install the fonts from step 5 and clear the cache directory |
| Old diagram after changing fonts, mermaid-cli or Mermaid | The cache is keyed by diagram source and configuration only. Delete the cache directory |

## License

Copyright (C) 2026 Rainer Tammer.

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. It is distributed in the hope that it will be useful, but **WITHOUT
ANY WARRANTY**; without even the implied warranty of MERCHANTABILITY or FITNESS
FOR A PARTICULAR PURPOSE. See <https://www.gnu.org/licenses/>.

Third-party software used at run time keeps its own licence: markdown-it-py
(MIT), mdit-py-plugins (MIT), PyYAML (MIT), WeasyPrint (BSD 3-Clause),
mermaid-cli and Mermaid (MIT), Puppeteer (Apache 2.0).

## Notices

**No affiliation.** md2ibm is an independent project. It is not affiliated
with, endorsed by or sponsored by International Business Machines Corporation
(IBM).

**Design.** The generated documents are loosely modelled on the page design of
IBM technical manuals of the early 2000s: outdented headings, ruled notices,
flat screen boxes, horizontal-rule tables. The stylesheet is written for this
project. It uses no IBM fonts, logos, templates or texts, and the output is
not an IBM publication. The name md2ibm and the `ibm-` prefix of the CSS
classes refer to that design only.

**Trademarks.** IBM is a trademark of International Business Machines
Corporation, registered in many jurisdictions worldwide. Linux, Windows, SUSE,
Python, Node.js, Mermaid, Chrome, GitHub and all other product and company
names in this documentation are trademarks or registered trademarks of their
respective owners. They are named to describe requirements and compatibility.
No affiliation or endorsement is implied.
