# Context cleanup example

`before/` and `after/` are two versions of the guidance for a small online store with an API, a
web app and documentation. There is no application code to run.

The graphs are the output of `structure graph`, rendered with PlantUML. Read them from left to
right: the root guide, the guide of each folder, then the designs, skills and MCP servers they use.

## Before

![The root guide depends on every skill and the MCP server, and the orders skill depends on the API design](before.svg)

- **The root guide holds everything.** It has everyone's rules and names every skill, so a
  documentation session also loads the database rules.
- **A usage skill depends on a design.** `demo-orders` explains a command, but links to
  `api/DESIGN.md` for its output fields. Looking up an order means reading about storage, payments
  and failure handling.

## After

![Each folder guide depends on its own skills, and the API design depends on the orders skill](after.svg)

- **Each folder owns its rules, skills and MCP server.** The root keeps the shared rules and the two
  skills that are useful everywhere.
- **The arrow between the skill and the design is reversed.** The output fields moved to
  [OUTPUT.md](after/api/skills/demo-orders/OUTPUT.md) beside the skill. The design points to them as
  part of its contract.
- **The design reuses the API style skill** instead of repeating its rules.

## What it saves

Guidance loaded in every session, from `structure context FOLDER --sizes`:

| Session | Before | After | Skills offered | MCP servers |
| --- | ---: | ---: | --- | --- |
| Root | 528 tokens | 163 tokens | 6 → 2 | 1 → 0 |
| `api/` | 558 tokens | 339 tokens | 6 → 4 | 1 → 0 |
| `web/` | 535 tokens | 286 tokens | 6 → 3 | 1 → 1 |
| `docs/` | 537 tokens | 263 tokens | 6 → 3 | 1 → 0 |

Looking up an order, with the skill and the file it links to for output fields:

| | Files read | Tokens |
| --- | --- | ---: |
| Before | `SKILL.md`, `api/DESIGN.md` | 726 |
| After | `SKILL.md`, `OUTPUT.md` | 296 |

Tokens are estimated at four bytes each. MCP tool definitions and the rest of the model prompt are
not counted.

## Cycles are errors

Suppose the design pointed to the skill, but the skill still linked back to the design. Neither
could be read without the other. `structure check` rejects that, even when `visibility` allows both
links:

```text
api/DESIGN.md:49: dependency cycle: AGENTS.md -> api/skills/demo-orders/SKILL.md -> api/DESIGN.md -> api/skills/demo-orders/SKILL.md
```

## Try it

Copy a version outside this checkout and make it its own Git repository:

```sh
cp -R examples/context-cleanup/after /tmp/store-after
cp .gitignore /tmp/store-after/
cd /tmp/store-after
git init
structure sync
structure context api --sizes
structure why api demo-api-style
structure graph
```

`structure graph` writes `tmp/structure-graph.md` with a PlantUML diagram. Use `--format mermaid` for
one that GitHub renders. Repeat with `before` to compare.
