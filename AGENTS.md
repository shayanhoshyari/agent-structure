# Description

Agent Structure checks repository-local guidance and maintains agent discovery links.
This repository is a read-only publication from a private monorepo.

# Boundaries

- [DESIGN.md](DESIGN.md) specifies the core contract.
- [README.md](README.md) explains installation and use.
- `src/structure/` and `bin/structure` implement the command.
- `tests/` contains core tests.
- `skills/` holds the standalone guidance conventions.
- `diagrams/` holds PlantUML sources and the SVGs rendered from them.
- `examples/` contains independent sample repositories; copy one before running it.

# Guidelines

Direct commits here are overwritten by the next publication; changes are made in the monorepo.
Use `structure-guidance` when arranging guides, skills and design documentation.
Run `make lint test` to validate changes.
