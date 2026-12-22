# Agent Structure design

Agent Structure checks how guides, skills, designs and MCP servers in a Git repository depend on each
other, then generates the links and configuration that agent harnesses read. This document is the
contract for the `structure` command. The [README](README.md) covers installation and use.

## Overview

![Guidance, MCP server definitions, executables and settings feed the dependency graph, which produces reports, generated files and diagrams.](diagrams/overview.svg)

<!-- Drawn from diagrams/overview.puml. Render it again with PlantUML after a change. -->

- Sources are handwritten. Everything else is derived from them and can be regenerated.
- The graph is rebuilt on every run and never saved.
- Invalid settings or guidance stop a sync before it changes any generated file.
- Each agent harness loads the guides from the repository root down to the session's folder.
  Structure supplies the skills and MCP servers those guides depend on.

## Sources

Commands read regular files in the Git working tree that are tracked or unignored.

| Source | Location | Requirements |
|---|---|---|
| Guide | `AGENTS.md` in any folder | One Description section, then optional Boundaries and Guidelines, in that order. No other top-level headings. |
| Skill | `<owner>/skills/<name>/SKILL.md` | Front matter `name`, unique and equal to the directory name, and `description`. Other Markdown in the directory belongs to the skill. |
| Design | `DESIGN.md` in any folder | None |
| MCP server | `<owner>/mcp/<name>.json` | Unique name. Either a stdio `command` with optional `args` and `env`, or a Streamable HTTP `url` with `type: http`. |

### Settings

`structure.toml` at the repository root is optional, and so is every setting in it.

