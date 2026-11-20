# Firmware 4.2.1

Released 2026-10-28.

Fixes a sleep bug in 4.2.0. On 4.2.0 a device could sleep while driving when both of these were true: ignition reported off, and external voltage stayed under 11.8 V for five minutes. 4.2.1 stays awake while ignition is on, regardless of voltage.

No other behavior changes are listed for 4.2.1.
