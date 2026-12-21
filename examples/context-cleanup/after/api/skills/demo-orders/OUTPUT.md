# Output fields

An unknown value is `null`, never an error. Amounts are strings with a currency, such as
`"12.50 USD"`. Times are ISO 8601 in UTC.

- `show`: `{id, status, placed_at, customer, items, charges, shipments}`
- `search`: `{orders: [{id, status, placed_at, total}], next_cursor}`
- `export`: one `show` object per line
- `items`: `[{sku, title, quantity, price}]`
- `charges`: `{subtotal, shipping, tax, discount, total}`
- `shipments`: `[{carrier, tracking_id, status, delivered_at}]`
