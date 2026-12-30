"""What the sites of the SciForge libraries share, as a Sphinx extension: the theme and its colours, the home page's
frame, the foot, the menu, the examples read from files and the tables read from BENCHMARKS.md.

A project's docs/site/conf.py puts SciForge's site/ on sys.path, names this extension and says what is its own:

    extensions = ["sciforge_site"]
    sciforge_package = "example-al"           # on PyPI
    sciforge_motto = "..."                    # the foot's last words

Its colours are in _static/signal.css, its icon in _static/favicon.svg, its home page in _templates/landing.html, which
extends landing-base.html. A value conf.py sets itself wins over the ones given here.
"""

import re
from pathlib import Path

from docutils import nodes
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from sphinx.util.docutils import SphinxDirective

from .family import LIBRARIES

_HERE = Path(__file__).resolve().parent
_EXTENSIONS = ("myst_parser", "breathe", "sphinx_design", "sphinx_copybutton", "sphinx.ext.autodoc", "sphinx.ext.napoleon")


def project_version(root):
    """The version of `root`'s pyproject.toml, its single source (make version-check)."""
    found = re.search(r'(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"', (Path(root) / "pyproject.toml").read_text(encoding="utf-8"))
    if found is None:
        raise RuntimeError(f'{root}/pyproject.toml has no top-level version = "X.Y.Z"')
    return found.group(1)


def bench_table(root, title):
    """The table of BENCHMARKS.md that `title` names: its caption, its header and its rows.

    Under a paragraph that opens with **title**, the paragraph is the caption and the table must come next, after blank
    lines only. Under the heading `title` (## …), the caption is empty and the table is the first one before the next
    heading. A table is its lines that open with |, up to the first that does not, or the end of the file."""
    lines = (Path(root) / "BENCHMARKS.md").read_text(encoding="utf-8").splitlines()
    heading = title.startswith("#")
    opens = (lambda line: line.rstrip() == title) if heading else (lambda line: line.rstrip() == f"**{title}**" or line.startswith(f"**{title}** "))
    start = next((n for n, line in enumerate(lines) if opens(line)), None)
    caption, rows = [], []
    if start is not None:
        n = start + 1
        if not heading:
            caption = [lines[start][len(title) + 4:]]
            while n < len(lines) and lines[n].strip() and not lines[n].startswith("|"):
                caption.append(lines[n])
                n += 1
            while n < len(lines) and not lines[n].strip():
                n += 1
        else:
            while n < len(lines) and not lines[n].startswith(("|", "#")):
                n += 1
        while n < len(lines) and lines[n].startswith("|"):
            rows.append(lines[n])
            n += 1
    if len(rows) < 2:
        raise RuntimeError(f"BENCHMARKS.md has no table under {title}")
    cells = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in rows]
    return " ".join(" ".join(caption).split()), cells[0], cells[2:]


STATES = ("true", "false", "decision", "pending", "pruned")


def snippet(directory, title, name, hue=None, states=False):
    """One of the home page's examples: the file `name`, highlighted, the lines a reader copies, and what it prints when
    a file of the same stem in .out says so. The gate runs these files. With `states`, an output True or False is marked as
    the state it is, for a site in several colours."""
    path = Path(directory) / name
    text = path.read_text(encoding="utf-8")
    session = path.suffix == ".pycon"
    language = {".pycon": "pycon", ".cpp": "cpp", ".py": "python"}[path.suffix]
    shown = {"title": title, "hue": hue, "html": highlight(text, get_lexer_by_name(language), HtmlFormatter(cssclass="highlight")),
             "code": "".join(line[4:] + "\n" for line in text.splitlines() if line.startswith((">>> ", "... "))) if session else text}
    if states:  # an answer that is True or False says so by its sign too
        shown["html"] = re.sub(r'<span class="go">(True|False)</span>',
                               lambda m: f'<span class="go"><span class="state state-{m[1].lower()}">{m[1]}</span></span>', shown["html"])
    printed = path.with_suffix(".out")
    if printed.is_file():
        shown["output"] = printed.read_text(encoding="utf-8")
    return shown


def _state_role(state):
    def role(name, rawtext, text, lineno, inliner, options=None, content=None):
        return [nodes.inline(rawtext, text, classes=["state", f"state-{state}"])], []
    return role


class BenchTable(SphinxDirective):
    """``{bench-table} TITLE``: that table of BENCHMARKS.md, as bench_table finds it, under its caption."""

    required_arguments = 1
    final_argument_whitespace = True

    def run(self):
        root = Path(self.env.app.srcdir).parent.parent
        self.env.note_dependency(str(root / "BENCHMARKS.md"))
        caption, header, rows = bench_table(root, self.arguments[0])
        table = nodes.table(classes=["bench"])
        group = nodes.tgroup(cols=len(header))
        table += group
        group += [nodes.colspec(colwidth=1) for _ in header]

        def line(cells):
            row = nodes.row()
            for cell in cells:
                faster = "**" in cell
                text = nodes.paragraph("", "", (nodes.strong if faster else nodes.inline)("", cell.replace("**", "")))
                row += nodes.entry("", text)
            return row
        group += nodes.thead("", line(header))
        group += nodes.tbody("", *(line(cells) for cells in rows))
        said = [nodes.paragraph("", f"{self.arguments[0]} {caption[:-1] if caption.endswith(':') else caption}.")] if caption else []
        return [*said, table]


