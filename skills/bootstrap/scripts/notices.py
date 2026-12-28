"""The third-party notices a generated repo carries (#114).

Buildstrata keeps two notices files: `stack-packs/THIRD_PARTY_NOTICES.md` (paths relative to `stack-packs/`) and the
root `THIRD_PARTY_NOTICES.md` (paths relative to the repo root: the mise launcher, the files adapted from Superpowers).
Each `## ` section names one upstream project, lists the adapted files as "- `path`" bullets and holds the licence
text. A generated repo gets a `THIRD_PARTY_NOTICES.md` with only the sections whose files it received, each listing
those files under their generated paths. MIT and BSD-3-Clause ask for the notice to travel with copies; Apache-2.0
asks for a copy of the licence (ADR 0045).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FILE = "THIRD_PARTY_NOTICES.md"
SOURCES = ((Path("stack-packs") / FILE, "stack-packs/"), (Path(FILE), ""))
LISTED = re.compile(r"^- `([^`]+)`(.*)$")  # the rest of the line: a change note, such as " (changed: ...)"
# Apache-2.0 sections point at Buildstrata's own LICENSE; a generated repo gets the text itself (section 4(a)).
APACHE_LINK = re.compile(r"is in the\s+\[LICENSE\]\(\.\./LICENSE\) file of this repository and")

HEADER = """# Third-party notices

Buildstrata copied or adapted the files listed below from other projects when it generated this repository. Each
keeps the licence of its project, copied here; "changed" says what was altered. The other files in this repository did
not come from these projects.
"""


@dataclass
class Section:
    title: str
    text: str  # the section's body without its file list: the link, any note and the licence text
    order: int = 0
    paths: list[str] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)  # path -> its change note


def load(root: Path = ROOT) -> dict[str, Section]:
    """{source path relative to the Buildstrata root: its section}, from both notices files."""
    out: dict[str, Section] = {}
    order = 0
    for rel, prefix in SOURCES:
        path = root / rel
        if not path.is_file():
            continue
        # A section starts at a line beginning "## "; the licence texts are in ```text blocks and have none.
        for chunk in re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[1:]:
            title, _, body = chunk.partition("\n")
            lines, paths, notes = [], [], {}
            for line in body.splitlines():
                m = LISTED.match(line)
                if m:
                    paths.append(prefix + m.group(1))
                    notes[prefix + m.group(1)] = m.group(2).strip()
                else:
                    lines.append(line)
            text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
            if APACHE_LINK.search(text):
                licence = (root / "LICENSE").read_text(encoding="utf-8").strip()
                text = APACHE_LINK.sub("follows, and is also", text) + f"\n\n```text\n{licence}\n```"
            section = Section(title.strip(), text, order, paths, notes)
            order += 1
            for p in paths:
                out[p] = section
    return out


def render(sourced: dict[str, str], root: Path = ROOT) -> str | None:
    """The repo's notices file from {generated path: source path relative to the Buildstrata root}; None when none
    of its files came from another project."""
    sections = load(root)
    picked: dict[int, tuple[Section, list[str]]] = {}
    for generated, source in sorted(sourced.items()):
        section = sections.get(source)
        if section is not None:
            note = section.notes.get(source, "")
            picked.setdefault(section.order, (section, []))[1].append(f"`{generated}`" + (f" {note}" if note else ""))
    if not picked:
        return None
    parts = [HEADER]
    for _, (section, files) in sorted(picked.items()):
        listed = "\n".join(f"- {f}" for f in files)
        parts.append(f"## {section.title}\n\n{listed}\n\n{section.text}\n")
    return "\n".join(parts)
