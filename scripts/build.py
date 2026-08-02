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
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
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

# Architecture helpers
ARCH_SUFFIX = {"amd64": "x64", "arm64": "arm64"}
DEB_ARCH = {"amd64": "amd64", "arm64": "arm64"}
RPM_ARCH = {"amd64": "x86_64", "arm64": "aarch64"}
PLATFORM = {
    ("linux", "amd64"): "linux/amd64",
    ("linux", "arm64"): "linux/arm64",
    ("windows", "amd64"): "windows/amd64",
    ("windows", "arm64"): "windows/arm64",
    ("mac", "amd64"): "darwin/amd64",
    ("mac", "arm64"): "darwin/arm64",
}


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


def binary_path(cfg: dict, target_os: str, arch: str) -> Path:
    """Path to the built binary for an os/arch (arm64 outputs are suffixed)."""
    name = binary_name(cfg)
    if target_os == "windows":
        return BIN_DIR / (f"{name}.exe" if arch == "amd64" else f"{name}-arm64.exe")
    if target_os == "mac":
        return BIN_DIR / f"{name}.app"
    return BIN_DIR / (name if arch == "amd64" else f"{name}-arm64")


def check_toolchain(target_os: str, arch: str) -> None:
    """Verify the cross-compiler for the requested target exists."""
    needs = {
        ("linux", "arm64"): (
            "aarch64-linux-gnu-gcc",
            "sudo dpkg --add-architecture arm64 && sudo apt update && "
            "sudo apt install gcc-aarch64-linux-gnu libwebkit2gtk-4.1-dev:arm64",
        ),
        ("windows", "arm64"): (
            "aarch64-w64-mingw32-gcc",
            "sudo apt install gcc-mingw-w64-aarch64-win32",
        ),
    }
    if (target_os, arch) in needs:
        tool, hint = needs[(target_os, arch)]
        if shutil.which(tool) is None:
            raise SystemExit(
                f"[toolchain] '{tool}' not found for {target_os}/{arch}.\n"
                f"  Install: {hint}"
            )


def binary_name(cfg: dict) -> str:
    return cfg["output"]["binaryName"]


def app_version(cfg: dict) -> str:
    return cfg["app"]["version"]


def artifact_version(cfg: dict) -> str:
    """Version used in artifact filenames; development builds get a -dev suffix
    so they can never be confused with production artifacts."""
    v = app_version(cfg)
    return f"{v}-dev" if cfg["environment"] == "development" else v


# ---------------------------------------------------------------------------
# Sync step: propagate the central config into wails.json / frontend / backend
# ---------------------------------------------------------------------------

def sync_wails_json(cfg: dict) -> None:
    """Keep wails.json outputfilename + info section in sync with app.config.json."""
    with open(WAILS_JSON, encoding="utf-8") as f:
        wails = json.load(f)
    wails["outputfilename"] = binary_name(cfg)
    wails["info"] = {
        "companyName": cfg["app"]["id"],
        "productName": cfg["app"]["name"],
        "productVersion": app_version(cfg),
        "copyright": f"Copyright (c) {datetime.now().year} Sunny Srivastav",
    }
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
        "update": {
            "repo": cfg.get("update", {}).get("repo", "sunnyme20/wiseanalytics-desktop-app"),
            "branch": cfg.get("update", {}).get("branch", "main"),
            "manifestPath": cfg.get("update", {}).get("manifestPath", "update/latest.json"),
        },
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

def wails_build(target_os: str, env: str, cfg: dict, arch: str = "amd64", nsis: bool = False) -> bool:
    """Run wails build. Returns True if a Windows NSIS installer was produced."""
    check_toolchain(target_os, arch)
    platform = PLATFORM[(target_os, arch)]

    ldflags = f"-X github.com/sunnyme20/wiseanlytics/internal/config.DefaultEnvironment={env}"

    cmd = ["wails", "build", "-platform", platform, "-ldflags", ldflags]
    if target_os == "linux":
        cmd += ["-tags", "webkit2_41"]
    if target_os == "windows":
        cmd += ["-webview2", "embed"]
        if nsis:
            if shutil.which("makensis") is None:
                print("[nsis] 'makensis' not found — skipping installer."
                      " Install with: sudo apt install nsis")
                nsis = False
            else:
                cmd += ["-nsis"]

    env_vars = dict(os.environ)
    env_vars["APP_ENVIRONMENT"] = env

    print(f"[build] {target_os}/{arch}: {cmd}")
    subprocess.run(cmd, cwd=ROOT, env=env_vars, check=True)

    # Tag arm64 binaries so they don't collide with the amd64 output.
    if arch == "arm64" and target_os in ("linux", "windows"):
        raw = BIN_DIR / (f"{binary_name(cfg)}.exe" if target_os == "windows" else binary_name(cfg))
        dst = binary_path(cfg, target_os, arch)
        if raw.exists():
            if dst.exists():
                dst.unlink()
            shutil.move(str(raw), str(dst))
    return nsis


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


