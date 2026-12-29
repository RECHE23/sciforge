"""The site make site-selftest builds: every part of sciforge_site, in one signal, or in several colours under SITE_PALETTE=1."""
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent.parent
sys.path.insert(0, str(_ROOT.parent.parent / "site"))

from sciforge_site import bench_table, project_version, snippet  # noqa: E402

project = "ExampleAL"
copyright = "2026, René Chenard"
version = release = project_version(_ROOT)
extensions = ["sciforge_site"]
sciforge_package = "example-al"
sciforge_motto = "the foot's last words"
sciforge_palette = os.environ.get("SITE_PALETTE") == "1"
sciforge_page_hues = {"guide/index": 2} if sciforge_palette else {}
templates_path = ["_templates"]
html_static_path = ["_static"]


def _landing_context(app, pagename, templatename, context, doctree):
    if pagename != "index":
        return
    _, _, rows = bench_table(_ROOT, "One machine")
    hues = (1, 2) if sciforge_palette else (None, None)
    context.update(
        snippets=[snippet(_HERE / "snippets", "Python", "first.pycon", hue=hues[0], states=sciforge_palette),
                  snippet(_HERE / "snippets", "C++", "first.cpp", hue=hues[1])],
        figure={"name": "One machine", "detail": "4 cores",
                "rows": [{"name": name, "ratio": float(time.strip("*×")), "hue": hue} for hue, (name, time) in zip(hues, rows)]},
        subjects=[{"take": "example", "page": "guide/index", "what": "What it holds", "known": "If you know another", "hue": 1}])


def setup(app):
    app.connect("html-page-context", _landing_context)
