#!/usr/bin/env python3
"""OpenContext Kit: deterministic, privacy-first context packs for AI coding agents."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

VERSION = "0.1.0"
DEFAULT_IGNORED_DIRS = {
    ".git", ".hg", ".svn", ".idea", ".vscode", "__pycache__", "node_modules",
    "dist", "build", "coverage", ".next", ".nuxt", ".venv", "venv",
    "vendor", "target", ".turbo", ".cache", ".pytest_cache",
}
TEXT_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java", ".kt", ".go",
    ".rs", ".c", ".h", ".cpp", ".hpp", ".cs", ".php", ".rb", ".swift", ".dart",
    ".sh", ".bash", ".zsh", ".ps1", ".sql", ".html", ".htm", ".css", ".scss",
    ".less", ".vue", ".svelte", ".astro", ".xml", ".yaml", ".yml", ".json",
    ".toml", ".ini", ".cfg", ".conf", ".md", ".mdx", ".txt", ".rst", ".csv",
    ".env.example", ".gitignore", ".dockerfile",
}
IMPORTANT_NAMES = {
    "readme.md": 100, "readme": 100, "pyproject.toml": 98, "package.json": 98,
    "cargo.toml": 98, "go.mod": 98, "requirements.txt": 96, "dockerfile": 94,
    "docker-compose.yml": 94, "compose.yml": 94, "main.py": 90, "index.html": 90,
}
SECRET_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.S), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"(?im)^(\s*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*)([^\s#]+)"), r"\1[REDACTED_SECRET]"),
]

@dataclass
class FileRecord:
    path: str
    language: str
    bytes: int
    lines: int
    tokens: int
    sha256: str
    selected: bool = False
    reason: str = ""

@dataclass
class Pack:
    root: str
    generated_by: str
    token_budget: int
    estimated_tokens: int
    redactions: int
    files: list[FileRecord]
    markdown: str

def parse_patterns(raw: str) -> list[str]:
    return [p.strip() for p in raw.split(",") if p.strip()]

def is_ignored(rel: str, name: str, patterns: Iterable[str], ignored_dirs: set[str]) -> bool:
    parts = rel.replace("\\", "/").split("/")
    if any(part in ignored_dirs for part in parts[:-1]):
        return True
    if name.startswith(".") and name not in {".gitignore", ".env.example"}:
        return True
    normalized = rel.replace("\\", "/")
    return any(fnmatch.fnmatch(normalized, pattern) or fnmatch.fnmatch(name, pattern) for pattern in patterns)

def language_for(path: Path) -> str:
    name = path.name.lower()
    if name in {"dockerfile", "makefile"}:
        return name
    return {
        ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
        ".tsx": "TypeScript", ".java": "Java", ".kt": "Kotlin", ".go": "Go",
        ".rs": "Rust", ".c": "C", ".h": "C/C++", ".cpp": "C++", ".hpp": "C++",
        ".cs": "C#", ".php": "PHP", ".rb": "Ruby", ".swift": "Swift", ".dart": "Dart",
        ".sh": "Shell", ".ps1": "PowerShell", ".sql": "SQL", ".html": "HTML",
        ".css": "CSS", ".scss": "SCSS", ".vue": "Vue", ".svelte": "Svelte",
        ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".toml": "TOML",
        ".md": "Markdown", ".mdx": "Markdown", ".txt": "Text", ".csv": "CSV",
    }.get(path.suffix.lower(), "Text")

def redact(text: str) -> tuple[str, int]:
    total = 0
    for pattern, replacement in SECRET_PATTERNS:
        text, count = pattern.subn(replacement, text)
        total += count
    return text, total

def iter_files(root: Path, patterns: list[str], include_hidden: bool) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root).as_posix()
        if not include_hidden and any(part.startswith(".") and part not in {".gitignore", ".env.example"} for part in rel.split("/")):
            continue
        if is_ignored(rel, path.name, patterns, DEFAULT_IGNORED_DIRS):
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS and path.name.lower() not in {"dockerfile", "makefile"}:
            continue
        yield path

def read_text(path: Path, max_bytes: int = 768_000) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if len(raw) > max_bytes or b"\x00" in raw[:8192]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")

def score_path(path: Path) -> tuple[int, str]:
    name = path.name.lower()
    importance = IMPORTANT_NAMES.get(name, 0)
    if path.suffix.lower() in {".md", ".mdx"}:
        importance += 12
    if any(part.lower() in {"src", "app", "lib", "server"} for part in path.parts):
        importance += 5
    if any(part.lower() in {"test", "tests", "__tests__"} for part in path.parts):
        importance -= 3
    return importance, path.as_posix().lower()

def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)

def make_tree(records: list[FileRecord]) -> str:
    lines = ["."]
    for record in records:
        depth = record.path.count("/") + 1
        lines.append(f"{'  ' * depth}+- {record.path}")
    return "\n".join(lines)

def make_markdown(root: Path, records: list[FileRecord], contents: dict[str, str], budget: int, redactions: int) -> str:
    selected = [r for r in records if r.selected]
    total_tokens = sum(r.tokens for r in selected)
    lines = [
        "# OpenContext Pack",
        "",
        f"> Generated by OpenContext Kit {VERSION}. Local-only, deterministic, and secret-aware.",
        "",
        "## Snapshot",
        "",
        f"- Root: {root.name}",
        f"- Files selected: {len(selected)} / {len(records)}",
        f"- Estimated tokens: {total_tokens:,} / {budget:,}",
        f"- Redactions: {redactions}",
        "",
        "## File tree",
        "",
        "~~~text",
        make_tree(selected) or "(no text files selected)",
        "~~~",
        "",
        "## Files",
        "",
    ]
    for record in selected:
        text = contents.get(record.path, "")
        lines.extend([
            f"### {record.path}",
            "",
            f"Language: {record.language} | {record.lines} lines | approx {record.tokens:,} tokens",
            "",
            f"~~~{record.language.lower()}",
            text.rstrip(),
            "~~~",
            "",
        ])
    return "\n".join(lines)

def build_pack(root: Path, budget: int = 12000, patterns: list[str] | None = None,
               include_hidden: bool = False, redact_secrets: bool = True) -> Pack:
    patterns = patterns or []
    candidates: list[tuple[FileRecord, str, int]] = []
    for path in iter_files(root, patterns, include_hidden):
        text = read_text(path)
        if text is None:
            continue
        count = 0
        if redact_secrets:
            text, count = redact(text)
        rel = path.relative_to(root).as_posix()
        record = FileRecord(
            path=rel,
            language=language_for(path),
            bytes=path.stat().st_size,
            lines=text.count("\n") + (1 if text else 0),
            tokens=estimate_tokens(text),
            sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        )
        candidates.append((record, text, count))
    candidates.sort(key=lambda item: (-score_path(Path(item[0].path))[0], item[0].path.lower()))
    selected_tokens = 0
    records: list[FileRecord] = []
    contents: dict[str, str] = {}
    total_redactions = 0
    for record, text, count in candidates:
        if selected_tokens + record.tokens <= budget or not records:
            record.selected = True
            record.reason = "within token budget"
            contents[record.path] = text
            selected_tokens += record.tokens
            total_redactions += count
        else:
            record.reason = "token budget"
        records.append(record)
    markdown = make_markdown(root, records, contents, budget, total_redactions)
    return Pack(str(root), f"OpenContext Kit {VERSION}", budget, selected_tokens, total_redactions, records, markdown)

def write_outputs(pack: Pack, out: Path, fmt: str) -> list[Path]:
    out.parent.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    payload = {
        "version": VERSION,
        "root": pack.root,
        "token_budget": pack.token_budget,
        "estimated_tokens": pack.estimated_tokens,
        "redactions": pack.redactions,
        "files": [asdict(f) for f in pack.files],
    }
    if fmt in {"md", "both"}:
        out.with_suffix(".md").write_text(pack.markdown, encoding="utf-8")
        written.append(out.with_suffix(".md"))
    if fmt in {"json", "both"}:
        out.with_suffix(".json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(out.with_suffix(".json"))
    return written

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a privacy-first context pack for AI coding agents.")
    parser.add_argument("root", nargs="?", default=".", help="project folder to scan")
    parser.add_argument("-o", "--out", default="context-pack", help="output path without extension")
    parser.add_argument("--max-tokens", type=int, default=12000, help="approximate token budget")
    parser.add_argument("--exclude", default="", help="comma-separated glob patterns to exclude")
    parser.add_argument("--include-hidden", action="store_true", help="include hidden files except ignored directories")
    parser.add_argument("--no-redact", action="store_true", help="disable secret redaction")
    parser.add_argument("--format", choices=["md", "json", "both"], default="both")
    parser.add_argument("--dry-run", action="store_true", help="print the plan without writing files")
    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        parser.error(f"folder not found: {root}")
    pack = build_pack(root, max(1, args.max_tokens), parse_patterns(args.exclude), args.include_hidden, not args.no_redact)
    selected = [f for f in pack.files if f.selected]
    print(f"OpenContext Kit {VERSION}")
    print(f"Root: {root}")
    print(f"Selected: {len(selected)} / {len(pack.files)} files")
    print(f"Estimated tokens: {pack.estimated_tokens:,} / {pack.token_budget:,}")
    print(f"Redactions: {pack.redactions}")
    if args.dry_run:
        for record in selected:
            print(f"  + {record.path} (~{record.tokens:,} tokens)")
        return 0
    written = write_outputs(pack, Path(args.out), args.format)
    for path in written:
        print(f"Wrote: {path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

