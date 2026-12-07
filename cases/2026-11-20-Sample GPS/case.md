# Sample GPS

date: 2026-11-20
file_zone: UTC
customer_zone: America/Sao_Paulo

## Requirements

Norte Logistica uses account acct_norte. A position shows on their map only when the account stamped on that position is acct_norte. Ingest must accept a position from an installed, powered device and store it. A config push must change the device named in the job, and that device must ack. An in-stock device is on the shelf and is not powered. Clocks in the files are UTC. The customer reports times in America/Sao_Paulo, which is UTC−3 on this date.

## Customer issue

On 16 Nov 2026, about 08:02 in Sao Paulo, truck 1842, plate BRA2E19, dropped off the Norte Logistica map and did not return. The truck was driving. Truck 1841, plate BRA2E18, stayed on the map. The device in 1842 is DEV-4418. It was installed on 12 Oct 2026 after the previous device, DEV-3901, was removed, and 1842 had stayed on the map through 15 Nov 2026.

## Devices and connections

```mermaid
flowchart LR
  Truck1842["Truck 1842\nDEV-4418"] -->|"wireless"| Server["Server\ningest"]
  Truck1841["Truck 1841\nDEV-4417"] -->|"wireless"| Server
  Server -->|"webhook"| TMS["Customer TMS"]
  Spare["DEV-4419\non the shelf"]
  linkStyle 0 stroke:#ef6c00,stroke-width:2px
  linkStyle 1 stroke:#ef6c00,stroke-width:2px
```

## Steps


## Point 1

status: functioning
peer_same: no

GPS fix

## Definition 1

A fix is a device position the receiver marks valid.

## Hops 1


## Functioning 1

- device-DEV-4418.log through the window has sats=11, fix=valid, and ignition=on.
- positions.csv keeps a moving lat/lon and speed 41 for DEV-4418.

## Failed 1


## Peer 1


## Sequence 1


## To confirm 1


## Point 2

status: functioning
peer_same: no

Uplink

## Definition 2

An uplink is that device sending the position to ingest.

## Hops 2


## Functioning 2

- device-DEV-4418.log shows uplink POST /v1/ingest result=202 each minute in the window.

## Failed 2


## Peer 2


## Sequence 2


## To confirm 2


## Point 3

status: functioning
peer_same: no

Ingest

## Definition 3

Ingest accepts the position and stores it.

## Hops 3


## Functioning 3

- ingest.log returns status=202 for DEV-4418 through the window.
- positions.csv keeps those rows.

## Failed 3


## Peer 3


## Sequence 3


## To confirm 3


## Point 4

status: changed
peer_same: no

Account stamp

## Definition 4

The account stamp is the account id on the stored position, and the customer map uses it to decide which positions to show.

## Hops 4

GPS fix
Uplink
Ingest

## Functioning 4

- positions.csv stamps DEV-4418 acct_norte through 2026-11-16T11:02:05Z, and customer-map.csv includes 1842 at that time. 11:02 UTC is 08:02 in the customer zone.
- Unit 1841, DEV-4417, remains acct_norte and stays on the map.

## Failed 4

- config-changes.csv at 2026-11-16T11:02:38Z records job cfg-7741 by r.almeida.
- The comment is "move spare DEV-4419 to staging".
- The row changes device DEV-4418, field account_id, from acct_norte to acct_norte_staging, and the device acked.
- device-DEV-4418.log at 2026-11-16T11:02:40Z applies that job: account_id old acct_norte, new acct_norte_staging, ack ok.
- The 11:02:05Z uplink is still acct_norte.
- The 11:03:05Z uplink is acct_norte_staging.
- positions.csv shows DEV-4418 stamped acct_norte_staging at 11:03:05Z.
- customer-map.csv does not have 1842 from 11:03:05Z on.
- devices.csv lists DEV-4419 as in_stock, with no account and no last_seen.

## Peer 4

Truck 1841, DEV-4417, stayed acct_norte and stayed on the map.

## Sequence 4

```mermaid
flowchart TD
  Job["cfg-7741 at 11:02:38 UTC"] --> Wrote["Writes DEV-4418, not spare DEV-4419"]
  Wrote --> Account["acct_norte becomes acct_norte_staging, acked"]
  Account --> Stamp["11:03 UTC position stamped acct_norte_staging"]
  Stamp --> Off["Norte map keeps only acct_norte, so 1842 leaves"]
  Stay["DEV-4417 stays acct_norte"] --> On["1841 stays on the map"]
  Gps["GPS still valid, ignition on"] --> Ingest["Ingest still returns 202"]
  Ingest --> Stored["Position is still stored"]
  Stored -.-> Web["TMS webhook 401 for both units the whole window"]
```

## To confirm 4

Restore DEV-4418 account_id to acct_norte and confirm the next position stamp and a map row for 1842.

## Point 5

status: failed
peer_same: yes

Webhook

## Definition 5

A webhook is a delivery of a stored position to the customer's transport system.

## Hops 5

Ingest

## Functioning 5


## Failed 5

- webhooks.jsonl returns status 401 and body "invalid bearer" for DEV-4418 and DEV-4417 across the window, including before 11:02 UTC.

## Peer 5

Truck 1841, DEV-4417, has the same 401 for the whole window.

## Sequence 5

```mermaid
flowchart TD
  Before["401 for 1842 and 1841 before 11:02 UTC"] --> After["401 for both after 11:02 UTC"]
```

## To confirm 5


## Tables

