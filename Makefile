# Wise Analytics — build & release shortcuts.
# All versions, names and the environment come from app.config.json.

PY      := python3
SCRIPT  := scripts/build.py
OS      := $(shell uname -s | tr 'A-Z' 'a-z')

.PHONY: info sync dev build-linux build-windows build-mac \
        package-linux package-windows package-mac \
        release release-linux release-windows release-mac clean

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
	$(PY) $(SCRIPT) build --os linux

build-windows:
	$(PY) $(SCRIPT) build --os windows

build-mac:
	$(PY) $(SCRIPT) build --os mac

package-linux:
	$(PY) $(SCRIPT) package --os linux

package-windows:
	$(PY) $(SCRIPT) package --os windows

package-mac:
	$(PY) $(SCRIPT) package --os mac

## Full release (build + package) for this machine's OS by default
release: release-$(OS)

release-linux:
	$(PY) $(SCRIPT) release --os linux

release-windows:
	$(PY) $(SCRIPT) release --os windows

release-darwin:
	$(PY) $(SCRIPT) release --os mac

release-mac:
	$(PY) $(SCRIPT) release --os mac

clean:
	rm -rf build/deb build/win-dist build/release
	rm -f build/bin/*.deb build/bin/*.zip
