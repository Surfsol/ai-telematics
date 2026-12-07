# Tables

## 01_customer_account.json
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\01_customer_account.json

Account ZD-004819, Northstar Commercial Services. No event clock. `account_id` is the account on every other file in this packet.

## 02_incoming_ticket.txt
path: 

Customer report. The clock is Eastern, America/New_York. Received 2026-12-07 06:14 EST.

## 03_previous_ticket.txt
path: 

An older ticket. Its clock is the clock written on that ticket, not the UTC file clock.

## 04_device_inventory.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\04_device_inventory.csv

The subject table for the eight named vehicles. `vehicle_id` is the vehicle. `device_serial` is the device, written `ZD-TM-` plus the number. `current_vehicle_assignment` repeats the vehicle id. `last_heartbeat` is Eastern and the value says EST.

## 05_gps_telemetry.log
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\05_gps_telemetry.log

Selected positions. The clock is UTC. DEVICE is the vehicle id. SERIAL is the device number without the `ZD-TM-` prefix.

## 05_gps_positions.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\05_gps_positions.csv

Positions taken from `05_gps_telemetry.log`. `recorded_at_utc` is UTC. `unit_id` is the vehicle. `device_id` is the serial number without the `ZD-TM-` prefix. `lat` and `lon` are the coordinates on that line. Lines with no coordinates are not in this file.

## 06_cellular_diagnostics.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\06_cellular_diagnostics.csv

Latest cellular row per vehicle. `vehicle_id` is the vehicle. No event clock on the row.

## 06b_cellular_events.log
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\06b_cellular_events.log

Cellular session lines. The clock is UTC. `device=` is the vehicle id, not the serial.

## 07_webhook_deliveries.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\07_webhook_deliveries.csv

Webhook attempts. `timestamp_utc` is UTC. `vehicle_id` is the vehicle.

## 07b_webhook_config.json
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\07b_webhook_config.json

The webhook endpoint and the event names. `last_endpoint_modification` is a date. No vehicle id.

## 08_maintenance_log.csv
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\08_maintenance_log.csv

Shop work. `vehicle_id` is the vehicle. `date` is a calendar date with no time.

## 09_engineering_alert.json
path: C:\Users\surf\Documents\projects\ai-telematics\cases\zenduit\data\09_engineering_alert.json

One platform alert. `generated_at` is UTC. No vehicle id. `associated_customer_accounts` is empty.

## 10_customer_emails.txt
path: 

Correspondence. The clock is the clock written in each message.

## 11_agent_investigation.txt
path: 

Support notes. Not a table of events.

## 12_outstanding_evidence.txt
path: 

Records the packet does not contain. Not a table of events.
