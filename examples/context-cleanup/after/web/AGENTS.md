---
extra-mcp:
  - demo-browser
---

# Description

The web app.

# Guidelines

- Fetch data in route loaders, not inside components.
- Keep server state out of the global store.
- Put every visible string in the translation files.
- Test behavior through the page, not component internals.
- Use `demo-ui-components` when changing a shared component, and check it in the browser.
