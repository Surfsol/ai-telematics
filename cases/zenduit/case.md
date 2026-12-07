# ZD-2026-18472

date: 2026-12-07
file_zone: UTC
customer_zone: America/New_York

## Requirements

Northstar Commercial Services, account ZD-004819, has Enterprise Fleet Monitoring. The account is active, with 86 devices. A moving vehicle reports a GPS position about every 60 seconds. Ignition reporting is on. Geofence notifications are on. Webhook delivery to the Northstar Dispatch Portal is on, API version 2.8. Dispatch uses the live map. A vehicle that is moving and working belongs on that map at the place the driver is now.

## Customer issue

Ticket ZD-2026-18472 was received Monday 7 Dec 2026 at 06:14 Eastern from Melissa Grant, Fleet Operations Manager. Since Friday afternoon, several service vehicles have shown incorrect locations in Zenduit. Dispatch sees vehicles sitting at places they left hours ago. Some vehicles disappear from the live map and later reappear somewhere else. Drivers confirm they are moving and working. Yesterday a supervisor sent a technician to the wrong job because the vehicle still appeared parked at the previous one. About 12 to 15 vehicles are affected, and the number changes through the day. Two devices were restarted: one started reporting again, and one did not. The map screenshot named in the ticket, dispatch_map_issue_1206.png, is not in the packet.

Vehicles named on the ticket: NS-214, NS-219, NS-227, NS-231, NS-244, NS-251, NS-260, NS-271.

## Previous issues and fixes

ZD-2026-16103 opened 19 Nov 2026 and closed 21 Nov 2026. Daniel Ruiz reported that after three devices were moved between vehicles, the dashboard still showed the old vehicle. The vehicles were NS-214 (ZD-TM-883104), NS-219 (ZD-TM-883109), and NS-227 (ZD-TM-883116). The recorded work was a power cycle and a portal refresh. The customer said the assignments looked correct, and the ticket was closed as configuration updated. The assignment values were not checked in the downstream API.

## Devices and connections

```mermaid
flowchart LR
  Named["NS-214 NS-219 NS-227 NS-231\nNS-244 NS-251 NS-260 NS-271"]
  Tm4g["TM-4G on each vehicle\nGPS and ignition"]
  Lte["Northstar-LTE"]
  Zenduit["Zenduit live map"]
  Portal["Northstar Dispatch Portal"]
  Fleet["Other 78 vehicles\nnot in this packet"]
  Named --> Tm4g
  Tm4g -->|"wireless"| Lte
  Lte --> Zenduit
  Zenduit -->|"webhook"| Portal
  Fleet -.-> Lte
```

## Normalization

Clocks. The file clock is UTC. The customer clock is America/New_York. GPS lines, webhook timestamp_utc, cellular event lines, and the engineering alert generated_at are UTC instants ending in Z. Inventory last_heartbeat is already Eastern and the value says EST. The maintenance log has a date and no time. The ticket is Eastern. A value that already says EST is not converted as if it were UTC.

Subject. The vehicle id is vehicle_id in the inventory, cellular diagnostics, webhook deliveries, and maintenance log. The GPS log calls that same id DEVICE, and the cellular event log writes it as device=. The inventory serial is ZD-TM- plus the number. The GPS log prints SERIAL as that number alone, so ZD-TM-883104 and SERIAL 883104 are the same device. current_vehicle_assignment matches the vehicle id on each inventory row. Account ZD-004819 is only on the account file.

Not in the packet. There is no plate.

## Steps


## Point 1

status: changed
peer_same: no

GPS fix

## Definition 1

A fix is a device position the receiver marks valid.

## Hops 1


## Functioning 1

- 05_gps_telemetry.log: At 05:12 Eastern NS-214 has sats=11 and a coordinate.
- 05_gps_telemetry.log: NS-214 at 05:19 Eastern is about 4 km away, with sats=9 and speed 41 km/h.
- 05_gps_telemetry.log: NS-227 at 23:10 Eastern has gps_fix=valid.
- 05_gps_telemetry.log: NS-227 at 23:13 Eastern has gps_fix=valid at a new coordinate.

## Failed 1

- 05_gps_telemetry.log: NS-214 at 05:14 Eastern reports speed 34 km/h while the coordinate barely changes.
- 05_gps_telemetry.log: NS-214 at 05:15 and 05:16 Eastern has sats=0 and repeats that same coordinate.
- 05_gps_telemetry.log: NS-219 position lines from 05:30 Eastern have speed and satellites and no lat or lon.
- 05_gps_telemetry.log: NS-227 at 23:11 and 23:12 Eastern has gps_fix=invalid and repeats 26.1192, -80.1421.

## Peer 1


## Causes 1

An invalid fix kept the last coordinate.
A position line has speed and no coordinates.
A speed was reported while the coordinate stayed still.

## Sequence 1

```mermaid
flowchart TD
  Valid["NS-214 sats=11 at 05:12 Eastern"] --> Hold["05:15 Eastern sats=0, same coordinate"]
  Hold --> Move["05:19 Eastern a new coordinate, sats=9"]
  Fix["NS-227 valid at 23:10 Eastern"] --> Repeat["23:11 Eastern invalid, same coordinate"]
  Repeat --> New["23:13 Eastern valid at a new coordinate"]
```

## To confirm 1

Compare the next valid fix for NS-214 and NS-227 with the coordinate the live map is still showing.

## Point 2

status: changed
peer_same: no

Cellular session

## Definition 2

A cellular session is the device data link on Northstar-LTE.

## Hops 2


## Functioning 2

- 06_cellular_diagnostics.csv: NS-214, NS-227, NS-231, and NS-260 are active.
- 06b_cellular_events.log: NS-219 attaches again at 10:43 Eastern after a data session reset.
- 06b_cellular_events.log: NS-244 attaches at 11:04 Eastern after a registration timeout.
- 06b_cellular_events.log: The sessions recover and there is no regional outage.