def rpm_spec(cfg: dict, arch: str) -> str:
    """Generate an RPM .spec file that packages the already-built Linux binary."""
    name = cfg["output"]["rpmName"]
    version = app_version(cfg)
    rpm_arch = RPM_ARCH[arch]
    bin_name = binary_name(cfg)
    app_id = APP_ID.lower()
    binary = binary_path(cfg, "linux", arch)
    return f"""Name: {name}
Version: {version}
Release: 1
Summary: {cfg['app']['name']} trading terminal
License: Proprietary
BuildArch: {rpm_arch}
Requires: gtk3, webkit2gtk4.1

%description
{cfg['app']['description']}

%install
rm -rf %{{buildroot}}
mkdir -p %{{buildroot}}/usr/lib/{app_id}
install -Dm0755 {binary} %{{buildroot}}/usr/lib/{app_id}/{bin_name}
mkdir -p %{{buildroot}}/usr/bin
ln -s ../lib/{app_id}/{bin_name} %{{buildroot}}/usr/bin/{COMMAND_NAME}
mkdir -p %{{buildroot}}/usr/share/applications
cp -a {PACKAGE_DIR}/usr/share/applications/{app_id}.desktop %{{buildroot}}/usr/share/applications/
mkdir -p %{{buildroot}}/usr/share/icons/hicolor
cp -a {PACKAGE_DIR}/usr/share/icons/hicolor/. %{{buildroot}}/usr/share/icons/hicolor/
mkdir -p %{{buildroot}}/usr/share/doc/{name}
cp -a {PACKAGE_DIR}/usr/share/doc/{name}/copyright %{{buildroot}}/usr/share/doc/{name}/

%files
/usr/lib/{app_id}/{bin_name}
/usr/bin/{COMMAND_NAME}
/usr/share/applications/{app_id}.desktop
/usr/share/icons/hicolor/*/apps/{app_id}.png
/usr/share/doc/{name}/copyright

%post
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database -q /usr/share/applications || true; fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true; fi

%postun
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database -q /usr/share/applications || true; fi
"""


def package_rpm(cfg: dict, arch: str):
    """Build an RPM from the built Linux binary. Returns the artifact or None."""
    if shutil.which("rpmbuild") is None:
        print("[rpm] 'rpmbuild' not found — skipping RPM. Install with: sudo apt install rpm")
        return None
    binary = binary_path(cfg, "linux", arch)
    if not binary.exists():
        raise SystemExit(f"Linux binary not found: {binary} — run 'build --os linux' first")

    version = app_version(cfg)
    name = cfg["output"]["rpmName"]
    top = ROOT / "build" / "rpm"
    for sub in ("BUILD", "RPMS", "SOURCES", "SPECS", "SRPMS", "BUILDROOT"):
        (top / sub).mkdir(parents=True, exist_ok=True)
    spec = top / "SPECS" / f"{name}.spec"
    spec.write_text(rpm_spec(cfg, arch), encoding="utf-8")

    _run(["rpmbuild", "-bb", "--define", f"_topdir {top}", str(spec)])
    rpms = sorted((top / "RPMS" / RPM_ARCH[arch]).glob("*.rpm"))
    if not rpms:
        raise SystemExit("rpmbuild produced no RPM")
    final = BIN_DIR / rpms[-1].name
    shutil.copy2(rpms[-1], final)
    return final


