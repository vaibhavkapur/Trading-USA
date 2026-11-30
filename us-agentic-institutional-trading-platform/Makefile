PY = .venv/bin/python
BOOT = python3 scripts/bootstrap.py
PORT ?= 8765
.PHONY: bootstrap up down seed demo demo-resilience demo-replay demo-assets demo-reset verify test test-safety test-chaos benchmark doctor report access contracts clean-check
bootstrap:
	$(BOOT)
.venv/bin/python:
	$(BOOT) python
../pre-trade-risk-engine/target/release/risk-snapshot:
	$(BOOT) native
seed demo demo-resilience demo-replay demo-assets demo-reset benchmark report access: .venv/bin/python ../pre-trade-risk-engine/target/release/risk-snapshot
	$(PY) -m desk.cli $@
verify: .venv/bin/python ../pre-trade-risk-engine/target/release/risk-snapshot
	$(PY) -m desk.cli verify
test: .venv/bin/python ../pre-trade-risk-engine/target/release/risk-snapshot
	$(PY) -m unittest discover -s tests -t . -v
	cd ../options-strategy-engine && python3 -m unittest -v
test-safety: .venv/bin/python ../pre-trade-risk-engine/target/release/risk-snapshot
	$(PY) -m unittest tests.test_safety -v
test-chaos: .venv/bin/python ../pre-trade-risk-engine/target/release/risk-snapshot
	$(PY) -m unittest tests.test_recovery -v
doctor:
	python3 -m desk.cli doctor
contracts:
	python3 -m desk.contracts
up: .venv/bin/python ../pre-trade-risk-engine/target/release/risk-snapshot
	$(PY) scripts/server.py start $(PORT)
down:
	python3 scripts/server.py stop $(PORT)

.PHONY: offline test-ui release-check
offline: bootstrap
	$(MAKE) verify demo up
test-ui:
	npm ci --prefix frontend --ignore-scripts
	frontend/node_modules/.bin/playwright install chromium
	node frontend/check.mjs
release-check:
	python3 scripts/release_inventory.py

.PHONY: scan-image
scan-image:
	sh scripts/scan-image.sh
