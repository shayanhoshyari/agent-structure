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
| AGENTS.md | What an agent needs to work in this folder, and which skills it gets. |
| SKILL.md | Guidance an agent loads on demand, including how to use a tool from outside its folder. |
| DESIGN.md | What developers need to understand and maintain the software: its architecture, important flows and behavioral contract. |
| README.md | An optional presentation for human readers. Nothing depends on it. |

Keep each rule in one place. A rule about a skill's subject that is true in every folder goes in
the skill. A rule true only in this folder goes in its AGENTS.md.

## Offering a skill

Say when to use a skill once, in its description. Then list the skill in the front matter of the
AGENTS.md whose folder needs it:

```yaml
---
extra-skills:
  # Repository rules
  - release  # version, tag and publish

  # Utilities
  - research
extra-mcp:
  - browser
---
```

- **Description**: when to use the skill, including rules true in every folder, such as "never
  curl the site". It covers its own skill only, not which other skill to use instead.
- **`extra-skills`**: which folders get the skill: this one and every folder below it. Use
  `extra-skills-claude` for a skill only Claude Code should get, such as one for something the
  other harnesses have built in.
- **Comments**: group a long list under short headings. Comment on a skill only when it is
  fundamental or its name isn't clear.
- **`extra-mcp`**: the same for MCP servers, which are defined in a tool's `mcp/` directory.
- **Mention under Guidelines**: only when it helps. Either the folder adds a rule of its own, or
  agents tend to skip the skill without the reminder.

## Dependencies

**Rely only on your dependencies.** Depend on the file that owns a rule when you may; otherwise
repeat the rule briefly. Never name a file in plain text to get around this.

**What creates a dependency:**

- A front matter entry, as above.
- A skill name in inline code. A skill's body names another skill only when a step uses it.
- A link to a SKILL.md or DESIGN.md.
- Nothing under Boundaries does: it is an index.
- An AGENTS.md is never a dependency: link to one only from Boundaries.

**Who may depend on a file directly**, set by its `visibility`:

- Omitted: only the owner's AGENTS.md and DESIGN.md (for a design, its adjoining AGENTS.md).
- A list of paths: exactly those. A folder below a listed guide gets the skill, but its own guide
  must be listed too before it names the skill.
- `public`: anyone. Only for skills many folders name, and never for a design.

**Inspecting dependencies:**

- `structure context FOLDER` lists what a folder depends on.
- `structure why FOLDER DEPENDENCY` shows the chain behind one dependency.
- `structure graph [FOLDER]` writes a diagram to `tmp/structure-graph.md`.

## Writing an AGENTS.md

A folder with its own conventions gets a handwritten `AGENTS.md`. Keep it short and describe how
things work today. Skip a separate `docs/` layer.

| Section | What goes here |
|---|---|
| Description | What the folder is for |
| Boundaries | What lives where and which skills own it. An open-ended list with one line per item moves to a sibling `BOUNDARIES.md` once it passes 20 lines, leaving a link. |
| Guidelines | Rules and formats that apply across tasks in this folder. Leave the section out when there are none. |

## Writing a skill

- It lives in its owner's `skills/<name>/` as a `SKILL.md` with `name` and `description` in the
  front matter, plus any supporting files and scripts. The name matches the directory. A
  repository can require a prefix through `[skills] prefix`.
- It gives a procedure, shared conventions or both.
- Call tool commands in `bin/` by name so the skill works across harnesses.
- State the working directory for its commands, and write examples from there.

## Writing a DESIGN.md

Write one on request, beside the code it describes. Only behavior stated in it is a contract: the
guarantees a caller or maintainer relies on, such as interfaces, inputs and outputs, state,
invariants and failure behavior. State constraints on the implementation only when the project
depends on them.

When the contract changes, update DESIGN.md first, then the code, then the skills and
user-facing documentation.

Leave out install instructions (setup docs), usage (the skill or README), and the alternatives,
rollout and decisions of a single change (its plan).

## Syncing

`structure sync` applies edits immediately. It generates the `CLAUDE.md` symlink beside each
AGENTS.md and the skill links in `.agents/skills/` and `.claude/skills`, all ignored by Git. Git
hooks also run it at pre-commit and after checkout, merge and rewrite.
