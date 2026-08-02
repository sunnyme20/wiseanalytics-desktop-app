#!/usr/bin/env python3
"""
Wise Analytics build / release orchestrator.

Single source of truth:  app.config.json  (edit this, everything follows).

Usage:
  python3 scripts/build.py info                          Show effective config
  python3 scripts/build.py build  --os <linux|windows|mac> [--env <dev|prod>]
  python3 scripts/build.py package --os <linux|windows|mac>
  python3 scripts/build.py release --os <linux|windows|mac>

--env is optional; it defaults to "environment" in app.config.json.
For development builds pass --env development (local FastAPI at 127.0.0.1:8000).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "app.config.json"
WAILS_JSON = ROOT / "wails.json"
FRONTEND_ENV = ROOT / "frontend" / ".env"
BACKEND_CONFIG_DIR = ROOT / "backend" / "internal" / "config"
BIN_DIR = ROOT / "build" / "bin"
PACKAGE_DIR = ROOT / "build" / "deb"
RELEASE_DIR = ROOT / "build" / "release"

APP_ID = "WiseAnalytics"
COMMAND_NAME = "wiseanalytics"  # name used for /usr/bin symlink + .desktop Exec
ICON_SRC = ROOT / "frontend" / "src" / "assets" / "wa_logo.png"


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")


def api_base_url(cfg: dict) -> str:
    api = cfg["api"]
    return f"{api['protocol']}://{api['domain']}"


def binary_name(cfg: dict) -> str:
    return cfg["output"]["binaryName"]


def app_version(cfg: dict) -> str:
    return cfg["app"]["version"]


# ---------------------------------------------------------------------------
# Sync step: propagate the central config into wails.json / frontend / backend
# ---------------------------------------------------------------------------

def sync_wails_json(cfg: dict) -> None:
    """Keep wails.json outputfilename in sync with the central config."""
    with open(WAILS_JSON, encoding="utf-8") as f:
        wails = json.load(f)
    wails["outputfilename"] = binary_name(cfg)
    with open(WAILS_JSON, "w", encoding="utf-8") as f:
        json.dump(wails, f, indent=2)
        f.write("\n")
    print(f"[sync] wails.json outputfilename = {binary_name(cfg)}")


def write_frontend_env(cfg: dict) -> None:
    """Generate frontend/.env so the React app reads version/env/api from here."""
    api = cfg["api"]
    lines = [
        f"VITE_APP_ENV={cfg['environment']}",
        f"VITE_APP_VERSION={app_version(cfg)}",
        f"VITE_API_PROTOCOL={api['protocol']}",
        f"VITE_API_DOMAIN={api['domain']}",
        "",
    ]
    FRONTEND_ENV.write_text("\n".join(lines), encoding="utf-8")
    print(f"[sync] wrote {FRONTEND_ENV.relative_to(ROOT)}")


def backend_config_for(env: str, cfg: dict) -> dict:
    """Build the backend config JSON for a given environment."""
    prod = env == "production"
    # Development always targets the local FastAPI server.
    base_url = api_base_url(cfg) if prod else "http://127.0.0.1:8000"
    logging = {
        "level": "info" if prod else "debug",
        "format": "json" if prod else "text",
        "output": "file" if prod else "stdout",
        "filePath": "logs/app.log",
        "maxSizeMB": 100,
        "maxBackups": 3,
        "maxAgeDays": 30,
        "compress": True,
        "addSource": not prod,
    }
    return {
        "server": {"host": "0.0.0.0" if prod else "localhost", "port": "8080"},
        "logging": logging,
        "app": {
            "name": cfg["app"]["id"],
            "version": app_version(cfg),
            "environment": env,
            "release": "",
        },
        "auth": {"externalApiBaseUrl": base_url},
        "database": {"path": "data/wiseanlytics.db"},
    }


def write_backend_configs(cfg: dict) -> None:
    """Generate config.development.json + config.production.json from app.config.json."""
    for env in ("development", "production"):
        target = BACKEND_CONFIG_DIR / f"config.{env}.json"
        data = backend_config_for(env, cfg)
        # Preserve any user-customised logging settings already on disk.
        if target.exists():
            try:
                existing = json.loads(target.read_text(encoding="utf-8"))
                if "logging" in existing:
                    data["logging"] = existing["logging"]
            except json.JSONDecodeError:
                pass
        target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"[sync] wrote {target.relative_to(ROOT)}")


def sync_all(cfg: dict) -> None:
    sync_wails_json(cfg)
    write_frontend_env(cfg)
    write_backend_configs(cfg)


# ---------------------------------------------------------------------------
# Build step
# ---------------------------------------------------------------------------

def wails_build(target_os: str, env: str, cfg: dict) -> None:
    platform = {
        "linux": "linux/amd64",
        "windows": "windows/amd64",
        "mac": "darwin/universal",
    }[target_os]

    ldflags = f"-X github.com/sunnyme20/wiseanlytics/internal/config.DefaultEnvironment={env}"

    cmd = ["wails", "build", "-platform", platform, "-ldflags", ldflags]
    if target_os == "linux":
        cmd.append("-tags")
        cmd.append("webkit2_41")
    if target_os == "windows":
        cmd += ["-webview2", "embed"]

    env_vars = dict(os.environ)
    env_vars["APP_ENVIRONMENT"] = env

    print(f"[build] {target_os}: {cmd}")
    subprocess.run(cmd, cwd=ROOT, env=env_vars, check=True)


# ---------------------------------------------------------------------------
# Packaging step
# ---------------------------------------------------------------------------

def _run(cmd, **kwargs):
    print("  $", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True, **kwargs)


def _make_icons():
    """Generate hicolor PNGs for the .deb from the app logo (square-padded)."""
    try:
        from PIL import Image
    except ImportError:
        return
    img = Image.open(ICON_SRC).convert("RGBA")
    w, h = img.size
    side = max(w, h)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(img, ((side - w) // 2, (side - h) // 2), img)
    for size in (512, 256, 128, 64, 48):
        d = PACKAGE_DIR / "usr" / "share" / "icons" / "hicolor" / f"{size}x{size}" / "apps"
        d.mkdir(parents=True, exist_ok=True)
        canvas.resize((size, size), Image.LANCZOS).save(d / f"{APP_ID.lower()}.png")


def package_linux(cfg: dict) -> Path:
    binary = BIN_DIR / binary_name(cfg)
    if not binary.exists():
        raise SystemExit(f"Linux binary not found: {binary} — run 'build --os linux' first")

    version = app_version(cfg)
    deb_name = cfg["output"]["debName"]

    if PACKAGE_DIR.exists():
        shutil.rmtree(PACKAGE_DIR)

    lib_dir = PACKAGE_DIR / "usr" / "lib" / APP_ID.lower()
    (PACKAGE_DIR / "DEBIAN").mkdir(parents=True)
    (PACKAGE_DIR / "usr" / "bin").mkdir(parents=True)
    (PACKAGE_DIR / "usr" / "share" / "applications").mkdir(parents=True)
    (PACKAGE_DIR / "usr" / "share" / "doc" / deb_name).mkdir(parents=True)
    lib_dir.mkdir(parents=True)

    # Binary + symlink
    shutil.copy2(binary, lib_dir / binary_name(cfg))
    os.chmod(lib_dir / binary_name(cfg), 0o755)
    (PACKAGE_DIR / "usr" / "bin" / COMMAND_NAME).symlink_to(
        f"../lib/{APP_ID.lower()}/{binary_name(cfg)}"
    )

    # Ship the runtime config so loadDesktopConfig finds it next to the binary.
    cfg_target = lib_dir / "internal" / "config"
    cfg_target.mkdir(parents=True)
    env = cfg["environment"]
    (cfg_target / f"config.{env}.json").write_text(
        json.dumps(backend_config_for(env, cfg), indent=2) + "\n", encoding="utf-8"
    )

    _make_icons()

    desktop = f"""[Desktop Entry]
