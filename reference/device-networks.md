# Device networks

Sample only. These diagrams are not confirmed, and they are not a case. They are a reference for a Zenduit-style fleet, drawn from Zenduit’s published kit: ZenTRACK, ZenCAM, ZenDoor, and the driver app.

A truck gets one tracker install: plug-in ZenTRACK OBD or hardwired ZenTRACK Power. Cameras, door sensors, and the trailer unit are optional add-ons. ZenTRACK Power+ is the trailer tracker, not a second tracker in the cab.

## On the truck and trailer

Wired links stay on the vehicle. BLE stays on the vehicle. GNSS and LTE leave the vehicle and are named here so the radios have a peer. The next diagram follows those signals.

```mermaid
flowchart TB
  subgraph cab [Cab and chassis]
    ecu[Engine controller]
    obdPort[OBD-II port]
    obdUnit[ZenTRACK OBD]
    wires[Ignition voltage and switch wires]
    powerUnit[ZenTRACK Power]
    cam[ZenCAM Plus dashcam]
    phone[Driver phone]
  end
  subgraph bleNet [BLE around the vehicle]
    door[ZenDoor]
    climate[Temperature and humidity sensor]
    relay[Wireless relay]
  end
  subgraph trailer [Trailer]
    trailerUnit[ZenTRACK Power Plus]
    cargoCam[ZenCAM Cargo]
    trailerDoor[ZenDoor on the cargo door]
  end
  gnss[GNSS satellites]
  lte[LTE network]

  ecu --> obdPort --> obdUnit
  wires --> powerUnit
  door --> obdUnit
  door --> powerUnit
  door --> cam
  climate --> obdUnit
  climate --> powerUnit
  relay --> powerUnit
  trailerDoor --> trailerUnit
  trailerDoor --> cargoCam
  gnss --> obdUnit
  gnss --> powerUnit
  gnss --> cam
  gnss --> trailerUnit
  gnss --> cargoCam
  obdUnit --> lte
  powerUnit --> lte
  cam --> lte
  phone --> lte
  trailerUnit --> lte
  cargoCam --> lte
```

- OBD-II carries VIN, odometer, fuel level, fault codes, and hours-of-service time on the plug-in unit.
- Hardwired inputs carry ignition, other switches, and a disconnect alert on ZenTRACK Power. Power+ adds the same kind of inputs on the trailer, plus a large backup battery.
- BLE carries door open or closed, tamper, temperature, humidity, and relay state. ZenDoor also works with a Geotab GO9 if that is the gateway already in the truck.
- ZenCAM Plus carries road and cabin video, face identification, a six-axis harsh-event sensor, and in-cab coaching audio. It can be the BLE gateway itself.
- ZenCAM Cargo carries trailer video, GPS, its own LTE radio, and solar or battery power so it still reports when the trailer is dropped.

## From the truck to the customer

The customer is the fleet dispatcher using Zenduit’s map, alerts, and trip history. The driver is both a source and a receiver.

```mermaid
flowchart LR
  subgraph vehicleOut [Leaves the vehicle]
    trackMsg[ZenTRACK position speed heading ignition engine data and BLE readings]
    camMsg[ZenCAM event clip face id and live view]
    videoBulk[Full recorded video]
    appMsg[Hours inspections and job updates]
  end
  subgraph nets [Networks]
    lteNet[LTE]
    yardWifi[Yard Wi-Fi]
  end
  platform[Zenduit platform]
  subgraph customerView [What the dispatcher gets]
    liveMap[Live map and geofence enter or exit]
    trips[Trip history stops speed and idle]
    safety[Safety clip and driver score]
  end
  driver[Driver phone jobs and coaching]

  trackMsg --> lteNet --> platform
  camMsg --> lteNet
  videoBulk --> yardWifi --> platform
  appMsg --> lteNet
  platform --> liveMap
  platform --> trips
  platform --> safety
  platform --> driver
```

- Position and engine readings go out over LTE as often as every few seconds. The tracker stores points while it has no coverage.
- Event video can go over LTE. The full recording uploads over Wi-Fi when the truck is back at the yard.
- The platform compares the position with the planned job, then shows the dispatcher the map, a zone alert, or the trip record.
- Jobs and coaching messages travel back to the driver app.
