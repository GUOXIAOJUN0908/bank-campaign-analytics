"""Assemble the GitHub Pages site in _site/: the drills page as index.html, plus data.json.

    python3 build_drills.py && python3 scripts/make_site.py
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
HEAD = """<!doctype html>
<html lang="zh-Hans">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Ten campaign-analytics SQL drills that run in the browser on a fictional bank dataset.">
"""

page = (ROOT / "drills" / "campaign-sql-drills.html").read_text(encoding="utf-8")
SITE.mkdir(exist_ok=True)
(SITE / "index.html").write_text(HEAD + page.rstrip() + "\n</html>\n", encoding="utf-8")
shutil.copy(ROOT / "drills" / "data.json", SITE / "data.json")
(SITE / ".nojekyll").write_text("")
print(f"site ready in {SITE}: index.html, data.json")