Type=Application
Name={cfg['app']['name']}
GenericName=Trading Terminal
Comment={cfg['app']['description']}
Exec={COMMAND_NAME}
Icon={APP_ID.lower()}
Terminal=false
Categories=Finance;Office;
Keywords=trading;stock;market;analytics;terminal;
StartupWMClass={binary_name(cfg)}
"""
    (PACKAGE_DIR / "usr" / "share" / "applications" / f"{APP_ID.lower()}.desktop").write_text(
        desktop, encoding="utf-8"
    )

    copyright = (
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
        f"Upstream-Name: {cfg['app']['name']}\n\n"
        "Files: *\n"
        "Copyright: Sunny Srivastav <sunny.me20@gmail.com>\n"
        "License: Proprietary\n"
    )
    (PACKAGE_DIR / "usr" / "share" / "doc" / deb_name / "copyright").write_text(
        copyright, encoding="utf-8"
    )

    installed_kb = (binary.stat().st_size // 1024) + 1024
    control = f"""Package: {deb_name}
Version: {version}
Section: misc
Priority: optional
Architecture: amd64
Maintainer: Sunny Srivastav <sunny.me20@gmail.com>
Depends: libgtk-3-0 (>= 3.24), libwebkit2gtk-4.1-0 (>= 2.40)
Installed-Size: {installed_kb}
Description: {cfg['app']['name']} trading terminal
 {cfg['app']['description']}
