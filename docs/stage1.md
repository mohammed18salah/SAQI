# SAQI stage 1

## Start a run

Open PowerShell in the project directory. The launchers and controller use Python's standard library. The world contains local geometry and lighting.

```powershell
python -m saqi webots
python -m saqi standalone
```

Use [the local dashboard](http://127.0.0.1:8765/) for either command. Run one mode per port or pass `--port 8766`. Each run prints its archive path. Add `--window` for the native Webots viewport. Focus that viewport and press **1** for the overview or **2** for the home and bin view. The camera preview follows the carriage automatically. Stop a run with Ctrl+C or close its Webots window.

The Windows launcher looks for `WEBOTS_HOME`, a console launcher on PATH, standard installation directories, then the Webots shortcut on the Windows Desktop or a OneDrive Desktop. The stage targets Webots R2025a and was developed with Python 3.13.1. [Webots R2025a launch options](https://raw.githubusercontent.com/cyberbotics/webots/R2025a/docs/guide/starting-webots.md)

Startup overrides go in a JSON file passed via `--overrides-file`. All keys are optional. This example starts with low sunlight and custom probe readings.

```json
{"sunRatio":0.25,"initialChargeWh":30,"sourceInflowLps":6,"storageL":380,"moisturePct":{"A":28,"C":33}}
```

`saqi.config.json` and `saqi.schema.json` define installation defaults, units and plot identities. Source and battery ranges constrain the startup and live overrides. Regenerate the world with `python tools/build_world.py` after changing installation geometry, device limits or camera resolution. `python tools/build_world.py --check` checks that the generated world matches the configuration.

## Water and electrical control

- The fixed tick is 32 ms. Add inlet litres, calculate effective head, withdraw the measured branch allocations, cap storage and book the excess as canal return. The invariant is `initial + inlet + netStorageOverrides = stored + totalDelivered + returned`. Maximum absolute drift is checked every acceptance tick. Header head is `fullHead × min(1, storage / capacity)`. The source warns at 150 L, cuts off at 82 L and recovers at 220 L.
- Open-gate capacity for each branch is `cropCapacity × sqrt(head / fullHead) × (1 − debrisFraction)`. The shared header ceiling is `min(headerMax × sqrt(head / fullHead), storage / dt)`. The measured-position aperture limits actual aperture-derived flow. The idealized header regulator scales transients proportionally if physical openings imply more discharge than the header can supply. Guards and crop capacity can further reduce delivered flow.
- Each probe has an independent demand latch. Demand starts at or below `startPct`, stops at or above `stopPct` and retains its prior state between them. Threshold edits reevaluate immediately. A failed probe clears demand. Moisture loses `dryPctPerS × dt` per tick and gains `uptakePctPerL × deliveredLitres`. The crop stop threshold and remaining daily target cap each delivery. Daily litres reset every 86,400 simulation seconds. Session litres accumulate through the run.
- Manual openings can be 0–100% or `null` to restore automatic control. Valid manual openings take the first allocation and share their cap proportionally when oversubscribed. Automatic requests divide the remainder among eligible plots by `sharePct` and redistribute any amount released by an individual limit. The four shares must sum to 100 in one update. Manual requests still observe the physical gate limit, probe status, branch isolation, moisture stop, daily target, source and battery guards.
- The outer flow law is `a = clamp((qRequested + 0.25 × (qRequested − qMeasured)) / qFull, 0, apertureLimit)`. The gate target is `a × 0.65 m`. A zero request sets a closed target. All six motors use position P control with `Kp = 8 s⁻¹`, `Ki = Kd = 0`, plus configured speed, acceleration, force and travel caps. Motion guards use PositionSensor feedback. A gate that fails to make progress for 2.5 s latches a motion fault. [Webots SliderJoint](https://www.cyberbotics.com/doc/reference/sliderjoint) · [R2025a Motor](https://raw.githubusercontent.com/cyberbotics/webots/R2025a/docs/reference/motor.md)
- Solar power is `100 W × sunRatio`. The battery integrates `(solarW − loadW) × dt / 3600` in Wh with a bounded charge and an actuator load estimate. Water flows under gravity. The 8 Wh reserve closes the gates and inhibits cleaner motion. The 13 Wh restart threshold releases the electrical inhibit. Interrupted cleaning still requires explicit resume and supervised retry.
- The prototype assumes a normally closed hydraulic isolation path for any inhibited branch. The water model cuts delivered flow immediately while each physical slider decelerates and closes. The gate close command remains powered by modeled reserve or spring return. The rake uses a modeled fail-hold brake as an actuator assumption. Webots applies a zero-velocity servo hold to the two gantry axes with configured force limits. Standalone decelerates the axes with the configured acceleration and holds the resulting position.

## Cleaning and recovery

The injected debris fraction is ground truth. The independent obstruction reading is a 0.35 s low-pass filter of occlusion. The differential reading filters the modeled reading `head × debrisFraction` from upstream and downstream taps on the screen side of the gate. Detection needs sufficient observed head, 54% occlusion and 0.085 m differential for 1.35 s. A source drop by itself fails these criteria. A latch isolates the gate and requests exactly one cleaning job. Ready jobs dispatch FIFO. Waiting and deferred approvals stay isolated and can be approved later.

The controller raises the rake, travels from home X=0 to the intake at X=2, 5, 8 or 11 m, and checks measured gate closure, alignment and flow at or below 0.045 L/s for 0.30 s. It then lowers to a maximum Z-down of 1.18 m, rakes, lifts, returns while raised, unloads at home and verifies the cleared screen. The lamp-colored markers in each branch show modeled flow. Webots joints move the gate, carriage and rake. A visual debris transform follows the measured rake coordinates after pickup, then disappears into the bin. Its attachment, release and count use the state machine. Webots does not simulate capture of loose rigid bodies or fluid forces.

Verification requires 1.25 s of readings below both clear thresholds and sufficient head. A persistent obstruction or insufficient head times out, keeps the branch isolated, and records a reason in event history. Cancelled and interrupted jobs require a supervised retry too. Emergency stop, lost operator lease or an active cleaning power trip latches a hold and clears manual openings and stale approvals. Resume raises and returns the cleaner safely and unloads any retained cargo. A fresh retry can then requeue the interrupted job.

## Local API v1

The HTTP server listens on `127.0.0.1`. Device access and command application happen on the simulation thread. HTTP threads serve immutable telemetry and frames and enqueue validated command envelopes. Read-only clients can view snapshots without acquiring the single operator lease.

| Method and path | Payload or response |
| --- | --- |
| `GET /api/v1/snapshot` | `runId`, engine, tick and publish time, water and energy ledger, cleaner state, and per-plot readings and configuration. Moisture is `null` when the probe fails. |
| `GET /api/v1/events?after=0` | Ordered `sequence` entries, `firstAvailable` and `lastSequence`. The API retains the most recent 1,024 events. The full event log is archived. |
| `POST /api/v1/lease` | `{runId, clientId}`. Renew within 6 real seconds. Expiration holds the system at the next simulation tick. Reacquisition leaves the hold latched. |
| `POST /api/v1/commands` | Same-run envelope, explicit confirmation and a current lease. Emergency stop can be issued without a lease. |
| `GET /api/v1/commands/{requestId}` | `queued`, `applied`, or `rejected`, with application tick and validation error as applicable. |
| `GET /api/v1/camera.png` | Latest carriage PNG from Webots, up to 4 frames per simulation second. Returns 404 when a frame is unavailable. |
| `GET /api/v1/export.csv` | Running per-plot history sampled once per simulation second. |
| `GET /api/v1/export.json` | Current full snapshot. |

```json
{
  "apiVersion": 1,
  "runId": "<run ID from snapshot>",
  "clientId": "operator-01",
  "requestId": "threshold-a-001",
  "issuedAt": 1797642000.125,
  "action": "set_thresholds",
  "args": {"plot":"A","startPct":34,"stopPct":63},
  "confirm": true
}
```

Use the current Unix timestamp in seconds for `issuedAt`. Commands expire after 2 wall-clock seconds. `confirm:false` returns `confirmation_required` without queueing. A byte-equivalent JSON object replay with the same ID returns the original receipt. Reusing that ID with different fields is rejected. Commands queued before a lost lease are discarded.

| Action | Arguments |
| --- | --- |
| `set_thresholds` | `plot, startPct, stopPct` with `0 <= startPct < stopPct <= 100` |
| `set_limit`, `manual_gate`, `isolate` | `plot` and respectively `limitPct`, `openingPct`, or boolean `isolated` |
| `set_shares` | `sharePct` object with A, B, C, D |
| `cleaning_mode` | `mode` of `automatic` or `approval` |
| `approve`, `defer`, `cancel`, `retry` | `plot` |
| `emergency_stop`, `resume` | Empty object |
| `inject_debris` | `plot, occlusion` in 0–1, boolean `persistent` |
| `inject_probe` | `plot, failed` |
| `inject_inputs` | Any subset of `sunRatio, sourceInflowLps, storageL, batteryWh, moisturePct`. `moisturePct` maps plot IDs to percentages. |

The dashboard offers read-only viewing until the operator takes control. The fault panel logs injected values as injection events. A live storage adjustment is also a separate signed term in the water ledger. The [Stage 2 notes](stage2.md) cover additional commands and the Arabic dashboard.

## Changed paths

- `saqi.config.json` and `saqi.schema.json` define the installation and its v1 schema.
- `worlds/saqi.wbt` and `tools/build_world.py` describe and generate the local Webots scene.
- `controllers/saqi_controller/saqi_controller.py` binds Webots devices, geometry display and camera capture.
- `saqi/__init__.py`, `saqi/__main__.py`, `saqi/config.py`, `saqi/control.py`, `saqi/runtime.py`, and `saqi/api.py` provide the launcher, shared control, stand-alone actuator emulation, archives and HTTP API.
- `saqi/ui/index.html`, `saqi/ui/style.css` and `saqi/ui/app.js` provide the offline dashboard.
- `tests/__init__.py`, `tests/acceptance.py` and `tests/test_api.py` provide reproducible verification.
- `.gitignore` excludes runtime archives and caches. `docs/stage1.md` is this handoff.

Every launch writes a separate `runs/<UTC stamp>-<engine>-<ID>/`. A run contains its exact config and overrides in `run.json`, event history, CSV history and the latest JSON snapshot. Webots adds `console.log`. Acceptance adds `acceptance.json` and captured frames when available.

## Acceptance record

Run `python -m saqi webots --smoke` and `python -m saqi standalone --smoke`. Verified Windows Webots R2025a with Python 3.13.1. Both engines passed clean delivery, transfer after a gate cap, simultaneous B and D faults, operator approval and defer, persistent jam and supervised retry, source cutoff and recovery, battery interruption, sensor failure and recovery, and cancellation, emergency stop and link loss.

The Webots archive `runs/20261219T095606Z-webots-acceptance-c45ad485` contains the final Stage 1 result, console, telemetry and camera frames. Standalone explicitly skips Webots camera and joint verification. The standalone archive is `runs/20261219T095525Z-standalone-acceptance-ea52fe2f`.

```text
Webots version: R2025a
PASS clean irrigation and gate feedback {'gateAM': 0.07361, 'AFlowLps': 1.412}
PASS capacity transfer, share validation, hysteresis edits {'BRequestedBeforeLps': 5.588, 'BRequestedAfterLps': 7.947}
PASS manual request, defer and approval
PASS persistent jam and supervised retry
PASS source warning, cutoff and recovery
PASS battery reserve, rake hold and restart {'heldRakeM': 0.4579}
PASS moisture probe failure and recovery
```

Measured cleaning at B reached X=5.0000 m and Z-down=1.1684 m. B and D verified in FIFO order and delivered two modeled debris loads to the bin. All nine recorded tests are in `acceptance.json`. The minimized Qt process occasionally stopped forwarding the final console lines during shutdown. The on-disk acceptance report and event log record those results. The native viewport showed host Qt geometry warnings during development. The dashboard and Webots sensor rendering work with native main-window rendering disabled.
