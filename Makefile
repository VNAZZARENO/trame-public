PY ?= .venv/bin/python
PORT ?= 7023
# Chaque dossier de tests tourne dans son propre processus : des modules de test homonymes vivent dans plusieurs dossiers.
GROUPES = tests/atelier tests/contrat_poc2 tests/export_pptx tests/export_pdf tests/e2e
RACINE = tests $(addprefix --ignore=,$(GROUPES))

.PHONY: venv test demo clean

venv: .venv/.ok
.venv/.ok: requirements.txt requirements-dev.txt
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements-dev.txt
	touch $@

test: venv
	@set -e; for g in "$(RACINE)" $(GROUPES); do echo "== $$g"; $(PY) -m pytest -q -p no:cacheprovider $$g; done

demo: venv
	TRAME_DEMO=true TRAME_PORT=$(PORT) TRAME_DATA_DIR=$(CURDIR)/demo_data TRAME_EXPORT_PPTX=1 $(PY) trame_api.py

clean:
	rm -rf demo_data .pytest_cache
	find . -name __pycache__ -not -path './.venv/*' -exec rm -rf {} +
