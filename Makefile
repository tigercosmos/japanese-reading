PYTHON := .venv/bin/python
LIMIT := $(PYTHON) scripts/budget.py
.NOTPARALLEL:
.PHONY: setup run api web data test build mobile
setup:
	python3 scripts/budget.py uv venv --allow-existing --python 3.12
	$(LIMIT) uv pip install -r requirements.txt
	$(LIMIT) npm --prefix frontend ci

api:
	HIYORI_IPV4="$$(/sbin/ifconfig | awk '$$1 == "inet" {print $$2}')" \
	$(LIMIT) $(PYTHON) -m uvicorn backend.main:app --host 127.0.0.1 --port 8777 --workers 1 --limit-concurrency 12

web:
	$(LIMIT) npm --prefix frontend run dev

mobile:
	$(LIMIT) $(PYTHON) -m scripts.mobile

build:
	$(LIMIT) npm --prefix frontend run build

run: build
	$(LIMIT) sh -c '$(MAKE) api & pid=$$!; trap "kill $$pid 2>/dev/null || true" EXIT INT TERM; $(MAKE) web'

data:
	$(LIMIT) $(PYTHON) scripts/build.py

test:
	$(LIMIT) $(PYTHON) -m pytest -q
	$(LIMIT) npm --prefix frontend run build
	$(LIMIT) npm --prefix frontend test
