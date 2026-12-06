IMAGE ?= yubi-illiquid
DOCKER_RUN = docker run --rm --user $$(id -u):$$(id -g) -v "$(CURDIR)/out:/app/out"

.PHONY: run build test bench docker-bench local-run local-test local-bench lint clean

## One command: build the image and run the end-to-end demo on the sample data (< 3 min).
run: build
	@mkdir -p out
	$(DOCKER_RUN) $(IMAGE)
	@echo "Report: out/report.html"

build:
	docker build -t $(IMAGE) .

## Full automated test suite (unit, edge-case, invariant, statistical) inside the container.
test: build
	docker run --rm --entrypoint pytest $(IMAGE) -q -n 4

## Multi-seed / multi-variant benchmark inside the container (~10 min on 8 cores).
docker-bench: build
	@mkdir -p bench
	docker run --rm --user $$(id -u):$$(id -g) -e OMP_NUM_THREADS=1 \
		-v "$(CURDIR)/bench:/app/bench" $(IMAGE) bench --out bench --workers 8

# ---- without Docker (requires uv: https://docs.astral.sh/uv/) ----
local-run:
	uv run illiquid demo

local-test:
	uv run pytest -q -n auto

local-bench:
	OMP_NUM_THREADS=1 uv run illiquid bench --out bench --workers 8

lint:
	uv run --group lint ruff check src tests
	uv run --group lint ruff format --check src tests

clean:
	rm -rf out .pytest_cache .ruff_cache