## Failed 2

- 06b_cellular_events.log: NS-219 has DATA_SESSION_RESET at 10:43 Eastern.
- 06_cellular_diagnostics.csv: NS-219 signal is -113 dBm.
- 06_cellular_diagnostics.csv, 06b_cellular_events.log: NS-244 is intermittent, signal -117 dBm, with REGISTRATION_TIMEOUT at 11:02 Eastern.

## Peer 2

NS-214 is active on FTL-044 at -91 dBm, and its GPS rows still repeat a coordinate at 05:15 Eastern.

## Causes 2

The data session reset and then attached again.
Registration timed out and then the device attached.
The signal was weak on the vehicles that dropped.

## Sequence 2

```mermaid
flowchart TD
  Reset["NS-219 data session reset at 10:43 Eastern"] --> Back["NS-219 attaches again the same minute"]
  Timeout["NS-244 registration timeout at 11:02 Eastern"] --> Attach["NS-244 attaches at 11:04 Eastern"]
```

## To confirm 2

Confirm the NS-214 session during the 05:15 Eastern coordinate repeat.

## Point 3

status: functioning
peer_same: no

Uplink

## Definition 3

An uplink is that device sending the position onto the platform.

## Hops 3

GPS fix
Cellular session

## Functioning 3

- 05_gps_telemetry.log: Position events are present for NS-214, NS-219, and NS-227.

## Failed 3

- 05_gps_telemetry.log: Some events arrived out of sequence.
- 05_gps_telemetry.log: Some records have no original packet arrival timestamp.

## Not the issue 3

The position events are already on the platform, including NS-219's lines with speed and satellites and no latitude or longitude.

## Peer 3


## Sequence 3


## To confirm 3


## Point 4

status: functioning
peer_same: no

Ingest

## Definition 4

Ingest accepts the position and stores it.

## Hops 4

Uplink

## Functioning 4

- 07_webhook_deliveries.csv: position.updated is sent for the named vehicles, so a position was available to deliver.
- 09_engineering_alert.json: Events continued processing.
- 09_engineering_alert.json: No customer account is listed, and there is no confirmed customer impact.

## Failed 4

- 09_engineering_alert.json: At 11:02 Eastern elevated processing latency lasts 11 minutes, then clears.

## Not the issue 4

The alert lasts 11 minutes, names no account, and includes no partition mapping.

## Peer 4


## Sequence 4


## To confirm 4


## Point 5

status: changed
peer_same: no

Live map

## Definition 5

The live map is the place dispatch looks to see where a vehicle is now.

## Hops 5

GPS fix

## Functioning 5

- 05_gps_telemetry.log: NS-214 at 05:19 Eastern has a new coordinate after the repeated one.
- 05_gps_telemetry.log: NS-227 at 23:13 Eastern has gps_fix=valid at a new coordinate.

## Failed 5

- 05_gps_telemetry.log: The NS-214 annotation says a position gap was detected and the last valid coordinates were retained for map display.
- 05_gps_telemetry.log: NS-227 at 23:11 and 23:12 Eastern repeats the same coordinate while gps_fix=invalid.
- 02_incoming_ticket.txt: The ticket names dispatch_map_issue_1206.png, and that screenshot is not in the packet.

## Peer 5


## Causes 5

The log says the last valid coordinate was kept for the map.
The dispatch screenshot is not in the packet.

## Sequence 5

```mermaid
flowchart TD
  Gap["NS-214 gap after 05:16 Eastern"] --> Keep["Log says the last valid coordinates stay on the map"]
  Keep --> Next["05:19 Eastern a new coordinate is logged"]
  Invalid["NS-227 invalid at 23:11 Eastern"] --> Same["Same coordinate repeated"]
  Same --> Valid["23:13 Eastern a new valid coordinate"]
```

## To confirm 5

Obtain the dispatch screenshot and compare it with the next valid fix for NS-214 and NS-227.

## Point 6

status: changed
peer_same: yes

Webhook

## Definition 6

A webhook is a delivery of a stored position to the Northstar Dispatch Portal.

## Hops 6

Ingest

## Functioning 6

- 07_webhook_deliveries.csv: HTTP 200 for NS-214 at 10:42, 10:43, and 10:44 Eastern.
- 07_webhook_deliveries.csv: NS-227 returns HTTP 200 at 10:46 Eastern.
- 07_webhook_deliveries.csv, 07b_webhook_config.json: NS-219 and NS-251 return HTTP 202, which the webhook config treats as success.
- 07_webhook_deliveries.csv: NS-231 attempt 3 at 10:47 Eastern returns HTTP 200.

## Failed 6

- 07_webhook_deliveries.csv: NS-231 attempts 1 and 2 at 10:47 Eastern return HTTP 500 vehicle_state_conflict.

## Not the issue 6

NS-227 was correct in Zenduit and in the portal the next morning.
NS-214's portal was still old after HTTP 200.

## Peer 6

NS-214 is on the ticket and its webhook attempts in this extract return HTTP 200.

## Causes 6

The portal returned vehicle_state_conflict, and a later attempt returned HTTP 200.
NS-214 returned HTTP 200 and is still on the ticket.

## Sequence 6

```mermaid
flowchart TD
  Fail["NS-231 HTTP 500 at 10:47 Eastern"] --> Retry["Attempt 3 returns HTTP 200"]
  Ok["NS-214 HTTP 200 at 10:42 Eastern"] --> Ticket["NS-214 is still named on the ticket"]
```

## To confirm 6

Confirm the portal position for NS-214 after a delivery that returned HTTP 200.

## Tables

