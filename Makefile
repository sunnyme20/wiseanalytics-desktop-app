# Wise Analytics — build & release shortcuts.
# All versions, names and the environment come from app.config.json.

PY      := python3
SCRIPT  := scripts/build.py
OS      := $(shell uname -s | tr 'A-Z' 'a-z')

.PHONY: info sync dev build-linux build-linux-arm64 build-windows build-windows-arm64 build-mac \
        package-linux package-linux-arm64 package-windows package-windows-arm64 package-mac \
        release release-linux release-linux-arm64 release-linux-all \
        release-windows release-windows-arm64 release-windows-all release-mac clean

info:
	$(PY) $(SCRIPT) info

## Regenerate .env + backend configs from app.config.json (no build)
sync:
	$(PY) $(SCRIPT) sync

## Development (hot reload) — point frontend+backend at the local FastAPI
dev:
	$(PY) $(SCRIPT) sync --env development
	wails dev

build-linux:
	$(PY) $(SCRIPT) build --os linux --arch amd64

build-linux-arm64:
	$(PY) $(SCRIPT) build --os linux --arch arm64

build-windows:
	$(PY) $(SCRIPT) build --os windows --arch amd64

build-windows-arm64:
	$(PY) $(SCRIPT) build --os windows --arch arm64

build-mac:
	$(PY) $(SCRIPT) build --os mac

package-linux:
	$(PY) $(SCRIPT) package --os linux --arch amd64

package-linux-arm64:
	$(PY) $(SCRIPT) package --os linux --arch arm64

package-windows:
	$(PY) $(SCRIPT) package --os windows --arch amd64

package-windows-arm64:
	$(PY) $(SCRIPT) package --os windows --arch arm64

package-mac:
	$(PY) $(SCRIPT) package --os mac

## Full release (build + package) for this machine's OS by default
release: release-$(OS)

## Linux: builds .deb + .rpm (if rpmbuild present) + portable zip
release-linux:
	$(PY) $(SCRIPT) release --os linux --arch amd64

release-linux-arm64:
	$(PY) $(SCRIPT) release --os linux --arch arm64

release-linux-all:
	$(PY) $(SCRIPT) release --os linux --arch all

## Windows: builds exe + NSIS installer + portable zip
release-windows:
	$(PY) $(SCRIPT) release --os windows --arch amd64

release-windows-arm64:
	$(PY) $(SCRIPT) release --os windows --arch arm64

release-windows-all:
	$(PY) $(SCRIPT) release --os windows --arch all

release-darwin:
	$(PY) $(SCRIPT) release --os mac

release-mac:
	$(PY) $(SCRIPT) release --os mac

clean:
	rm -rf build/deb build/win-dist build/release
	rm -f build/bin/*.deb build/bin/*.zip
