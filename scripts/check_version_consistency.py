#!/usr/bin/env python3
"""Fail if any product version file disagrees with app/version.py (P0-7)."""
import json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.version import __version__

def check() -> list[str]:
    errors = []
    pkg = json.loads((ROOT / "desktop/package.json").read_text())
    if pkg.get("version") != __version__:
        errors.append(f"desktop/package.json {pkg.get('version')} != {__version__}")
    tauri = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text())
    if tauri.get("version") != __version__:
        errors.append(f"tauri.conf.json {tauri.get('version')} != {__version__}")
    cargo = (ROOT / "desktop/src-tauri/Cargo.toml").read_text()
    m = re.search(r'^version = "([^"]+)"', cargo, re.M)
    if not m or m.group(1) != __version__:
        errors.append(f"Cargo.toml {m.group(1) if m else None} != {__version__}")
    return errors

if __name__ == "__main__":
    errs = check()
    print("\n".join(errs) if errs else f"version consistent: {__version__}")
    raise SystemExit(1 if errs else 0)
