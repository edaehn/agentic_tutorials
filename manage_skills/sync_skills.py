#!/usr/bin/env python3
"""Install Claude skills locally, or package them as one plugin.

A source folder may hold skills in two shapes:

* ``<folder>/SKILL.md``, at any depth, with its scripts and references;
* a loose ``.md`` file at the top level with ``name`` and ``description``
  in its front matter. Claude Code would ignore it in ~/.claude/skills.

Both are written out as ``<name>/SKILL.md``. Python 3.10+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

DEFAULT_DEST = Path.home() / ".claude" / "skills"
MANIFEST = ".sync_skills.json"  # records what this script created
SKIP_DIRS = {".git", ".github", ".claude", "__pycache__", "node_modules", ".venv"}
SKIP_FILES = {".DS_Store", ".env"}
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
HOME_PATH_RE = re.compile(r"(/Users/|/home/|[A-Za-z]:\\Users\\)[\w.-]+")


def read_front_matter(path: Path) -> dict[str, str]:
    """Return the top-level front matter keys (a small subset of YAML)."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    keys: dict[str, str] = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = re.match(r"([A-Za-z0-9_-]+):\s*(.*)", line)
        if match:
            key, value = match.group(1), match.group(2).strip()
            if value in {">", "|", ">-", "|-"}:
                value = ""  # the text follows on indented lines
            keys[key] = value.strip("\"'")
        elif key and line.startswith((" ", "\t")):
            keys[key] = f"{keys[key]} {line.strip()}".strip()
    return keys


def skill_files(folder: Path) -> dict[str, Path]:
    """Map each file's path inside the skill to its source file."""
    files = {}
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for filename in sorted(set(filenames) - SKIP_FILES):
            path = Path(dirpath) / filename
            files[path.relative_to(folder).as_posix()] = path
    return files


def discover(source: Path, skip: Path | None) -> tuple[dict, list[str]]:
    """Find and check skills. Returns ({name: files}, problems)."""
    candidates = []  # (markdown file, files to copy)
    for dirpath, dirnames, filenames in os.walk(source):
        here = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames if d not in SKIP_DIRS and here / d != skip
        )
        if "SKILL.md" in filenames:
            candidates.append((here / "SKILL.md", skill_files(here)))
            dirnames.clear()  # anything deeper belongs to this skill
        elif here == source:
            for filename in sorted(filenames):
                path = here / filename
                if path.suffix == ".md" and "name" in read_front_matter(path):
                    candidates.append((path, {"SKILL.md": path}))

    skills: dict[str, dict[str, Path]] = {}
    problems: list[str] = []
    for markdown, files in candidates:
        label = markdown.relative_to(source)
        front = read_front_matter(markdown)
        name = front.get("name", "")
        description = front.get("description", "")
        if not NAME_RE.fullmatch(name):
            problems.append(f"{label}: 'name' needs 1-64 of a-z, 0-9 or '-'")
        elif not 0 < len(description) <= 1024:
            problems.append(f"{label}: 'description' needs 1-1024 characters")
        elif name in skills:
            problems.append(f"{label}: another skill is already called {name!r}")
        else:
            skills[name] = files
            text = markdown.read_text(encoding="utf-8-sig")
            if match := HOME_PATH_RE.search(text):
                print(f"warning: {label} has a machine-specific path: {match[0]}")
    return skills, problems


def copy_skill(files: dict[str, Path], target: Path) -> None:
    for relative, source in files.items():
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def installed_names(dest: Path) -> set[str]:
    path = dest / MANIFEST
    return set(json.loads(path.read_text())) if path.exists() else set()


def save_names(dest: Path, names: set[str]) -> None:
    (dest / MANIFEST).write_text(json.dumps(sorted(names), indent=2) + "\n")


