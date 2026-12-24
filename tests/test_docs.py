"""Every local link in the documents leads somewhere, and the README reaches every document."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".venv", ".git", "build", "build_hw", ".agents", ".pytest_cache", "node_modules"}


def documents():
    return [p for p in ROOT.rglob("*.md") if not SKIP & set(p.relative_to(ROOT).parts)]


def anchors(path):
    out = set()
    for line in path.read_text().splitlines():
        if m := re.match(r"#{1,6} +(.*)", line):
            out.add(re.sub(r"[^\w\- ]", "", m.group(1).lower()).strip().replace(" ", "-"))
    return out


def links(path):
    text = re.sub(r"```.*?```", "", path.read_text(), flags=re.S)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if not re.match(r"[a-z]+:", target):
            name, _, anchor = target.partition("#")
            yield target, (path.parent / name).resolve() if name else path, anchor


def test_local_links_work():
    bad = [f"{p.relative_to(ROOT)}: {t}" for p in documents() for t, file, a in links(p)
           if not file.exists() or (a and file.suffix == ".md" and a not in anchors(file))]
    assert bad == []


def test_the_readme_reaches_every_document():
    seen, todo = set(), [ROOT / "README.md"]
    while todo:
        p = todo.pop()
        if p in seen or p.suffix != ".md" or not p.exists():
            continue
        seen.add(p)
        todo += [f for _, f, _ in links(p)]
    missing = {str(p.relative_to(ROOT)) for p in documents()} - {str(p.relative_to(ROOT)) for p in seen} - {"CLAUDE.md"}
    assert missing == set()
