"""
Build the public home page as a static website (for GitHub Pages).

    python build_site.py                 -> writes _site/
    GA_MEASUREMENT_ID=G-XXXXXXXXXX python build_site.py

Only the home page is published. The live dashboard, the API and the
hive data stay on the laptop. Needs only Jinja2, not the full app.
"""
import os
import re
import shutil
import sys

from jinja2 import Environment, FileSystemLoader

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(BASE_DIR, "app", "templates")
STATIC = os.path.join(BASE_DIR, "app", "static")
OUT = os.path.join(BASE_DIR, "_site")

# Files from app/static the home page uses
ASSETS = ["css/home.css", "js/home.js", "img/home"]


def main():
    ga_id = os.getenv("GA_MEASUREMENT_ID", "").strip()
    if ga_id and not re.fullmatch(r"G-[A-Z0-9]+", ga_id):
        sys.exit(f"GA_MEASUREMENT_ID should look like G-XXXXXXXXXX, got {ga_id!r}")

    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)

    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)
    html = env.get_template("home.html").render(static_site=True, ga_id=ga_id)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    for path in ASSETS:
        src = os.path.join(STATIC, path)
        dst = os.path.join(OUT, "static", path)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)

    # Tell GitHub Pages not to run Jekyll on the files
    open(os.path.join(OUT, ".nojekyll"), "w").close()

    print(f"Built {OUT} (Google Analytics: {ga_id or 'off'})")


if __name__ == "__main__":
    main()
