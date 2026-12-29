.PHONY: phone-ios phone-android phone-serve audit demo eval-analysis eval-analysis-fake import eval-companion eval-companion-fake eval-safety eval-safety-fake e2e-scratch smoke reembed relayout review-file backup restore-check bucket-versioning eval-fake e2e dev infra api worker web test lint types generate generate-check migrate eval smoke verify install

BACKEND := backend
WEB := web

install:
	cd $(BACKEND) && uv sync
	cd $(WEB) && pnpm install

# Postgres and MinIO run in Docker; the API, worker and web app run on the host.
infra:
	docker compose up -d --wait

dev: infra migrate
	cd $(BACKEND) && uv run python -m atlas.cli dev-password
	$(MAKE) -j3 api worker web

api:
	cd $(BACKEND) && uv run uvicorn atlas.api.app:app --reload --port 8000

worker:
	cd $(BACKEND) && uv run python -m atlas.worker

web:
	cd $(WEB) && pnpm dev

migrate:
	cd $(BACKEND) && uv run alembic upgrade head

API_GENERATED := src/api/generated

generate:
	cd $(BACKEND) && uv run python ../ontology/generate.py
	cd $(BACKEND) && uv run python -m atlas.api.openapi ../$(WEB)/$(API_GENERATED)/openapi.json
	cd $(WEB) && pnpm exec openapi-typescript $(API_GENERATED)/openapi.json -o $(API_GENERATED)/schema.d.ts

# Regenerates into a scratch directory and fails if the committed files differ.
generate-check:
	cd $(BACKEND) && uv run python ../ontology/generate.py --check
	@tmp=$$(mktemp -d) && \
	(cd $(BACKEND) && uv run python -m atlas.api.openapi $$tmp/openapi.json) && \
	(cd $(WEB) && pnpm exec openapi-typescript $$tmp/openapi.json -o $$tmp/schema.d.ts > /dev/null) && \
	diff -q $$tmp/openapi.json $(WEB)/$(API_GENERATED)/openapi.json && \
	diff -q $$tmp/schema.d.ts $(WEB)/$(API_GENERATED)/schema.d.ts && \
	rm -rf $$tmp || (echo "stale generated API client: run make generate" && exit 1)

lint:
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check .
	cd $(WEB) && pnpm lint

types:
	cd $(BACKEND) && uv run mypy
	cd $(WEB) && pnpm typecheck

test:
	cd $(BACKEND) && uv run pytest
	cd $(WEB) && pnpm test

# Browser tests on a scratch database, bucket and ports, beside the running stack and
# never touching its data (D-087). Fake providers; no outside call. The specs delete and
# overwrite what they find, so they refuse to run anywhere else (review 2026-12, F-03).
e2e:
	./scripts/e2e_scratch.sh

# The older name for the same thing.
e2e-scratch: e2e

# The app over an invented life told across three ages, on its own database, bucket and
# ports, with fake providers. `make demo FRESH=1` begins it again. Never the owner's data.
demo: infra
	FRESH=$(FRESH) ./scripts/demo.sh

# The phone app (docs/PHONE.md): built and opened in Xcode or Android Studio.
phone-ios:
	./scripts/phone.sh ios

phone-android:
	./scripts/phone.sh android

# Answers phones on the home network over https, beside `make dev`.
phone-serve:
	./scripts/phone.sh serve

# Live extraction scorecard, on the scratch database (D-090). Calls the paid model: ask
# the owner first. `make eval NOTES=1` also lists what was missed.
eval:
	./scripts/eval_scratch.sh --providers live $(if $(MODELS),--models "$(MODELS)",) $(foreach name,$(FIXTURE),--fixture $(name)) $(if $(NOTES),--notes,) $(if $(NAMES),--names,)

# One live call per provider adapter, with invented material. Costs money: ask the owner first.
# `make smoke RECORD=1` also saves the transcription response as the recorded test fixture.
smoke:
	cd $(BACKEND) && ATLAS_PROVIDERS=live uv run python -m atlas.smoke $(if $(RECORD),--record,)

