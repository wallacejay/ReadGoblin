"""Write the licenses of the installed Python packages to a text file (used by the release build).

Usage:
    python scripts/collect_licenses.py OUTPUT_FILE

Every installed distribution is listed with the license it declares (License-Expression, License or
its license classifiers) and its home page, followed by the text of the license files it ships.
Only the standard library is used.
"""

from __future__ import annotations

import importlib.metadata as md
import sys
from pathlib import Path

_LICENSE_NAMES = ("license", "licence", "copying", "notice", "authors")


def _declared_license(meta) -> str:
    expression = meta.get("License-Expression")
    if expression:
        return expression.strip()
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    text = (meta.get("License") or "").strip()
    first_line = text.splitlines()[0][:120] if text else ""
    parts = [p for p in (first_line, ", ".join(classifiers)) if p]
    return " | ".join(parts) or "not declared"


def _home_page(meta) -> str:
    if meta.get("Home-page"):
        return meta["Home-page"]
    for url in meta.get_all("Project-URL") or []:
        label, _, link = url.partition(",")
        if label.strip().lower() in ("homepage", "home", "repository", "source", "source code"):
            return link.strip()
    return ""


def _license_texts(dist) -> list[tuple[str, str]]:
    texts = []
    for file in dist.files or []:
        name = Path(str(file)).name.lower()
        if any(name.startswith(prefix) for prefix in _LICENSE_NAMES):
            try:
                texts.append((str(file), Path(dist.locate_file(file)).read_text(encoding="utf-8", errors="replace")))
            except OSError:
                continue
    return texts


def main(output: str) -> int:
    dists = sorted(md.distributions(), key=lambda d: (d.metadata["Name"] or "").lower())
    lines = [
        "Python packages installed in the build environment (the bundle contains a subset of them)",
        "=" * 60,
        "",
    ]
    for dist in dists:
        meta = dist.metadata
        lines.append(f"{meta['Name']} {meta['Version']}: {_declared_license(meta)}  {_home_page(meta)}".rstrip())
    lines += ["", "", "License texts shipped by the packages", "=" * 60]
    for dist in dists:
        for name, text in _license_texts(dist):
            lines += ["", f"----- {dist.metadata['Name']}: {name} -----", text.rstrip()]
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(dists)} packages to {output}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
