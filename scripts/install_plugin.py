#!/usr/bin/env python3
"""
Reusable Plugin Packager & Installer for Antigravity Voice Sentinel.

Copies `plugin/` metadata, skills, rules, hooks, MCP servers, and bundled `src/`
modules into Antigravity's global plugins directory (~/.gemini/config/plugins/antigravity-voice-sentinel)
with normalized Unix LF line endings and optionally validates via `agy plugin validate --strict`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

# ==============================================================================
# Centrally Defined Constants
# ==============================================================================

PLUGIN_DIR_NAME: Final[str] = "antigravity-voice-sentinel"
TEXT_EXTENSIONS: Final[frozenset[str]] = frozenset({
    ".py", ".ts", ".js", ".json", ".md", ".svg", ".sh", ".yml", ".yaml", ".toml"
})
REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
DEFAULT_INSTALL_ROOT: Final[Path] = Path.home() / ".gemini" / "config" / "plugins"


def normalize_tree_lf(target_dir: Path) -> int:
    """Normalizes all text files under target_dir to pure Unix LF line endings."""
    count = 0
    for path in target_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in TEXT_EXTENSIONS:
            raw = path.read_bytes()
            clean = raw.replace(b"\r\n", b"\n")
            if clean != raw:
                path.write_bytes(clean)
            count += 1
    return count


def _sync_tree(src: Path, dst: Path) -> None:
    """Synchronizes src into dst idempotently without removing locked root handles on Windows."""
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        dirs_exist_ok=True,
    )


def install_plugin(target_parent: Path = DEFAULT_INSTALL_ROOT, run_validate: bool = True) -> Path:
    """Installs or updates a clean, self-contained Voice Sentinel plugin bundle."""
    plugin_src = REPO_ROOT / "plugin"
    python_src = REPO_ROOT / "src"
    if not (plugin_src / "plugin.json").is_file():
        raise FileNotFoundError(f"Missing plugin manifest under {plugin_src}")
    if not python_src.is_dir():
        raise FileNotFoundError(f"Missing Python modules under {python_src}")

    target_dir = target_parent / PLUGIN_DIR_NAME
    target_dir.mkdir(parents=True, exist_ok=True)

    _sync_tree(plugin_src, target_dir)
    _sync_tree(python_src, target_dir / "src")

    normalized_count = normalize_tree_lf(target_dir)
    print(f"[OK] Installed {PLUGIN_DIR_NAME} -> {target_dir} ({normalized_count} files LF-clean)")

    if run_validate:
        agy_bin = shutil.which("agy")
        if agy_bin:
            proc = subprocess.run(
                [agy_bin, "plugin", "validate", str(target_dir), "--strict", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            print(f"[VALIDATE] exit={proc.returncode} {proc.stdout.strip() or proc.stderr.strip()}")
            if proc.returncode != 0:
                raise RuntimeError(f"Plugin strict validation failed: {proc.stderr or proc.stdout}")
        else:
            print("[WARN] 'agy' CLI not found on PATH; skipped CLI validation.")

    return target_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Antigravity Voice Sentinel plugin")
    parser.add_argument(
        "--target-parent",
        type=Path,
        default=DEFAULT_INSTALL_ROOT,
        help="Parent plugins directory (default: ~/.gemini/config/plugins)",
    )
    parser.add_argument("--no-validate", action="store_true", help="Skip `agy plugin validate --strict`")
    args = parser.parse_args()

    install_plugin(target_parent=args.target_parent, run_validate=not args.no_validate)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