| Setting | Effect |
|---|---|
| `[skills] prefix` | Inline code that starts with the prefix must name a skill. The bare prefix is allowed as text. |
| `[mcp] prefix` | Every MCP server name must start with the prefix. |
| `[binaries] directories` | Path patterns of folders whose executables become commands. No default. |
| `[guidance] exclude` | Path patterns of trees left out of discovery and link management, in the working tree and the index. |
| `[guidance] submodules` | Include direct submodules. Default false. See [Submodules](#submodules). |

Patterns are relative to the repository root.

## Dependencies

[`structure-guidance`](skills/structure-guidance/SKILL.md) explains the guidance model and how to
arrange files with it. This section defines what the tool enforces.

### What creates a dependency

| Reference | Result |
|---|---|
| Skill name in inline code | Depends on the skill |
| Link to a SKILL.md or DESIGN.md | Depends on that file |
| `extra-skills` or `extra-mcp` in a guide's front matter | Depends on each named skill or MCP server |
| `extra-skills-claude` in a guide's front matter | Depends on each named skill, for Claude Code only |
| Anything under a guide's Boundaries | None, it is an index |
| Fenced code, comments, a skill mentioning itself | None |
| Link to an AGENTS.md outside a guide's Boundaries | Error, a guide is never a dependency |

- References in any Markdown file of a skill count as the skill's.
- Dependencies are transitive, and a folder inherits those of its ancestor guides.
- A skill reached only through `extra-skills-claude` is Claude-only. One the same guide also reaches
  another way is shared. MCP servers go to every harness either way.

### Who may depend on what

`visibility` lists the files allowed to depend on a skill, design or MCP server directly. It goes
in the front matter of a skill or design, and in the JSON of an MCP server.

| `visibility` | Who may depend on it directly |
|---|---|
| Omitted, skill or MCP server | `<owner>/AGENTS.md` and `<owner>/DESIGN.md` |
| Omitted, design | The AGENTS.md beside it |
| List of paths | Exactly those files. An empty list allows none. |
| `public` | Anyone. An error on a design. |

- Listed paths are exact, relative to the repository root, and name existing guidance files.
- The file containing the reference must be allowed, including a skill's supporting Markdown.
- Only direct dependencies are checked. An allowed dependency can be passed on.
- Visibility governs dependencies. Anyone can still read the file.

### Errors

Each of these fails validation, in unused skills, designs and MCP servers too. Guidance errors
name the source path and line.

- An unknown name, a missing linked file or a duplicate definition.
- A dependency that `visibility` does not allow, or a dependency cycle.
- Malformed or unclosed front matter, a repeated `extra-skills`, `extra-skills-claude` or
  `extra-mcp` key, or a value that is not a list of nonempty names.

Other links and headings are not checked.

## Generated files

`structure sync` writes these files. Git should ignore all of them.

| Generated | Content |
|---|---|
| `CLAUDE.md` beside each guide | Link to its AGENTS.md |
| `.agents/skills/<name>` in each guided folder | Link to each shared skill the guide depends on |
| `.claude/skills` in the same folder | Link to `.agents/skills`. With Claude-only skills, a real folder with a link to each shared and Claude-only skill. |
| `.agents/bin/<command>` at the root | Link to each executable directly inside a `[binaries]` folder. Duplicate names are errors. |
| `.mcp.json` | MCP servers for Claude Code |
| `.codex/config.toml` | MCP servers for Codex |
| `.agents/mcp_config.json` | MCP servers for Antigravity |
| `.structure-links.json`, `.structure-mcp.json` at the root | Ownership records: which links and MCP entries structure created |

- Links are relative, and work only for sessions started inside the checkout.
- MCP entries omit `visibility`. A bare command that matches a repository executable becomes its
  absolute path.
- Project trust and server authentication stay with the harness.

### Ownership

Structure changes only what its ownership records say it created.

| Found at a generated location | What sync does |
|---|---|
| Nothing | Creates it |
| Exactly the wanted link or MCP entry | Adopts it into the record |
| A recorded link or entry, unmodified | Updates it, or removes it when no longer needed |
| A recorded link or entry, modified since | Error |
| A different, unrecorded link or entry | Error |
| A real file where a link belongs | Error |
| An unrecorded extra link in a managed discovery folder | Error |
| Unrelated links, files and MCP settings | Leaves them alone |

An MCP file that structure created is removed once its last entry goes and nothing else is in it.

## Commands

Every command exits nonzero on errors.

| Command | What it does |
|---|---|
| `structure check` | Validates the guidance and generated files. Changes nothing. |
| `structure sync` | Validates, then updates the generated files. |
| `structure hook` | Syncs the working tree, then validates the staged files. See [Git hooks](#git-hooks). |
| `structure install-hook` | Installs the Git hooks. Refuses to replace different existing hooks. |
| `structure context [FOLDER]` | Lists the guides, skills and MCP servers that apply to a folder. Claude-only skills start with `claude:`. |
| `structure context [FOLDER] --sizes` | Reports what that guidance costs in bytes and tokens, at 4 bytes per token. Guides and skill descriptions load every session; each SKILL.md loads on use. |
| `structure why FOLDER DEPENDENCY` | Shows the chain of references behind a dependency. |
| `structure graph [FOLDER]` | Writes a dependency diagram as a Markdown file and prints its path. |

`structure graph` details:

- `--format` is `plantuml` (default) or `mermaid`. The same sources always give the same diagram.
- `-o FILE.md` is relative to the current directory. The default is `tmp/structure-graph.md` at the
  repository root. Parent folders are created and an existing file is replaced.
- Without a folder it shows everything. With one it shows the guides that apply there and all they
  depend on.
- Arrows are direct dependencies. Labeled arrows connect a guide to its nearest ancestor guide.
- PlantUML output reads left to right: the outermost guide, then the guides nested inside it, then
  designs, skills and MCP servers. Mermaid chooses its own positions.
- An invalid graph leaves an existing output file untouched.

## Git hooks

| Hook | What it does |
|---|---|
| pre-commit | Runs `structure hook`. |
| post-checkout, post-merge, post-rewrite | Run `structure sync`. A failure prints the errors and the retry command, but the Git operation still succeeds. |

`structure hook` validates what will be committed:

- It exports the Git index to a temporary folder, keeping file modes and symlinks, and regenerates
  the outputs there.
- Every dependency must resolve from staged files. One that exists only in the working tree is
  reported as missing.
- Skill names from the working tree or HEAD still count as references, so deleting a skill that is
  still mentioned is caught.
- It never changes the index.

## Submodules

With `[guidance] submodules = true`, files in direct submodules join the parent's graph and
generated links.

- Included submodules must be initialized. Excluded ones need not be.
- Nested submodules and symlinks are not followed.
- `structure hook` picks submodules from the parent's staged settings and index, then reads their
  files as they are on disk, whatever commit is pinned.
- Structure never fetches or checks out a submodule.