"""
    (PACKAGE_DIR / "DEBIAN" / "control").write_text(control, encoding="utf-8")

    postinst = """#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true
fi
exit 0
"""
    pi = PACKAGE_DIR / "DEBIAN" / "postinst"
    pi.write_text(postinst, encoding="utf-8")
    os.chmod(pi, 0o755)

    out = BIN_DIR / f"{deb_name}_{version}_amd64.deb"
    _run(["fakeroot", "dpkg-deb", "--build", "--root-owner-group",
          PACKAGE_DIR, out])
    return out


def _zip_dir(zip_path: Path, name_in_zip: str, source: Path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if source.is_file():
            zf.write(source, name_in_zip)
        elif source.is_dir():
            for p in sorted(source.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(source.parent))


def package_windows(cfg: dict) -> Path:
    exe = BIN_DIR / f"{binary_name(cfg)}.exe"
    if not exe.exists():
        raise SystemExit(f"Windows exe not found: {exe} — run 'build --os windows' first")

    version = app_version(cfg)
    out = BIN_DIR / f"{cfg['output']['windowsExeName']}_v{version}.zip"

    readme = f"""Wise Analytics — Windows (amd64)
Version: {version}

WHAT'S INSIDE
  {binary_name(cfg)}.exe   The Wise Analytics desktop trading terminal

RUNNING THE APP
  1. Extract this zip to a folder of your choice.
  2. Double-click {binary_name(cfg)}.exe.
  3. If SmartScreen warns, click More info -> Run anyway (app is unsigned).

REQUIREMENTS
  - Windows 10 or Windows 11 (64-bit)
  - WebView2 Runtime is bundled and auto-installs on first launch.

Environment: {cfg['environment']}
API: {api_base_url(cfg)}
"""
    _zip_dir(out, f"{binary_name(cfg)}.exe", exe)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
    return out


def package_mac(cfg: dict) -> Path:
    app = BIN_DIR / f"{binary_name(cfg)}.app"
    if not app.exists():
        raise SystemExit(
            f"macOS .app not found: {app}. macOS must be built on a Mac "
            "(Wails cannot cross-compile the .app bundle from Linux)."
        )
    version = app_version(cfg)
    out = BIN_DIR / f"{cfg['output']['macAppName']}_v{version}.zip"
    _zip_dir(out, f"{binary_name(cfg)}.app", app)
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _effective(cfg: dict) -> None:
    print("=== Wise Analytics release config ===")
    print(f"  App name        : {cfg['app']['name']} ({cfg['app']['id']})")
    print(f"  Version         : {app_version(cfg)}")
    print(f"  Environment     : {cfg['environment']}")
    print(f"  API base URL    : {api_base_url(cfg)}")
    print(f"  Binary name     : {binary_name(cfg)}")
    print(f"  .deb name       : {cfg['output']['debName']}")
    print(f"  Windows zip name: {cfg['output']['windowsExeName']}")
    print(f"  macOS zip name  : {cfg['output']['macAppName']}")
    print(f"  Description     : {cfg['app']['description']}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="build.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("info")
    sub.add_parser("sync").add_argument("--env", choices=["development", "production"])
    b = sub.add_parser("build")
    b.add_argument("--os", required=True, choices=["linux", "windows", "mac"])
    b.add_argument("--env", choices=["development", "production"])
    p = sub.add_parser("package")
    p.add_argument("--os", required=True, choices=["linux", "windows", "mac"])
    r = sub.add_parser("release")
    r.add_argument("--os", required=True, choices=["linux", "windows", "mac"])
    r.add_argument("--env", choices=["development", "production"])

    args = parser.parse_args()

    cfg = load_config()
    # --env is a transient override for this run only; it does NOT rewrite the
    # stored "environment" in app.config.json (edit the file to change that).
    env = getattr(args, "env", None) or cfg["environment"]
    cfg["environment"] = env

    if args.command == "info":
        _effective(cfg)
        return 0

    sync_all(cfg)

    if args.command == "sync":
        print(f"[done] synced configs for environment: {env}")
        return 0

    if args.command == "build":
        wails_build(args.os, env, cfg)
        print(f"[done] build/{args.os} produced in {BIN_DIR}")
        return 0

    if args.command == "package":
        fn = {"linux": package_linux, "windows": package_windows, "mac": package_mac}[args.os]
        out = fn(cfg)
        print(f"[done] packaged -> {out}")
        return 0

    if args.command == "release":
        wails_build(args.os, env, cfg)
        fn = {"linux": package_linux, "windows": package_windows, "mac": package_mac}[args.os]
        out = fn(cfg)
        print(f"[done] release for {args.os} -> {out}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
