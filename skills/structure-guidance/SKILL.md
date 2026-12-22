---
name: structure-guidance
description: Arrange guidance across AGENTS.md, skills, DESIGN.md and README, or add and move skills in a repository managed by Agent Structure.
visibility: public
---

# AGENTS.md, skills and DESIGN.md

Use consistency to eliminate instructions.

Write so a person can skim it: plain words, one idea per bullet, the rule before the reason.
If a human cannot follow it at a glance, an agent will not either.

## Wiring

![AGENTS.md points to procedure and reference skills. Procedures use content and code. DESIGN.md describes the code and points to reference skills.](wiring.svg)

<!-- Drawn from wiring.puml. Render it again with PlantUML after a change. -->

## What goes where

| File | Purpose |
|---|---|
| AGENTS.md | What an agent needs to work in this folder. Points to relevant skills. |
| SKILL.md | Guidance an agent loads on demand, including how to use a tool from outside its folder. |
| DESIGN.md | What developers need to understand and maintain the software, including its architecture, important flows and behavioral contract. |
| README.md | An optional presentation for human readers. Nothing depends on it. |

For tools, SKILL.md explains how to use the tool. DESIGN.md explains how to develop it.

## Dependencies

**Rely only on your dependencies.** Keep each rule in one place. Depend on the file that owns it
when you may; otherwise repeat the rule briefly. Never name a file in plain text to get around
this.

**What creates a dependency:**

- A skill name in inline code creates a dependency on the skill.
- A link to a SKILL.md or DESIGN.md creates a dependency on that file.
- Anything under Boundaries is an index and creates none.
- An AGENTS.md is never a dependency: link to one only from Boundaries.

A folder also loads what its parent guides depend on. Visibility does not pass down: a child
guide that names a skill itself must be listed in that skill's `visibility`.

**Who may depend on it directly**, set by `visibility`:

- Omitted: only the owner's AGENTS.md and DESIGN.md (for a design, its adjoining AGENTS.md).
- A list of paths: exactly those.
- `public`: anyone. Not allowed on a design.

A skill the root AGENTS.md names lists `AGENTS.md`. Use `public` only for skills many folders
name.

**Inspecting dependencies:**

- `structure context FOLDER` lists what a folder depends on.
- `structure why FOLDER DEPENDENCY` shows the chain behind one dependency.
- `structure graph [FOLDER] --format plantuml|mermaid [-o FILE.md]` writes a dependency diagram,
  by default to the repo's `tmp/structure-graph.md`.

## Writing an AGENTS.md

A folder with its own conventions gets a handwritten `AGENTS.md`. Structure generates the
ignored sibling `CLAUDE.md` symlink. Keep it short and describe how things work today. Skip a
separate `docs/` layer.

| Section | What goes here |
|---|---|
| Description | What the folder is for |
| Boundaries | What lives where and which skills own it. If it lists one line per item of an open-ended set and passes 20 lines, it moves to a sibling `BOUNDARIES.md`, and this section becomes one line linking there. |
| Guidelines | Rules and formats that apply across tasks in this folder |

A guide depends on the skills its folder offers, in one of two ways:

- Name it in inline code under Guidelines and say when to use it. Do this when the folder has
  something to add to the skill's own description.
- List it in the guide’s YAML front matter when the description says enough, such as a
  reference whose description explains when to use it:

  ```yaml
  ---
  extra-skills:
    - research
    - release
  extra-mcp:
    - browser
  ---
  ```

A skill that only Claude Code should get goes under `extra-skills-claude` instead, such as one for
something the other harnesses have built in.

MCP servers use the `extra-mcp` front matter list. Their definitions live in a tool’s
`mcp/` directory.

## Writing a skill

- A skill lives in its owner's `skills/<name>/` directory as a plain `SKILL.md` with `name` and
  `description` in the frontmatter, plus any supporting files. The name
  matches the directory name. A repository can require a prefix through `[skills] prefix`. Say when to load the skill in its description. A skill can give a
  procedure, shared conventions or both.
- Call tool commands in `bin/` by name so the skill works across harnesses.
- State the working directory for a skill’s commands. Keep supporting
  scripts with the skill and write command examples from that root.

## Writing a DESIGN.md

Write one on request. Put `DESIGN.md` beside the code it describes. Only behavior stated in it is
a contract. Write the guarantees a caller or maintainer relies on, such as interfaces, inputs and
outputs, state, invariants and failure behavior where any of those matter. State constraints on
the implementation when the project depends on them. Keep usage references in the skill.

When changing the contract, update DESIGN.md first, then the code, then the skills
and user-facing documentation.

Put install instructions in setup docs, usage guidance in the skill or README, and alternatives,
rollout steps and decisions for a single change in its plan. Describe implementation details in
code unless callers depend on them.

## Syncing

The skills a folder depends on are linked into its `.agents/skills/` and exposed through
`.claude/skills`, which also holds any Claude-only skills. Git ignores these links. Run `structure sync` to apply edits immediately.
Git hooks reconcile generated outputs at pre-commit and after checkout, merge and rewrite.
