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
