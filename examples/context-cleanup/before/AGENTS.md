---
extra-mcp:
  - demo-browser
---

# Description

An online store: an HTTP API, a web app and user documentation.

# Boundaries

- `api/`: the HTTP API and database.
- `web/`: the web app.
- `docs/`: the user documentation.

# Guidelines

- Keep changes small, and explain any change in behavior.
- Run the checks for the folders you touched before finishing.
- Never commit credentials or customer data.
- Use `demo-release` to prepare a release and `demo-orders` to look up order data.

## API

- Validate input at the handler and keep business rules in the service layer.
- Give every query a timeout, and never build SQL from strings.
- Log the request ID with every error. Do not log request bodies.
- Cover each endpoint with a success, a validation and a permission test.
- Use `demo-api-style` when changing an endpoint and `demo-db-migrations` when changing the schema.

## Web

- Fetch data in route loaders, not inside components.
- Keep server state out of the global store.
- Put every visible string in the translation files.
- Test behavior through the page, not component internals.
- Use `demo-ui-components` when changing a shared component, and check it in the browser.

## Documentation

- Edit pages under `guides/`. Pages under `reference/` are generated from the API schema.
- Add each new page to the navigation file.
- Run the link checker before finishing.
- Use `demo-writing` when writing or editing a page.