def install(skills: dict, dest: Path, dry_run: bool) -> None:
    """Copy skills to dest, never overwriting a folder this script did not make."""
    ours = installed_names(dest)
    for name, files in skills.items():
        target = dest / name
        if target.exists() and name not in ours:
            print(f"skip {name}: {target} exists and is not mine")
            continue
        print(f"{'would install' if dry_run else 'install'} {name}")
        if not dry_run:
            if target.exists():
                shutil.rmtree(target)
            copy_skill(files, target)
            ours.add(name)
            save_names(dest, ours)


def remove_local(dest: Path, dry_run: bool) -> None:
    """Remove installed copies, for when a plugin replaces them."""
    for name in sorted(installed_names(dest)):
        print(f"{'would remove' if dry_run else 'remove'} {dest / name}")
        if not dry_run and (dest / name).exists():
            shutil.rmtree(dest / name)
    if not dry_run and (dest / MANIFEST).exists():
        save_names(dest, set())


def build_plugin(skills: dict, plugin_dir: Path, name: str, version: str) -> None:
    """Write plugin.json and a fresh skills/ folder."""
    marker = plugin_dir / MANIFEST
    skills_dir = plugin_dir / "skills"
    if skills_dir.exists() and not marker.exists():
        sys.exit(f"{skills_dir} was not built by this script; choose another folder")
    if skills_dir.exists():
        shutil.rmtree(skills_dir)
    (plugin_dir / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    marker.write_text("[]\n")
    for skill_name, files in skills.items():
        copy_skill(files, skills_dir / skill_name)
    manifest = {
        "name": name,
        "version": version,
        "description": f"A bundle of {len(skills)} personal skills",
        "author": {"name": os.environ.get("USER", "unknown")},
    }
    path = plugin_dir / ".claude-plugin" / "plugin.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"built {name} {version} in {plugin_dir} (skills: {len(skills)})")


def zip_plugin(plugin_dir: Path, archive: Path, name: str) -> None:
    """Zip the built plugin, with one top-level folder, for uploading."""
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        parts = [plugin_dir / ".claude-plugin", plugin_dir / "skills"]
        for part in parts:
            for path in sorted(p for p in part.rglob("*") if p.is_file()):
                zf.write(path, f"{name}/{path.relative_to(plugin_dir).as_posix()}")
    print(f"wrote {archive}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="folder holding your skills")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST,
                        help="local skills folder (default: ~/.claude/skills)")
    parser.add_argument("--plugin", type=Path, metavar="DIR",
                        help="build a plugin in DIR instead of installing")
    parser.add_argument("--name", default="my-skills", help="plugin name")
    parser.add_argument("--version", default="1.0.0",
                        help="plugin version; raise it when you publish changes")
    parser.add_argument("--zip", type=Path, metavar="FILE",
                        help="with --plugin: also zip it for uploading")
    parser.add_argument("--remove-local", action="store_true",
                        help="remove the copies this script installed")
    parser.add_argument("--dry-run", action="store_true",
                        help="show the plan, write nothing")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    dest = args.dest.expanduser().resolve()
    plugin_dir = args.plugin.expanduser().resolve() if args.plugin else None

    if args.zip and not plugin_dir:
        parser.error("--zip needs --plugin")
    if args.remove_local:
        remove_local(dest, args.dry_run)
        return 0
    if not source.is_dir():
        parser.error(f"not a folder: {source}")
    if plugin_dir and (plugin_dir == source or plugin_dir in source.parents):
        parser.error("the plugin folder must not contain the source")
    if not plugin_dir and (dest == source or dest in source.parents
                           or source in dest.parents):
        parser.error("source and destination must not overlap")

    skills, problems = discover(source, plugin_dir)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if problems or not skills:
        print("nothing written", file=sys.stderr)
        return 1

    if not plugin_dir:
        if not args.dry_run:
            dest.mkdir(parents=True, exist_ok=True)
        install(skills, dest, args.dry_run)
    elif args.dry_run:
        print(f"would build {args.name} in {plugin_dir}: {', '.join(skills)}")
    else:
        build_plugin(skills, plugin_dir, args.name, args.version)
        if args.zip:
            zip_plugin(plugin_dir, args.zip.expanduser().resolve(), args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
