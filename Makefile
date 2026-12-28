.PHONY: help web image deploy-bundle web-bundle format lint type import-lint test quality pre-commit deps-tree deps-outdated deps-audit

help:
	@echo "Available targets:"
	@echo "  make deploy-bundle Prepare the explorer and Open-Meteo bundle in .tmp/"
	@echo "  make image         Build and check the Linux amd64 explorer image locally"
	@echo "  make web           Build and launch the local explorer (WEB_ARGS for options)"
	@echo "  make format        Format Python code with Ruff"
	@echo "  make lint          Run Ruff lint checks with safe fixes"
	@echo "  make type          Run ty type checking"
	@echo "  make import-lint   Run import-linter architecture contracts"
	@echo "  make test          Run the default test suite"
	@echo "  make quality       Run the local quality gate"
	@echo "  make pre-commit    Run all configured pre-commit hooks"
	@echo "  make deps-tree     Show the full dependency tree"
	@echo "  make deps-outdated Show outdated top-level dependencies"
	@echo "  make deps-audit    Audit dependencies for known vulnerabilities"

image:
	@set -eu; \
	version=$$(uv version --short); \
	image=sunward:v$$version; \
	docker buildx build --platform linux/amd64 --load -f deploy/Dockerfile \
		--label "org.opencontainers.image.version=$$version" -t "$$image" .; \
	installed=$$(docker run --rm --init --platform linux/amd64 --network none "$$image" \
		python -c 'from importlib.metadata import version; print(version("sunward"))'); \
	test "$$installed" = "$$version"; \
	docker run --rm --init --platform linux/amd64 --network none "$$image" sh -ec \
		'test -s web/dist/index.html && test -s web/dist/map.json && ls web/dist/assets/*.js >/dev/null'; \
	echo "Verified package and web assets in $$image"

deploy-bundle web-bundle:
	mkdir -p .tmp
	COPYFILE_DISABLE=1 tar -czf .tmp/sunward-web.tar.gz --exclude='__pycache__' \
		deploy/Dockerfile deploy/compose.yaml deploy/.env.example deploy/start.sh deploy/refresh.sh \
		.dockerignore .env.example DEPLOY.md README.md docs/configuration.md pyproject.toml uv.lock \
		src/sunward web/package.json web/package-lock.json web/index.html web/tsconfig.json web/src web/public

web: web/node_modules/.sunward-install
	npm --prefix web run build
	uv run sunward explore $(WEB_ARGS)

web/node_modules/.sunward-install: web/package.json web/package-lock.json
	npm --prefix web ci --no-audit --no-fund
	touch $@

format:
	uv run ruff format .

lint:
	uv run ruff check . --fix

type:
	uv run ty check src tests

import-lint:
	uv run lint-imports

test:
	uv run pytest

quality: lint format type import-lint test

pre-commit:
	uv run pre-commit run --all-files

deps-tree:
	uv tree --frozen

deps-outdated:
	uv tree --frozen --depth 1 --outdated

deps-audit:
	mkdir -p .tmp
	uv export --frozen --no-hashes --format requirements.txt -o .tmp/requirements-audit.txt
	uvx --from pip-audit pip-audit -r .tmp/requirements-audit.txt

apm-update:
	uvx --from apm-cli apm update --target agent-skills
