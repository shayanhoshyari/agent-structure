# Agent Structure

Keep the instructions an agent needs close to the work, and load procedures only when needed.
Agent Structure checks the connections between guides, skills, designs and MCP servers, then
creates the discovery links and configuration used by your agent tools.

A growing root guide is easy to forget and expensive to load in every session. Split shared
rules from local rules, move occasional procedures into skills, and use the dependency graph
to see what each folder receives.

![AGENTS.md points to procedure and reference skills. Procedures use content and code. DESIGN.md describes the code and points to reference skills.](skills/structure-guidance/wiring.svg)

`AGENTS.md` supplies the rules for a folder. Skills supply procedures and references on demand.
`DESIGN.md` records the software contract. A README explains the project to people. The public
[guidance skill](skills/structure-guidance/SKILL.md) explains how to arrange these files.

## Example

The [context cleanup example](examples/context-cleanup/README.md) takes a small online store whose
root guide has collected everything, and moves each rule and skill to the folder that uses it. It
shows the dependency graphs and measured context costs before and after.

## Install

With Python 3.11+ and [uv](https://docs.astral.sh/uv/), install from this repository:

```sh
uv tool install git+https://github.com/shayanhoshyari/agent-structure.git
```

From the Git repository you want to manage, run:

```sh
structure sync
structure install-hook
structure check
```

Hook installation refuses to replace existing hooks. Repositories with custom hooks can call
`structure hook` before a commit and `structure sync` after checkout, merge and rewrite.

## Configure a repository

Write an `AGENTS.md` with a `# Description` heading and optional `# Boundaries` and
`# Guidelines` headings. Skills live at `<owner>/skills/<name>/SKILL.md` with YAML `name` and
`description` fields. Reference a skill in inline code in a guide to declare a dependency.
Use `visibility: public` on a skill that any guide may use. Guide references under Boundaries
only form an index.

Optional settings live in `structure.toml` at the Git repository root:

```toml
[skills]
prefix = "my-"

[binaries]
directories = ["tools/*/bin"]

[guidance]
exclude = ["**/archive"]
```

Ignore generated paths in Git, using this repository's [.gitignore](.gitignore) as a starting
point. Sync records ownership in `.structure-links.json` and `.structure-mcp.json` and refuses
to overwrite conflicting handwritten files or modified managed entries.

## Commands

- `structure check` validates guidance and generated files without changing them.
- `structure sync` validates and updates generated links and MCP configuration.
- `structure hook` reconciles the working tree and validates staged parent sources.
- `structure context [FOLDER]` shows applicable guidance and inherited dependencies.
- `structure context [FOLDER] --sizes` estimates guidance token costs.
- `structure why FOLDER DEPENDENCY` traces a dependency.
- `structure graph [FOLDER] --format mermaid -o graph.md` writes a dependency diagram.

See [DESIGN.md](DESIGN.md) for the contract. For development, run `make lint test`.
This repository is published from a private monorepo, so direct commits here are overwritten.

## Optional submodules

Set `[guidance] submodules = true` to include initialized direct submodules. Discovery defaults
to false. Pre-commit reads their current files, including untracked, unignored files, using the
parent’s staged settings; it does not validate pinned submodule commits.
