# OpenContext Kit

> Turn a project folder into a clean, privacy-first context pack for AI coding agents.

OpenContext Kit scans a local project, keeps the files that matter, estimates token cost, redacts common secrets, and exports a ready-to-paste context.md plus a machine-readable context.json.

It includes a zero-install browser interface and a dependency-free Python CLI. Your files stay on your device.

## Why this exists

AI coding tools are strongest when they receive the right context. Passing an entire repository is noisy, expensive, and risky. OpenContext Kit creates a small, deterministic view of the project that is easier to review and safer to share.

## Features

- Local-first. No server, no account, no upload.
- Smart defaults for .git, node_modules, build output, caches, virtual environments, and hidden files.
- Token budget control with deterministic selection.
- Secret redaction for common API keys, tokens, private keys, and credential assignments.
- File tree, language detection, SHA-256 fingerprints, line counts, and token estimates.
- Markdown context pack for ChatGPT, Claude, Codex, Cursor, and other agents.
- JSON manifest for scripts and CI pipelines.
- Browser drag-and-drop fallback when folder permissions are unavailable.
- Zero-dependency Python CLI for repeatable automation.
- GitHub Actions test workflow.

## Quick start

### Browser

Open index.html in Chrome or Edge, choose a project folder, set a token budget, and export a pack. The browser version uses the File System Access API when available and never uploads the selected files.

### Python CLI

    python contextforge.py ./your-project --max-tokens 16000 --out context-pack --format both

Or install it as a command:

    pipx install .
    opencontext ./your-project --max-tokens 16000 --out context-pack

Preview without writing files:

    python contextforge.py . --dry-run --max-tokens 8000

Exclude extra paths:

    python contextforge.py . --exclude "docs/archive/*,fixtures/*"

## Output

- context-pack.md contains the project snapshot, tree, and selected source files.
- context-pack.json contains metadata for automation and later review.

Every output records the token budget, selected files, estimated tokens, and redaction count.

## Security model

OpenContext Kit is deliberately conservative.

- Hidden files are skipped by default.
- Large files and binary files are skipped.
- Common secret patterns are replaced before output.
- No network calls are made by the CLI or browser app.
- Redaction is a guardrail, not a guarantee. Review the generated pack before sharing it.
- Use --no-redact only for a local, trusted workflow.

## Roadmap

- Git diff-aware context packs
- Pluggable ignore profiles for Python, Node, Rust, and monorepos
- Optional MCP transport
- Saved project presets
- A compact TUI for terminal workflows

## License

No license has been selected yet. Choose a license before accepting external contributions.

