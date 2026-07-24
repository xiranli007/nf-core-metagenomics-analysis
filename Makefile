PYTHON ?= python3
PROJECT_DIR ?=

.PHONY: require-project init-project doctor validate validate-files prepare list test snapshot

require-project:
	@test -n "$(PROJECT_DIR)" || (echo "Set PROJECT_DIR=/path/to/research-project" >&2; exit 2)

init-project: require-project
	$(PYTHON) bin/metagenome.py init-project "$(PROJECT_DIR)"

doctor: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" doctor

validate: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" validate

validate-files: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" validate --check-files

prepare: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" prepare --check-files

list: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" list

test:
	$(PYTHON) -m unittest discover -s tests -v

snapshot: require-project
	$(PYTHON) scripts/snapshot_project.py --project-dir "$(PROJECT_DIR)"

plan-%: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" plan $*

smoke-%: require-project
	$(PYTHON) bin/metagenome.py --project-dir "$(PROJECT_DIR)" smoke-test $*