def package_linux(cfg: dict, arch: str = "amd64") -> list:
    binary = binary_path(cfg, "linux", arch)
    if not binary.exists():
        raise SystemExit(f"Linux binary not found: {binary} — run 'build --os linux' first")

    version = app_version(cfg)
    deb_name = cfg["output"]["debName"]
    deb_arch = DEB_ARCH[arch]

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
Architecture: {deb_arch}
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

    fver = artifact_version(cfg)
    deb_out = BIN_DIR / f"{deb_name}_v{fver}_{deb_arch}.deb"
    _run(["fakeroot", "dpkg-deb", "--build", "--root-owner-group",
          PACKAGE_DIR, deb_out])
    artifacts = [deb_out]

    # RPM for Fedora/RHEL — reuses the staging dir (icons/desktop/doc).
    rpm_out = package_rpm(cfg, arch)
    if rpm_out:
        artifacts.append(rpm_out)

    # Portable zip (self-contained binary + README).
    zip_name = cfg["output"]["linuxZipName"] if arch == "amd64" else cfg["output"]["linuxArmZipName"]
    zip_out = BIN_DIR / f"{zip_name}_v{fver}.zip"
    if zip_out.exists():
        zip_out.unlink()
    readme = f"""Wise Analytics — Linux (amd64)
Version: {version}

WHAT'S INSIDE
  {binary_name(cfg)}   The Wise Analytics desktop trading terminal

RUNNING
  1. Extract this zip.
  2. Run:  ./{binary_name(cfg)}

REQUIREMENTS
  - Linux x86_64 with libgtk-3 and libwebkit2gtk-4.1
  - Install the .deb for an automatic desktop entry / icon.

Environment: {cfg['environment']}
API: {api_base_url(cfg)}
"""
    _zip_file(zip_out, binary_name(cfg), binary, executable=True)
    with zipfile.ZipFile(zip_out, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
    artifacts.append(zip_out)
    return artifacts


def _zip_file(zip_path: Path, name_in_zip: str, source: Path, executable: bool = False):
    """Write a single file into a zip, preserving an optional exec bit."""
    info = zipfile.ZipInfo(name_in_zip, date_time=time.localtime(source.stat().st_mtime)[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (0o755 if executable else 0o644) << 16
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        with open(source, "rb") as f:
            zf.writestr(info, f.read())


def _zip_dir(zip_path: Path, name_in_zip: str, source: Path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if source.is_file():
            zf.write(source, name_in_zip)
        elif source.is_dir():
            for p in sorted(source.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(source.parent))


def package_windows(cfg: dict, arch: str = "amd64", setup: bool = False) -> list:
    exe = binary_path(cfg, "windows", arch)
    if not exe.exists():
        raise SystemExit(f"Windows exe not found: {exe} — run 'build --os windows' first")

    version = app_version(cfg)
    fver = artifact_version(cfg)
    artifacts = []
    zip_name = cfg["output"]["windowsExeName"] if arch == "amd64" else cfg["output"]["windowsArmExeName"]
    out = BIN_DIR / f"{zip_name}_v{fver}.zip"
    arch_label = "x64 (amd64)" if arch == "amd64" else "ARM64"

    readme = f"""Wise Analytics — Windows ({arch_label})
Version: {version}

WHAT'S INSIDE
  {exe.name}   The Wise Analytics desktop trading terminal

RUNNING THE APP
  1. Extract this zip to a folder of your choice.
  2. Double-click {exe.name}.
  3. If SmartScreen warns, click More info -> Run anyway (app is unsigned).

REQUIREMENTS
  - Windows 10 or Windows 11 ({arch_label})
  - WebView2 Runtime is bundled and auto-installs on first launch.

Environment: {cfg['environment']}
API: {api_base_url(cfg)}
"""
    _zip_dir(out, exe.name, exe)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
    artifacts.append(out)

    if setup:
        # Wails names the NSIS installer <projectName>-<arch>-installer.exe
        installer = BIN_DIR / f"{cfg['app']['id']}-{arch}-installer.exe"
        if installer.exists():
            setup_out = BIN_DIR / f"{cfg['output']['windowsSetupName']}_{arch}_v{fver}.exe"
            shutil.copy2(installer, setup_out)
            artifacts.append(setup_out)
        else:
            print(f"[nsis] installer not found (expected {installer})")
    return artifacts


def package(target_os: str, cfg: dict, arch: str = "amd64", setup: bool = False) -> list:
    """Dispatch to the right packaging function; returns a list of artifacts."""
    if target_os == "linux":
        return package_linux(cfg, arch=arch)
    if target_os == "windows":
        return package_windows(cfg, arch=arch, setup=setup)
    return [package_mac(cfg, arch=arch)]


def package_mac(cfg: dict, arch: str = "amd64") -> Path:
    app = BIN_DIR / f"{binary_name(cfg)}.app"
    if not app.exists():
        raise SystemExit(
            f"macOS .app not found: {app}. macOS must be built on a Mac "
            "(Wails cannot cross-compile the .app bundle from Linux)."
        )
    fver = artifact_version(cfg)
    out = BIN_DIR / f"{cfg['output']['macAppName']}_v{fver}.zip"
    _zip_dir(out, f"{binary_name(cfg)}.app", app)
    return out


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stable_name(path: Path, cfg: dict) -> str:
    """Version-less asset name so GitHub releases/latest/download/<name> works.
    Only matches production artifacts (_v<version> not followed by '-dev')."""
    name = path.name
    ver = re.escape(app_version(cfg))
    name = re.sub(rf"[-_]v{ver}(?!-)", "", name)
    m = re.match(rf"^(.*)-{ver}-1\.(x86_64|aarch64)\.rpm$", name)
    if m:
        name = f"{m.group(1)}.{m.group(2)}.rpm"
    return name


def write_latest_copies(cfg: dict, entries=None) -> list:
    """Copy just-built artifacts to build/latest/ under stable, version-less
    names, so GitHub's .../releases/latest/download/<name> links always fetch
    the newest build. Only produced for production builds.

    `entries` is a list of (os, arch, Path) from the current run; when None,
    the build/bin directory is scanned for versioned artifacts instead."""
    if cfg["environment"] != "production":
        print("[latest] skipped (development build — stable names are for releases only)")
        return []

    latest_dir = ROOT / "build" / "latest"
    latest_dir.mkdir(parents=True, exist_ok=True)

    sources = []
    ver = re.escape(app_version(cfg))
    if entries is not None:
        # Release mode: add/refresh this OS's stable copies without removing
        # the other OSes' files (so release-linux + release-windows both land).
        for _, _, p in entries:
            path = Path(p)
            if path.is_file():
                sources.append(path)
    else:
        # Scan mode: clear stale copies, then regenerate from all of build/bin.
        for old in latest_dir.iterdir():
            if old.is_file():
                old.unlink()
        for p in sorted(BIN_DIR.iterdir()):
            if p.is_file() and p.suffix in (".deb", ".zip", ".exe", ".rpm") and re.search(
                rf"[-_]v{ver}(?!-)", p.name
            ):
                sources.append(p)

    copies = []
    for p in sources:
        dst = latest_dir / _stable_name(p, cfg)
        shutil.copy2(p, dst)
        copies.append(dst)
        print(f"[latest] {dst.relative_to(ROOT)}")

    repo = cfg.get("update", {}).get("repo", "")
    for c in copies:
        url = f"https://github.com/{repo}/releases/latest/download/{c.name}"
        print(f"[latest] share: {url}")
    return copies


def write_update_manifest(cfg: dict, entries) -> None:
    """Generate update/latest.json (+ build/bin copy) with checksums for the
    artifacts just produced. `entries` is a list of (os, arch, Path)."""
    assets = []
    for os_name, arch, path in entries:
        p = Path(path)
        if not p.exists():
            continue
        assets.append({
            "os": os_name,
            "arch": arch,
            "file": p.name,
            "size": p.stat().st_size,
            "sha256": _sha256(p),
        })

    # Pick the most useful in-app download per os/arch (used by CheckForUpdate).
    for a in assets:
        fname = a["file"].lower()
        if a["os"] == "windows" and "setup" in fname:
            a["primary"] = True
        elif a["os"] == "linux" and fname.endswith(".deb"):
            a["primary"] = True
        elif a["os"] == "darwin":
            a["primary"] = True

    manifest = {"version": app_version(cfg), "notes": "", "assets": assets}
    repo_manifest = ROOT / "update" / "latest.json"
    repo_manifest.parent.mkdir(parents=True, exist_ok=True)

    # Merge with any existing manifest so multiple OS builds (e.g. CI running
    # linux then windows) accumulate into one file. Reset when the version bumps.
    if repo_manifest.exists():
        try:
            existing = json.loads(repo_manifest.read_text(encoding="utf-8"))
            if existing.get("version") == manifest["version"]:
                manifest["assets"] = existing.get("assets", []) + manifest["assets"]
        except json.JSONDecodeError:
            pass
    seen = set()
    merged_assets = []
    for a in manifest["assets"]:
        if a["file"] not in seen:
            seen.add(a["file"])
            merged_assets.append(a)
    manifest["assets"] = merged_assets

    repo_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    bin_manifest = BIN_DIR / "latest.json"
    bin_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[update] wrote manifest ({len(manifest['assets'])} assets) -> {repo_manifest}")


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
    print(f"  Architectures   : amd64, arm64 (use --arch all for both)")
    print(f"  .deb name       : {cfg['output']['debName']}")
    print(f"  .rpm name       : {cfg['output'].get('rpmName', 'wise-analytics')}  (Fedora/RHEL)")
    print(f"  Linux zip name  : {cfg['output'].get('linuxZipName', 'WiseAnalytics_Linux_x64')}")
    print(f"  Windows zip name: {cfg['output']['windowsExeName']}")
    print(f"  Windows setup   : {cfg['output'].get('windowsSetupName', 'WiseAnalytics_Setup')}.exe")
    print(f"  macOS zip name  : {cfg['output']['macAppName']}")
    print(f"  Description     : {cfg['app']['description']}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="build.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("info")
    sub.add_parser("sync").add_argument("--env", choices=["development", "production"])
    sub.add_parser("latest").add_argument("--env", choices=["development", "production"])
    b = sub.add_parser("build")
    b.add_argument("--os", required=True, choices=["linux", "windows", "mac"])
    b.add_argument("--arch", default="amd64", choices=["amd64", "arm64", "all"])
    b.add_argument("--env", choices=["development", "production"])
    b.add_argument("--version", help="override app version for this run (e.g. 0.2.0)")
    b.add_argument("--nsis", action="store_true", help="also build the Windows NSIS installer")
    p = sub.add_parser("package")
    p.add_argument("--os", required=True, choices=["linux", "windows", "mac"])
    p.add_argument("--arch", default="amd64", choices=["amd64", "arm64", "all"])
    p.add_argument("--version", help="override app version for this run (e.g. 0.2.0)")
    p.add_argument("--nsis", action="store_true", help="also ship the Windows NSIS installer")
    r = sub.add_parser("release")
    r.add_argument("--os", required=True, choices=["linux", "windows", "mac"])
    r.add_argument("--arch", default="amd64", choices=["amd64", "arm64", "all"])
    r.add_argument("--env", choices=["development", "production"])
    r.add_argument("--version", help="override app version for this run (e.g. 0.2.0)")

    args = parser.parse_args()

    cfg = load_config()
    # --env is a transient override for this run only; it does NOT rewrite the
    # stored "environment" in app.config.json (edit the file to change that).
    env = getattr(args, "env", None) or cfg["environment"]
    cfg["environment"] = env

    if args.command == "info":
        _effective(cfg)
        return 0

    api = api_base_url(cfg) if env == "production" else "http://127.0.0.1:8000"
    print(f"\n[env] >>> {env.upper()} BUILD — API: {api} <<<\n")

    sync_all(cfg)

    if args.command == "sync":
        print(f"[done] synced configs for environment: {env}")
        return 0

    arch = getattr(args, "arch", "amd64")
    arches = ["amd64", "arm64"] if arch == "all" else [arch]
    os_name = "darwin" if getattr(args, "os", "") == "mac" else getattr(args, "os", "")

    # --version is a transient override (like --env); it never rewrites app.config.json.
    if getattr(args, "version", None):
        cfg["app"]["version"] = args.version

    if args.command == "build":
        for arch in arches:
            nsis = args.os == "windows" and getattr(args, "nsis", False)
            wails_build(args.os, env, cfg, arch=arch, nsis=nsis)
        print(f"[done] build/{args.os}/{args.arch} produced in {BIN_DIR}")
        return 0

    if args.command == "package":
        entries = []
        for arch in arches:
            nsis = args.os == "windows" and getattr(args, "nsis", False)
            for artifact in package(args.os, cfg, arch=arch, setup=nsis):
                print(f"[done] packaged -> {artifact}")
                entries.append((os_name, arch, artifact))
        write_update_manifest(cfg, entries)
        write_latest_copies(cfg, entries)
        return 0

    if args.command == "release":
        entries = []
        for arch in arches:
            # Windows releases always attempt the NSIS installer.
            made_installer = wails_build(args.os, env, cfg, arch=arch, nsis=(args.os == "windows"))
            for artifact in package(args.os, cfg, arch=arch, setup=made_installer):
                print(f"[done] release -> {artifact}")
                entries.append((os_name, arch, artifact))
        write_update_manifest(cfg, entries)
        write_latest_copies(cfg, entries)
        return 0

    if args.command == "latest":
        # Regenerate stable copies from whatever versioned artifacts already exist.
        write_latest_copies(cfg)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
