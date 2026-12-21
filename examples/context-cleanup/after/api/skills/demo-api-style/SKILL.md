---
name: demo-api-style
description: "Conventions for HTTP endpoints: naming, errors, pagination and compatibility. Use when adding or changing an endpoint."
---

# API style

- Name resources with plural nouns: `/orders`, `/orders/{id}/items`.
- Return errors as `{"code": ..., "message": ...}` with a stable code and a readable message.
- Paginate every list with `limit` and `cursor`. The default limit is 50.
- Accept an idempotency key on every request that creates something.
- Add fields freely. Removing or renaming one needs a new API version.
