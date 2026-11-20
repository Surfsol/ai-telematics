# Data

Clocks in these files are UTC. The ticket times are America/Sao_Paulo, which is UTC−3 on this date. 11:02 UTC is 08:02 in Sao Paulo.

`account_id` is the account stamped on a position by the device. The customer map shows a position only when that stamp equals the customer's account. See `customer_map.sql`.

`devices.account_id` is the account on the device record at export time, 2026-11-16 12:30 UTC. `last_seen_utc` is the time of the latest stored position for that device, in any account.

`devices.status` is `installed` or `in_stock`. An in-stock device is on a shelf and is not powered.

| File | What it is |
| --- | --- |
| `devices.csv` | Trucks, the spare, firmware, account, last position time |
| `positions.csv` | Raw positions stored by ingest |
| `customer-map.csv` | Rows the customer map returned for `acct_norte` in this window |
| `customer_map.sql` | How that map chooses rows |
| `ingest.log` | HTTP result for each `POST /v1/ingest` |
| `device-DEV-4418.log` | Trace from the device in truck 1842 |
| `device-DEV-4417.log` | Trace from the device in truck 1841 |
| `config-changes.csv` | Config pushes and the device's ack |
| `webhooks.jsonl` | Deliveries to the customer's transport system |
| `firmware-4.2.1.md` | Note shipped with firmware 4.2.1 |
| `previous-ticket.md` | The October visit for this same truck |
