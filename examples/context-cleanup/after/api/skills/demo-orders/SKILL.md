---
visibility:
  - AGENTS.md
  - api/DESIGN.md
name: demo-orders
description: "Look up, search and export store orders from the command line. Use when a task needs order data."
---

# Orders

`orders` reads the store's orders and prints JSON. It is read-only.

```sh
orders show ORDER_ID
orders search "blue mug" --status placed --limit 20
orders export --since 2026-01-01 --until 2026-02-01
```

- Dates are in UTC, and `--until` is exclusive.
- `search` returns the newest orders first. Pass `--cursor` to get the next page.
- Exit status 2 means the order does not exist; 3 means sign in again with `orders login`.
- See [output fields](OUTPUT.md) for every field of every command.