def _defaults(app, config):
    """The family's settings, where conf.py says nothing."""
    own = config._raw_config
    repository = f"https://github.com/RECHE23/{config.sciforge_repository or config.project}"
    name = re.sub(r"AL$", "<span>AL</span>", config.project)

    def give(key, value):
        if key not in own:
            config[key] = value
    config.templates_path = [*config.templates_path, str(_HERE / "templates")]
    config.html_static_path = [str(_HERE / "static"), *config.html_static_path]  # a project's file replaces one of the same name
    config.html_css_files = ["base.css", "signal.css", "family.css", "inner.css", *(["rich.css"] if config.sciforge_palette else []), *config.html_css_files]
    give("root_doc", "contents")  # the home page is index.html, a template: Sphinx's root document is another
    give("html_additional_pages", {"index": "landing.html"})
    give("source_suffix", {".rst": "restructuredtext", ".md": "markdown"})
    give("exclude_patterns", ["_build", "Thumbs.db", ".DS_Store"])
    give("myst_enable_extensions", ["colon_fence", "deflist", "dollarmath"])
    give("myst_heading_anchors", 3)
    give("napoleon_google_docstring", True)
    give("napoleon_numpy_docstring", False)
    give("autodoc_member_order", "bysource")
    give("author", "René Chenard")
    give("html_theme", "pydata_sphinx_theme")
    give("html_title", f"{config.project} {config.version}")
    give("html_baseurl", f"https://reche23.github.io/{config.sciforge_repository or config.project}/")
    give("html_favicon", "_static/favicon.svg")
    give("html_copy_source", False)
    give("html_show_sourcelink", False)
    give("html_theme_options", {
        "github_url": repository,
        "logo": {"text": name, "alt_text": config.project},
        "navbar_align": "left",
        "show_toc_level": 2,
        "navigation_with_keys": False,
        "footer_start": ["footer-family"],
        "footer_end": [],
    })


def _context(app, pagename, templatename, context, doctree):
    """What the frame and the foot read. The theme's links to the root document lead to the home page, for contents.html
    is no page of the site."""
    pathto, config, root = context["pathto"], app.config, app.config.root_doc

    def to_home(name, *args, **kwargs):
        return pathto("index" if name == root else name, *args, **kwargs)
    here = config.sciforge_repository or config.project
    context.update(
        pathto=to_home, theme_logo_link=pathto("index.html", 1), site=config.html_baseurl,
        repository=f"https://github.com/RECHE23/{here}", package=config.sciforge_package, motto=config.sciforge_motto,
        named=re.sub(r"AL$", "<span>AL</span>", config.project), has_page=app.env.found_docs.__contains__,
        has_card=any((Path(app.srcdir) / place / "card.png").is_file() for place in config.html_static_path),
        libraries=[{"name": name, "what": what, "here": repository == here,
                    "url": f"https://reche23.github.io/{repository}/" if site else None, "colour": colour}
                   for repository, name, what, site, colour in LIBRARIES],
        palette=config.sciforge_palette,
        landing_nav=re.findall(r"^(\S.*?) <(\S+)>$", Path(app.env.doc2path(root)).read_text(encoding="utf-8"), re.M))
    hue = config.sciforge_page_hues.get(pagename)
    if hue:
        context["metatags"] = context.get("metatags", "") + (
            f"\n<style>html:root[data-theme][lang] {{ --go: var(--c{hue}); --go-soft: color-mix(in oklab, var(--f{hue}) 50%, var(--sheet)); }}</style>")
    if (context.get("prev") or {}).get("link", "").endswith(f"{root}.html"):
        context["prev"] = None


def _root_goes_home(app, exception):
    """The root document's page, which the search may answer with, sends to the home page."""
    if exception is None and app.builder.format == "html":
        (Path(app.outdir) / f"{app.config.root_doc}.html").write_text(
            f'<!doctype html><html lang="en"><title>{app.config.project}</title><meta http-equiv="refresh" content="0; url=index.html">'
            '<a href="index.html">The home page</a></html>\n', encoding="utf-8")


def setup(app):
    for extension in _EXTENSIONS:
        app.setup_extension(extension)
    app.add_config_value("sciforge_repository", None, "html", [str, type(None)])  # the repository's name, when not the project's
    app.add_config_value("sciforge_package", "", "html", [str])
    app.add_config_value("sciforge_motto", "", "html", [str])
    app.add_config_value("sciforge_palette", False, "html", [bool])  # several colours: rich.css, and the names it reads in signal.css
    app.add_config_value("sciforge_page_hues", {}, "html", [dict])  # a page's name -> the pair of the palette it takes, 1 to 6
    for state in STATES:  # {state-true}`satisfiable`
        app.add_role(f"state-{state}", _state_role(state))
    app.add_directive("bench-table", BenchTable)
    app.connect("config-inited", _defaults, priority=1)
    app.connect("html-page-context", _context, priority=400)  # before a project's own handler, which reads or changes it
    app.connect("build-finished", _root_goes_home)
    return {"version": "1", "parallel_read_safe": True, "parallel_write_safe": True}
