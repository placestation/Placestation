# New-machine bring-up, reliability and speed tuning (29–30 Nov 2026)

What was done on a freshly built PlaceStation PS 4.2 (mobo-REV05, macOS, OpenPnP PPWA), what was measured, and what is still open.
Firmware is in [`firmware/marlin/`](../firmware/marlin/); OpenPnP changes, config and pipelines are in [`software/openpnp/`](../software/openpnp/).

Most of the work was done by Claude through the OpenPnP MCP bridge ([`software/openpnp/mcp/`](../software/openpnp/mcp/)), with Vishal at the machine for physical steps.

---

## 1. Cameras

| Problem | Cause | Fix |
|---|---|---|
| Top camera 4–16 fps, glitching, only in OpenPnP | **Bad USB cable** on the top camera. Even Chrome got only 16 fps with OpenPnP closed, so OpenPnP's code wasn't at fault. Both cameras and Marlin share one USB 2.0 hub (`214b:7260`) on a single Mac port. | New cable: top **28.8 fps**, bottom 28.8 fps at the same time, longest frame gap under 100 ms, also with the motors energised |
| OpenPnP crashed (SIGSEGV in `libopenpnp-capture`) on camera **Test** or reopen | The settings UI read camera properties from a stream that was already closed or being opened | Patch 0015: one native lock, holders detached before closing, fresh capture context after close |
| Bottom view cropped | Crop width 1400 inherited from the stock config | Crop removed on both cameras |
| Preview stuttered | Preview limited to 10 fps | Preview 30 fps |
| Top camera format | 1080p over the textured bed gave huge MJPEG frames | Top 1280×720, units-per-pixel measured: 0.016746 / 0.016657 mm/px (later refined by Vishal to 0.016802 / 0.016637, 3D UPP) |

Things measured that turned out **not** to be the cause: camera resolution, exposure, white balance, which camera is opened first, motor power, and the code path.

## 2. Homing and nozzle offsets ("offsets change by ~1 mm after every home")

Measured causes, in order of impact:

1. **Sensorless X/Y homing scatter.** Without correction, homes landed −0.94 / −0.58 / +0.27 mm (and −2.3 mm at too high a StallGuard sensitivity) from the fiducial.
   **Fix:** visual homing `ResetToFiducialLocation` on the primary calibration fiducial. After it, the fiducial repeats within **0.017 mm**.
   Seen once: the correction landed doubled (+0.94 mm). Patch 0017 now re-checks the fiducial after every home and redoes the reset if it's more than 0.25 mm off.
2. **Nozzle runout plus unhomed rotation axes.** The N08 tip on N1 has **0.37–0.41 mm runout**. The A/B axes have no home, so the physical angle after a home is arbitrary, and a runout model measured earlier lands the tip up to 0.8 mm away.
   **Fix:** nozzle tip calibration recalibrates on **every machine home** (`MachineHome` trigger, about 10–15 s per nozzle), and the misdetect threshold went from 0.5 to 1.0 mm so runout doesn't fail it. Patch 0016 retries a failed calibration once.
3. **Offsets set the right way.** N1 and N2 head offsets were set by jogging each nozzle tip onto the primary fiducial and reading the DRO offset:

   | | Head offset X | Head offset Y |
   |---|---|---|
   | N1 | −24.880 | −63.126 |
   | N2 | 23.197 | −63.242 |

   The bottom camera was then centred on N1's rotation centre, at (34.713, 156.040).

**Result:** three consecutive homes, each followed by automatic recalibration.

| | Spread across the 3 homes |
|---|---|
| N1 position at the bottom camera | 0.02 mm |
| N2 position at the bottom camera | 0.03 mm |
| Fiducial | 0.017 mm |

The nozzle offsets are constants and never change.

**Still open:**
- **N2 sits 0.35–0.42 mm off in X** at the bottom camera relative to its board-height offset, the same on every home. Most likely the nozzle leans slightly. It's compensated by the per-nozzle camera offset; confirm with a test placement.
- **N08's runout is mechanical.** A straight tip or holder should be under 0.1 mm.

## 3. Z homing

- **Old:** sensorless Z homing toward MIN (N1 down). Sometimes left both nozzles at the wrong height until the next home.
- **New firmware:** Z homes toward **MAX** (N1 up, N2 down), then moves to 31.5 (level).
- **Measured with the Z driver's microstep counter (`M122 Z` → `uStep count`):** 9 homes from start heights 5, 20, 31.5, 45 and 60 all ended on **the identical microstep**, i.e. within 0.025 mm.
- **Check after flashing:** that the nozzles are level at 31.5. The firmware assumes the stops are 63 mm apart; trim with `M206 Z` if not.

