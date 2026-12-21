# Description

The HTTP API and database.

# Guidelines

- Validate input at the handler and keep business rules in the service layer.
- Give every query a timeout, and never build SQL from strings.
- Log the request ID with every error. Do not log request bodies.
- Cover each endpoint with a success, a validation and a permission test.
- Read [DESIGN.md](DESIGN.md) before changing the order service.
- Use `demo-db-migrations` when changing the schema.
