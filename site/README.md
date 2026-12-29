# The sites of the libraries

What the documentation sites of the SciForge libraries share: one Sphinx extension, `sciforge_site`, over `pydata-sphinx-theme`. A project
builds with it from the sibling checkout, at the version it pins, as it does with `make/quality.mk`; nothing is copied into the project.

| Here, for all | In the project's `docs/site/` |
| --- | --- |
| The faces (Spline Sans, Spline Sans Mono), the red pencil, the names of the colours: `static/base.css` | Its colours under those names, light and dark: `_static/signal.css` |
| The inner pages over the theme: `static/inner.css` | `_static/favicon.svg`, and `_static/card.png` (1200 × 630) for a shared link |
| The home page's frame, header, menu, light and dark: `templates/landing-base.html`, `static/landing.css`, `static/landing.js` | The home page's words and order: `_templates/landing.html` |
| The parts of a home page: the box a command is copied from, the examples under tabs, the bars: `templates/landing-parts.html` | Its demonstration: a sheet and a script of its own, `sheets` and `scripts` in `landing.html` |
| The foot, with the libraries of `family.py`: `templates/footer-family.html` | The foot's last words: `sciforge_motto` in `conf.py` |
| Tables and examples read from files: `{bench-table}`, `bench_table`, `snippet` | `BENCHMARKS.md`, `snippets/`, the guides, the reference |

## Several colours

A site in one signal needs the first names of `signal.css` alone. One in several says `sciforge_palette = True` in `conf.py`, which adds
`static/rich.css`, and its `signal.css` also gives, light and dark:

| Names | For |
| --- | --- |
| `--stage`, `--on-stage`, `--on-stage-soft`, `--stage-title`, `--stage-mark`, `--stage-go`, `--on-stage-go`, `--stage-line` | The header of every page and the home page's first screen, and what is laid on them |
| `--wash` | One section in two of the home page |
| `--c1` to `--c6` | The project's six subjects: words, bars, the code |
| `--f1` to `--f6` | The same six, for fields behind the ink |
| `--state-true`, `--state-false`, `--state-decision`, `--state-pending`, `--state-pruned` | What an answer is: satisfied, in conflict, chosen, not settled or deduced, set aside. For marks and solid fields |
| The same with `-ink` and `-field`; `--on-state`; `--state-pending-strong` | The state as a word, the pale field behind it, the sign on the solid one, the brightest of a scale |
| `--foot`, `--on-foot`, `--on-foot-soft`, `--foot-line` | The foot of every page |

A tile, a bar, an example takes a pair by its number (`hue`), and so does a page (`sciforge_page_hues`): one subject keeps one colour
everywhere. A subject's colour never says a state, and a state never goes by its colour alone: green and crimson of like lightness are one to
many readers, so each carries a sign, a border or its name (`.state`, the roles `state-true` to `state-pruned`). Words hold a contrast of 4.5 on every field they meet, and the ink 7 on paper.

## In a project

`docs/site/conf.py`, whole but for the breathe project and the home page's own figures:

```python
import os, sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent
_SCIFORGE = Path(os.environ.get("SCIFORGE", _ROOT.parent / "sciforge"))
sys.path[:0] = [str(_ROOT / "python"), str(_SCIFORGE / "site")]

from sciforge_site import project_version

project = "ExampleAL"
version = release = project_version(_ROOT)
extensions = ["sciforge_site"]
sciforge_package = "example-al"   # on PyPI
sciforge_motto = "the foot's last words"
templates_path = ["_templates"]
html_static_path = ["_static"]
```

`landing.html` extends `landing-base.html`, sets `title`, `summary`, `card_title`, `card_text`, `sheets` and `scripts`, and fills the block
`main`. The menu is the table of `contents.md`, for the home page and the inner ones alike.

A value that `conf.py` sets wins over the extension's, and a file of the project's `_static` replaces the one of the same name here.

`site/requirements.txt` holds the toolchain this is tested with, by `make site-selftest`: it builds `examples/site_consumer`, a whole site of
two pages, once in one signal and once in several colours, every warning fatal.

## Rules

- A figure on a page is read from the repository or computed by the library when the site is built. An example is a file that the gate runs.
- A demonstration shows what the library alone answers, works without a script in its first state, and says what is computed where.
- The red pencil is for what is wrong, on every site, and for nothing else.
