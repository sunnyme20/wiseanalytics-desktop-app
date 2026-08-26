# Wise Analytics — build & release shortcuts.
# All versions, names and the environment come from app.config.json.

PY      := python3
SCRIPT  := scripts/build.py
OS      := $(shell uname -s | tr 'A-Z' 'a-z')

.PHONY: help info sync dev dev-build dev-build-linux latest \
        build-linux build-linux-arm64 build-windows build-windows-arm64 build-mac \
        package-linux package-linux-arm64 package-windows package-windows-arm64 package-mac \
        release release-all release-linux release-linux-arm64 release-linux-all \
        release-windows release-windows-arm64 release-windows-all release-mac clean

help: ## Show this help (list all commands + what they do)
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-24s\033[0m %s\n", $$1, $$2}'

info: ## Show the effective release config (version, env, API, output names)
	$(PY) $(SCRIPT) info

sync: ## Regenerate .env + backend configs from app.config.json (no build)
	$(PY) $(SCRIPT) sync

dev: ## Development hot-reload (wails dev) — points at the local FastAPI
	$(PY) $(SCRIPT) sync --env development
	wails dev

dev-build: ## Dev release package for this OS — produces -dev .deb/.zip (local FastAPI)
	$(PY) $(SCRIPT) release --os $(OS) --arch amd64 --env development

dev-build-linux: ## Dev release package for Linux — produces -dev .deb/.zip (local FastAPI)
	$(PY) $(SCRIPT) release --os linux --arch amd64 --env development

latest: ## Regenerate stable version-less copies in build/latest (for GitHub latest/download links)
	$(PY) $(SCRIPT) latest

build-linux: ## Build the Linux amd64 binary only (no packaging)
	$(PY) $(SCRIPT) build --os linux --arch amd64

build-linux-arm64: ## Build the Linux arm64 binary only (needs ARM toolchain)
	$(PY) $(SCRIPT) build --os linux --arch arm64

build-windows: ## Build the Windows amd64 binary only (no packaging)
	$(PY) $(SCRIPT) build --os windows --arch amd64

build-windows-arm64: ## Build the Windows arm64 binary only (needs ARM toolchain)
	$(PY) $(SCRIPT) build --os windows --arch arm64

build-mac: ## Build macOS (must be run on a Mac)
	$(PY) $(SCRIPT) build --os mac

package-linux: ## Package existing Linux binary → .deb + .zip (+ .rpm if rpmbuild installed)
	$(PY) $(SCRIPT) package --os linux --arch amd64

package-linux-arm64: ## Package existing Linux arm64 binary → .deb + .zip
	$(PY) $(SCRIPT) package --os linux --arch arm64

package-windows: ## Package existing Windows binary → portable zip
	$(PY) $(SCRIPT) package --os windows --arch amd64

package-windows-arm64: ## Package existing Windows arm64 binary → portable zip
	$(PY) $(SCRIPT) package --os windows --arch arm64

package-mac: ## Package existing macOS .app → zip
	$(PY) $(SCRIPT) package --os mac

release: ## Full release (build + package) for this machine's OS
release: release-$(OS)

release-all: ## Full release for Linux + Windows (both arches); latest copies for all — mac needs a Mac
	$(PY) $(SCRIPT) release --os linux --arch all
	$(PY) $(SCRIPT) release --os windows --arch all

release-linux: ## Linux release (amd64): .deb + .rpm + portable zip
	$(PY) $(SCRIPT) release --os linux --arch amd64

release-linux-arm64: ## Linux release (arm64): .deb + .rpm + portable zip
	$(PY) $(SCRIPT) release --os linux --arch arm64

release-linux-all: ## Linux release for BOTH amd64 + arm64
	$(PY) $(SCRIPT) release --os linux --arch all

release-windows: ## Windows release (amd64): exe + NSIS Setup.exe + portable zip
	$(PY) $(SCRIPT) release --os windows --arch amd64

release-windows-arm64: ## Windows release (arm64): exe + NSIS Setup.exe + portable zip
	$(PY) $(SCRIPT) release --os windows --arch arm64

release-windows-all: ## Windows release for BOTH amd64 + arm64
	$(PY) $(SCRIPT) release --os windows --arch all

release-mac: ## macOS release (must be built on a Mac): .app zip
	$(PY) $(SCRIPT) release --os mac

clean: ## Remove packaging staging dirs + generated .deb/.zip artifacts
	rm -rf build/deb build/win-dist build/release
	rm -f build/bin/*.deb build/bin/*.zip
