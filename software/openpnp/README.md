# OpenPnP for PlaceStation

PlaceStation runs OpenPnP 2.7 on the `press-play-walk-away` (PPWA) branch by Jorropo, plus the PlaceStation changes in this folder.

| Folder | What it is | License |
|---|---|---|
| [`machine-config/`](machine-config/) | `machine.xml`, `vision-settings.xml`, `packages.xml` and every vision pipeline (nozzle tip calibration, fiducials, bottom vision, feeder) | MIT |
| [`patches/`](patches/) | PlaceStation changes to OpenPnP as a `git format-patch` series on top of PPWA | GPLv3 |
| [`mcp/`](mcp/) | OpenPnP MCP bridge: lets Claude read and drive OpenPnP (state, cameras, pipelines, config, Jython, G-code) | GPLv3 (runs inside OpenPnP) |
| [`photon-pocket-calibration/`](photon-pocket-calibration/) | Closed-loop pocket calibration for Photon feeders | GPLv3 |
| [`tools/launch-openpnp.sh`](tools/launch-openpnp.sh) | Fast macOS launcher: rebuilds only when sources changed, ZGC, AppCDS | MIT |

## Base

- OpenPnP: https://github.com/openpnp/openpnp (GPLv3)
- Jorropo's `press-play-walk-away` branch, commit `e359ded4`: https://github.com/Jorropo/openpnp/tree/press-play-walk-away

## Applying the patches

```sh
git clone https://github.com/Jorropo/openpnp.git
cd openpnp
git checkout e359ded4
git am /path/to/Placestation/software/openpnp/patches/*.patch
mvn package -DskipTests
./openpnp.sh
```

## What the patches add

| Patches | Change |
|---|---|
| 0001–0003 | Per-feeder pocket calibration for Photon feeders via the top camera, with fixes and UX |
| 0004–0006 | **Feed After Pick**: the next part is fed while the head travels. Reworked on top of PPWA's pick-offset correction; the feed command only waits for machine stillstand. Includes tests. |
| 0007–0009, 0011, 0013 | **OpenPnP MCP bridge** (see [`mcp/`](mcp/)), including the Java 17 fixes |
| 0010, 0012 | macOS build/install helper and fast launcher |
| 0014 | Serial port list shows the USB product name (**PlaceStation**) and auto-picks the PlaceStation port |
| 0015 | `OpenPnpCaptureCamera`: fixes native crashes (SIGSEGV in `libopenpnp-capture`) when a camera stream is reopened or closed while the settings UI reads camera properties |
| 0016 | Reliability: nozzle tip calibration retried once during homing; a lost serial link is detected within 0.25 s instead of freezing OpenPnP for 30–60 s, and switching the machine off/on reconnects; optional **lost-step guard** during jobs |
| 0017 | Visual homing verifies itself after the reset and redoes it once if the fiducial is more than 0.25 mm off |

## Lost-step guard (job processor)

`ReferencePnpJobProcessor` attributes in `machine.xml`:

```xml
lost-step-check-cycles="10"         <!-- every 10 pick/place cycles; 0 = off (code default) -->
lost-step-check-threshold-mm="0.25" <!-- pause the job if the homing fiducial is further off than this -->
```

Every N cycles the camera looks at the homing fiducial, without resetting anything. If the fiducial is off by more than the threshold, the job pauses with *"Lost steps detected… Re-home the machine, then continue the job."*

## Session notes

How this configuration was reached (camera, homing, offsets and speed tuning on 30 Nov 2026): [`../../docs/2026-11-30-bringup-reliability-and-speed.md`](../../docs/2026-11-30-bringup-reliability-and-speed.md).