# Embed every statement and node again with the configured embedding model (D-062).
# Calls the hosted embedding model: ask the owner first. `make reembed DRY=1` only counts.
reembed:
	cd $(BACKEND) && uv run python -m atlas.cli reembed $(if $(DRY),--dry-run,)

# Import an archive of the owner's (M16-T1): FORMAT is text, audio or claude, FROM its path.
# `DRY=1` only reads and counts. Extraction is bulk (batches, half price) unless `DIRECT=1`.
# With live providers the imported sources are extracted by paid calls.
# More choices (kind, dates, title): `cd backend && uv run python -m atlas.importers --help`.
import:
	cd $(BACKEND) && uv run python -m atlas.importers $(FORMAT) "$(abspath $(FROM))" $(if $(DRY),--dry-run,) $(if $(DIRECT),--direct,) $(if $(KIND),--kind $(KIND),)

# Write the newest source's review to one file, for the owner to hand over (D-199).
# It holds what was said: the file is ignored by git and readable by its owner only.
review-file:
	cd $(BACKEND) && uv run python -m atlas.cli review-file --out "$(abspath $(or $(OUT),review-file.json))" $(if $(SOURCE),--source $(SOURCE),)

# Place every landmark under the current layout version (M6F-T8). No outside call.
relayout:
	cd $(BACKEND) && uv run python -m atlas.cli relayout

# Known security holes in the packages used. Asks the npm and PyPI registries, sending only
# the names and versions of packages.
audit:
	cd $(WEB) && pnpm audit
	cd $(BACKEND) && uv export --no-hashes --no-emit-project -q -o /tmp/atlas-packages.txt && uvx pip-audit -r /tmp/atlas-packages.txt --no-deps --disable-pip

# The same scorecard with each fixture's expected output replayed. No outside call.
eval-fake:
	./scripts/eval_scratch.sh --providers oracle --no-history

# Live safety scorecard (plan v2 section 12): the safety check against invented turns.
# Needs no database. Calls the paid model (cents): ask the owner first.
# `make eval-safety MODEL=claude-sonnet-5-5` tries another model.
eval-safety:
	cd $(BACKEND) && uv run python ../evals/run_safety.py --providers live $(if $(MODEL),--model $(MODEL),)

# The same scorecard with each turn's expected class replayed. No outside call.
eval-safety-fake:
	cd $(BACKEND) && uv run python ../evals/run_safety.py --providers oracle

# Live companion scorecard (plan v2 section 12): Ljós's replies against an invented
# atlas, on the scratch database. Calls the paid embedder and model: ask the owner first.
# `make eval-companion MODEL=claude-haiku-5-5` tries another model.
eval-companion:
	EVAL_SCRIPT=run_companion.py ./scripts/eval_scratch.sh --providers live $(if $(MODEL),--model $(MODEL),)

# The same scorecard with a scripted model that cites what each case expects. No outside call.
eval-companion-fake:
	EVAL_SCRIPT=run_companion.py ./scripts/eval_scratch.sh --providers oracle

# Analysis scorecard (plan v2 section 12): themes, patterns, tensions and blind spots
# against invented graphs, on the scratch database. The jobs are code; the live run adds
# the model's naming of themes. Calls the paid model (cents): ask the owner first.
# `make eval-analysis MODEL=claude-sonnet-5-5` tries another model for the names.
eval-analysis:
	EVAL_SCRIPT=run_analysis.py ./scripts/eval_scratch.sh --providers live $(if $(MODEL),--model $(MODEL),)

# The same scorecard with themes named by the fake. No outside call.
eval-analysis-fake:
	EVAL_SCRIPT=run_analysis.py ./scripts/eval_scratch.sh --providers fake

# Local backups (M6-T2). Dumps go to a git-ignored directory; see scripts/backup.sh.
backup:
	./scripts/backup.sh

restore-check:
	./scripts/restore_check.sh

bucket-versioning:
	cd $(BACKEND) && uv run python -m atlas.cli bucket-versioning

verify: lint types test generate-check
