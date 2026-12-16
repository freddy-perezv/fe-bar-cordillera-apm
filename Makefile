# Cordillera APM - one-command build. Requires: databricks CLI (OAuth profile fe-bar-personal), Python 3.12, Node 22.
PROFILE ?= fe-bar-personal
export DATABRICKS_CONFIG_PROFILE := $(PROFILE)
PY ?= .venv/bin/python
JOB_E2E = $(shell databricks jobs list -o json | python3 -c "import sys,json;print([j['job_id'] for j in json.load(sys.stdin) if j['settings']['name']=='job_apm_end_to_end'][0])")

.PHONY: all setup test generate-local validate deploy run app evidence secret-scan clean

all: setup test validate deploy run app evidence   ## generate -> deploy -> run -> collect evidence

setup:            ## local venv + app dependencies
	uv venv --python 3.12 .venv -q || python3 -m venv .venv
	uv pip install --python $(PY) -q -r requirements-dev.txt databricks-sdk requests || $(PY) -m pip install -q -r requirements-dev.txt databricks-sdk requests
	cd app && npm ci

test:             ## unit tests (data gen, DQ rules, features, leakage, metrics, what-if, genie matcher, brand) + app tests
	$(PY) -m pytest -q tests
	cd app && npm run typecheck && npm run lint && npx vitest run

generate-local:   ## optional: write the synthetic dataset locally (the job generates it in the UC Volume)
	$(PY) -m src.data_gen.generate --out data/landing

validate:
	databricks bundle validate --strict 2>&1 | tee evidence/01_bundle_validate.log

deploy:           ## warehouse, pipeline, jobs, model, Lakebase, AI Search, Genie, App, dashboard
	databricks bundle deploy 2>&1 | tee evidence/02_bundle_deploy.log

run:              ## end-to-end Lakeflow job (generate_synthetic ... genie_benchmark), waits for completion
	databricks bundle run job_apm_end_to_end --params force_retrain=false

app:              ## build & roll out the Databricks App from the synced source
	databricks bundle run control_tower

evidence:         ## export text evidence from the run + smoke/perf test of the App
	$(PY) scripts/collect_evidence.py
	$(PY) scripts/app_smoke_test.py
	$(MAKE) secret-scan

secret-scan:
	gitleaks detect --no-banner --redact -v || (echo "secret scan found issues" && exit 1)

clean:
	rm -rf data .pytest_cache app/dist app/client/dist
