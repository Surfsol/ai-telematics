-- Customer map for one account.
-- A stored position is shown only when its account_id equals that account.
SELECT
  unit_id,
  device_id,
  recorded_at_utc,
  lat,
  lon,
  speed_kph,
  ignition
FROM positions
WHERE account_id = :account_id
ORDER BY recorded_at_utc, unit_id;
