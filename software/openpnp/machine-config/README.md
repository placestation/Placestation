# machine-config

The OpenPnP configuration of a PlaceStation PS 4.2 machine, exported 30 Nov 2026, plus every vision pipeline it uses as a standalone file.

| File | What it is |
|---|---|
| [`machine.xml`](machine.xml) | Full machine configuration: drivers, axes, motion, cameras, nozzles, nozzle tips, actuators, job processor |
| [`vision-settings.xml`](vision-settings.xml) | Fiducial and bottom-vision settings, including their pipelines |
| [`packages.xml`](packages.xml) | Package library |
| [`vision/`](vision/) | All pipelines as separate `cv-pipeline` XML files, ready to paste into OpenPnP's pipeline editor |

> **Machine-specific values.** Calibration results in `machine.xml` belong to one machine: nozzle head offsets, bottom camera position, camera units-per-pixel, fiducial locations, runout data, camera device IDs, serial port. On a new machine, import this file, then redo the calibration steps in [the session notes](../../../docs/2026-11-30-bringup-reliability-and-speed.md#calibration-order-for-a-new-machine).

## Key settings in this config

| Area | Setting |
|---|---|
| Driver | `GcodeAsyncDriver`, Moderated Constant Acceleration, confirmation flow control on, reported-location confirmation **off** |
| Motion planner | `ReferenceAdvancedMotionPlanner`, continuous motion on |
| X/Y axes | 500 mm/s, 5000 mm/s² (8000 lost steps on Y) |
| Homing | Visual homing **ResetToFiducialLocation** on the primary calibration fiducial, verified after every home (needs patch 0017) |
| Cameras | Top 1280×720 at 30 fps (720p keeps the USB bandwidth sane next to the 1080p bottom camera), bottom 1920×1080; preview at 30 fps; no crop |
| Camera settle | Adaptive **Motion** settle, threshold 1 px, timeout 800 ms. Top 0.12–0.31 s (was 0.82 s fixed), bottom 0.14–0.18 s (was 0.53 s fixed), accuracy within 0.04 mm of a 1 s wait |
| Nozzle tip calibration | Enabled for all tips, **recalibrates on every machine home**, misdetect threshold 1.0 mm, Model Camera Offset Affine runout compensation |
| Pick/place dwell | Fixed dwells (no vacuum sensor yet), sent to Marlin as `G4 P<ms>` so they queue in the motion stream |
| Lost-step guard | Every 10 cycles, 0.25 mm (needs patch 0016) |

## Vision pipelines

### Nozzle tip calibration ([`vision/nozzle-tip-calibration/`](vision/nozzle-tip-calibration/))

All tips use `ImageCapture → MaskCircle → DetectCircularSymmetry → ConvertModelToKeyPoints`, sized for the bottom camera at about 0.053 mm/px.
Diagnostics stay **on**: that's the green crosshair you see while calibrating. The heat map is off because it's slow.

| Tip | File | Mask diameter (px) | Circle diameter min–max (px) | Max distance (px) | Min symmetry | Sub / super sampling |
|---|---|---|---|---|---|---|
| N045 | `N045.xml` | 100 | 9–14 | 60 | 2.0 | 4 / 2 |
| N08 | `N08.xml` | 200 | 11–18 | 60 | 2.0 | 4 / 2 |
| N14 | `N14.xml` | 200 | 21–32 | 60 | 1.2 | 8 / 2 |
| N24 | `N24.xml` | 200 | 39–53 | 60 | 1.2 | 8 / 2 |
| N40 | `N40.xml` | 200 | 67–87 | 60 | 1.2 | 8 / 2 |
| N75 | `N75.xml` | 225 | 128–161 | 60 | 1.2 | 8 / 2 |

The stock pipelines were sized for a camera at about 0.037 mm/px and failed on this camera. These diameters are rescaled to the PlaceStation bottom camera.
If your bottom camera scale differs, multiply the diameters by *0.053 ÷ your mm/px*.

### Other pipelines

| Folder | Files |
|---|---|
| [`vision/fiducial/`](vision/fiducial/) | Default machine fiducial locator (used by visual homing), stock fiducial, footprint fiducial, 1×2 fiducial |
| [`vision/bottom-vision/`](vision/bottom-vision/) | Default machine bottom vision (recommended), stock, rectilinear symmetry, whole part body, SOT-23 20° |
| [`vision/feeder/`](vision/feeder/) | `photon-pocket-hough.xml`: Hough-circle pocket detection for Photon feeder pick windows |

## License

MIT. See [`../../../licenses/MIT.txt`](../../../licenses/MIT.txt).