## 4. Motion speed

| Change | Before | After |
|---|---|---|
| Driver | `GcodeDriver`, `NullMotionPlanner` | `GcodeAsyncDriver`, `ReferenceAdvancedMotionPlanner`, Moderated Constant Acceleration, continuous motion, reported-location confirmation off |
| X/Y | 283 mm/s, 2000 mm/s² | **500 mm/s, 5000 mm/s²** |
| 300 mm Y move | 1.33 s | **0.82 s** |
| 200 mm X move | 0.97 s | **0.62 s** |
| Top camera settle | 0.82 s fixed | **0.12–0.31 s** adaptive |
| Bottom camera settle | 0.53 s fixed | **0.14–0.18 s** adaptive |

**Limits found:**
- **8000 mm/s² loses steps on Y** (1.9 mm), so 5000 is the ceiling with current motors and currents. 40 long moves at 5000 / 500 drifted 0.001 / 0.007 mm.
- **Camera latency is about 65 ms.** The first frames after the machine stops still show motion. The Motion settle already handles this, and loosening the threshold to 2 px saves 0.09 s but raises the worst-case error from 0.040 to 0.058 mm, so it stays at 1 px.
- **Input shaping:** the head rings at a low frequency (about 15 Hz, ±0.03 mm). With shaping enabled down to 10 Hz, the best setting saved only about 0.03 s per move at 5000 mm/s², so it's off. Moves that don't end in a camera shot pay the shaping delay for nothing.
- **Pick/place waits** are already sent as `G4 P<ms>` into Marlin's queue (`DELAY_COMMAND`), so no host round-trip.

## 5. Reliability features added (OpenPnP patches 0015–0017)

- Camera reopen/close no longer crashes OpenPnP.
- **Homing:**
  - a failed nozzle tip calibration is retried once
  - visual homing verifies itself
- **Serial link loss** (USB re-plug, EMI):
  - waiting commands fail within 0.25 s instead of freezing the UI for 30–60 s
  - switching the machine off/on reconnects to a fresh port
  - home again afterwards
- **Lost-step guard during jobs:**
  - every 10 cycles the job checks the homing fiducial
  - if it's more than 0.25 mm off, the job pauses
  - live-tested: it caught a real 0.94 mm offset

## 6. Firmware flashing

DFU entry on REV05 is unreliable because three TMC DIAG pins share the STM32 bootloader's USART3/CAN2 detection pins (PB11, PC11, PB5).
- **Works:** 24 V off, USB only, hold BOOT, short RESET, keep holding BOOT during the upload.
- **Reliable:** ST-Link over SWD.
- **Next board revision:** move those DIAG pins.

Details are in [`firmware/marlin/README.md`](../firmware/marlin/README.md#why-dfu-entry-is-flaky-on-rev05).

**Lesson:** run `M503` and save its output **before** any `M502`. `M502` wipes every value saved on the board.

## Calibration order for a new machine

1. Flash [`placestation-rev05-complete-sensorless-homing-firmware.bin`](../firmware/marlin/bin/).
2. Home. Check that the nozzles are level at Z 31.5; trim with `M206 Z` + `M500` if not.
3. Import [`machine.xml`](../software/openpnp/machine-config/machine.xml) and [`vision-settings.xml`](../software/openpnp/machine-config/vision-settings.xml), then select each camera's device again.
4. Top camera: 1280×720, units-per-pixel calibration on the primary fiducial.
5. Primary and secondary fiducial locations, then visual homing on the primary fiducial.
6. Jog **N1** onto the primary fiducial and set its head offsets from the DRO, then the same for **N2**.
7. Nozzle tip calibration for every tip in use. Then centre the bottom camera on N1: shift the camera position by the measured N1 camera offset (sign check: the offset must shrink after recalibrating).
8. Home three times and check: fiducial within 0.05 mm, nozzles at the bottom camera within 0.05 mm.
9. Enable the lost-step guard (`lost-step-check-cycles="10"`).

## Open items

- Test job with parts, to measure where each second goes and to tune:
  - pick/place dwells (no vacuum sensor in stock yet; tune with bottom vision as the presence check)
  - Feed After Pick
  - bottom vision per package
  - Z/travel overlap
  - single-shot two-nozzle bottom vision
- Firmware: separate Y/Y2 StallGuard thresholds, and 40 mm/s homing speed for quieter Y homing.
- Hardware:
  - replace N08 tip/holder (0.37 mm runout)
  - check N2 for lean
  - shielded USB cables
  - REV06 DIAG pin move
- XGZP-series vacuum sensors (I2C `0x6D` behind mux `0x70`, already in the config). Once fitted, pick/place waits become "until vacuum holds", with missed-pick detection.
