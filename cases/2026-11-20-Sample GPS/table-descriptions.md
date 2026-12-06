# Tables

## config-changes.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\config-changes.csv

Config pushes and the device ack. The clock is UTC. The job comment names the intended device. `device_id` is the device whose field actually changed.

## customer-map.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\customer-map.csv

Rows the Norte Logistica map returned for `acct_norte` in this window. A position is included only when its stamped account is `acct_norte`.

## device-DEV-4417.log
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\device-DEV-4417.log

Trace from DEV-4417, installed in unit 1841, plate BRA2E18. The clock is UTC. Each minute has a GPS fix line and the uplink result to ingest.

## device-DEV-4418.log
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\device-DEV-4418.log

Trace from DEV-4418, installed in unit 1842, plate BRA2E19. The clock is UTC. Each minute has a GPS fix line and the uplink result to ingest.

## devices.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\devices.csv

Trucks and the spare at export time, 2026-11-16 12:30 UTC. `account_id` is the account on the device record then. `status` is `installed` or `in_stock`. An in-stock device is on the shelf and is not powered. `last_seen_utc` is the latest stored position for that device, in any account.

## ingest.log
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\ingest.log

The HTTP result for each `POST /v1/ingest`. The clock is UTC. `status=202` means ingest accepted the position.

## positions.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\positions.csv

Raw positions stored by ingest. The clock is UTC. `account_id` is the account the device stamped on that position.

## webhooks.jsonl
path: C:\Users\surf\Documents\projects\ai-telematics\cases\2026-11-20-Sample GPS\data\webhooks.jsonl

Deliveries of positions to the customer's transport system. The clock is UTC. One JSON object per attempt. `status` 401 and `body` "invalid bearer" means the transport system rejected the token.
