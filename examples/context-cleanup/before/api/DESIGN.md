---
visibility:
  - api/AGENTS.md
  - skills/demo-orders/SKILL.md
---
# Order service design

## Components

- HTTP handlers validate input and call the service layer. They hold no business rules.
- The service layer owns order state and is the only writer to the order tables.
- A worker sends confirmation emails and shipping updates from an outbox table.
- The `orders` command reads through the same service layer with a read-only role.

## Order states

- An order moves from `draft` to `placed` to `shipped` to `delivered`. It never moves back.
- A `placed` order can be cancelled until its first shipment is created.
- Every change of state writes an event with the actor, the time and the previous state.

## Placing an order

1. Reserve stock for every item, or fail without reserving any.
2. Authorize the payment for the full amount.
3. Write the order, its items and an outbox message in one transaction.
4. Capture the payment when the first shipment leaves.

- If step 3 fails, release the stock and void the authorization.
- Retrying with the same idempotency key returns the original order. Keys last 24 hours.

## Storage

- Orders are partitioned by month. Partitions older than two years are read-only.
- Amounts are stored as integer minor units with a currency code.
- Customer data is deleted on request; the order keeps an anonymous customer ID.

## Failure behavior

- A payment provider timeout leaves the order in `draft`, and a job retries it for 15 minutes.
- The worker delivers each message at least once, so receivers ignore repeated message IDs.
- Reads continue from a replica when the primary is down. Writes return a 503.

## API

- Errors carry a stable code and a readable message. Lists use `limit` and `cursor`.

## Command output

### Fields

An unknown value is `null`, never an error. Amounts are strings with a currency, such as
`"12.50 USD"`. Times are ISO 8601 in UTC.

- `show`: `{id, status, placed_at, customer, items, charges, shipments}`
- `search`: `{orders: [{id, status, placed_at, total}], next_cursor}`
- `export`: one `show` object per line
- `items`: `[{sku, title, quantity, price}]`
- `charges`: `{subtotal, shipping, tax, discount, total}`
- `shipments`: `[{carrier, tracking_id, status, delivered_at}]`
