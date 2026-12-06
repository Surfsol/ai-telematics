# Sample GPS

date: 2026-11-20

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

## Sequence of events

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

## Steps


## Theory 1

outcome: open

Truck 1842 left the Norte map because job cfg-7741 changed DEV-4418 from acct_norte to acct_norte_staging. The map shows a position only when its stamp is acct_norte. The job comment named spare DEV-4419, which was on the shelf and not powered.

## Proves 1

config-changes.csv at 2026-11-16T11:02:38Z records job cfg-7741 by r.almeida. The comment is "move spare DEV-4419 to staging". The row changes device DEV-4418, field account_id, from acct_norte to acct_norte_staging, and the device acked.

device-DEV-4418.log at 2026-11-16T11:02:40Z applies that job: account_id old acct_norte, new acct_norte_staging, ack ok. The 11:02:05Z uplink is still acct_norte. The 11:03:05Z uplink is acct_norte_staging, with a valid fix, 11 satellites, and ignition on.

positions.csv shows DEV-4418 stamped acct_norte at 11:02:05Z and acct_norte_staging at 11:03:05Z. customer-map.csv still has 1842 at 11:02:05Z and does not have 1842 from 11:03:05Z on. Unit 1841, DEV-4417, remains on the map with stamp acct_norte.

devices.csv lists DEV-4418 as installed on unit 1842. DEV-4419 is in_stock, with no account and no last_seen. ingest.log at 11:03:05Z returns 202 for DEV-4418 with account acct_norte_staging, so the position was stored. 11:02 UTC is 08:02 in Sao Paulo.

## Disproves 1



## Tables

