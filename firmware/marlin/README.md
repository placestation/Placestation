# Marlin Firmware (PlaceStation mobo-REV05)

PlaceStation Marlin firmware for the `mobo-REV05` controller (STM32F407VET6, TMC2209 drivers).
Based on Marlin `bugfix-2.1.x` via Opulo's `sphawes/Marlin` `rev05` branch.

## Ready-to-flash binary

| File | What it is |
|---|---|
| [`bin/placestation-rev05-complete-sensorless-homing-firmware.bin`](bin/placestation-rev05-complete-sensorless-homing-firmware.bin) | Complete sensorless-homing build (X, Y, Y2 and Z all home on StallGuard, no endstop switches), built 30 Nov 2026 |
| [`bin/…firmware.bin.sha256`](bin/placestation-rev05-complete-sensorless-homing-firmware.bin.sha256) | SHA-256 checksum |

After flashing, `M115` reports `Marlin bugfix-2.1.x (Nov 30 2026 03:58:06)`, `MACHINE_TYPE:Placestation`.
On USB the board shows up as **PlaceStation** (manufacturer **TIPL**) instead of a generic `usbmodem` device.

## What is in this build

| Area | Setting | Why |
|---|---|---|
| Homing, X/Y | Sensorless (StallGuard), `M914 X50 Y50`, homing current X 500 mA, Y/Y2 600 mA (half of run current) | No endstop board; a late stall is a soft bump, not a crash |
| Homing, Z | **Sensorless, homes to Z MAX** (`Z_HOME_DIR 1`, `USE_ZMAX_PLUG`, DIAG on PB5). N1 goes **up** against the stop, N2 goes down. Then moves to `Z_AFTER_HOMING 31.5` (both nozzles level) | Homing N1 down against the bottom stop was not repeatable. Homing up lands on the identical microstep every time (tested 9 homes from Z 5, 20, 31.5, 45 and 60: driver microstep counter identical, i.e. within 0.025 mm) |
| Microstepping | X/Y 16 microsteps, 80 steps/mm; Z 40 steps/mm; A/B 4.44 steps/deg | Smoother motion at speed |
| Driver mode | stealthChop at standstill and low speed, spreadCycle above 50 mm/s (`HYBRID_THRESHOLD`) | Quiet when idle, full torque when moving |
| Motion buffer | `BLOCK_BUFFER_SIZE 32`, `BUFSIZE 16`, `SLOWDOWN` off | Lets OpenPnP's async driver stream moves without stalls |
| Max feedrate | X/Y capped at **500 mm/s** | Keeps the step rate inside the input-shaping buffer budget |
| Input shaping | Compiled in for X and Y, **off by default** (`M593 F0`). Usable range 10 Hz and up (`SHAPING_MIN_FREQ 10`, `SHAPING_MAX_STEPRATE 80000`) | The head rings below 30 Hz; see the tuning notes below |
| USB | `USB_PRODUCT "PlaceStation"`, `USB_MANUFACTURER "TIPL"` | Shows a readable port name in OpenPnP |
| Head motor swap | `SWAP_HEAD_MOTORS_IJ` **off** | Only for one customer machine with crossed L/R rotation cables. Keep it off for standard builds |

## Sources

This folder holds everything that differs from the Opulo `rev05` tree. GPLv3 applies.

- [`config/Configuration.h`](config/Configuration.h), [`config/Configuration_adv.h`](config/Configuration_adv.h): full configuration files.
- [`config/pins_PLACESTATION_REV5.h`](config/pins_PLACESTATION_REV5.h): pin map. Goes in `Marlin/src/pins/stm32f4/`.
- [`config/marlin_placestation_rev5.json`](config/marlin_placestation_rev5.json): PlatformIO board. Goes in `buildroot/share/PlatformIO/boards/`.
- [`config/platformio-env-Placestation_REV5.ini`](config/platformio-env-Placestation_REV5.ini): the `[env:Placestation_REV5]` section for `ini/stm32f4.ini`.
- [`config/board-registration.txt`](config/board-registration.txt): the `BOARD_PLACESTATION_REV5` lines in `boards.h` and `pins.h`.
- [`patches/`](patches/): `git format-patch` series of every PlaceStation change, applied in order on top of the received REV05 tree.

| Patch | Change |
|---|---|
| 0001 | Sensorless Z, optional I/J head-motor swap |
| 0002 | Gentle sensorless homing currents, deeper buffers, input shaping prepared |
| 0003 | 16 microsteps on X/Y, hybrid stealthChop/spreadCycle (from Jorropo's REV5 Marlin) |
| 0004 | USB product name `PlaceStation`, manufacturer `TIPL` |
| 0005 | Input shaping down to 10 Hz, X/Y max feedrate 500 mm/s |
| 0006 | Z homes to MAX (N1 up) |

## Build

1. Take the Opulo `rev05` Marlin tree and apply `patches/` in order with `git am patches/*.patch`, or copy the files from `config/` into place.
2. In VS Code with PlatformIO, build environment **`Placestation_REV5`**.
3. The binary lands in `.pio/build/Placestation_REV5/firmware.bin`.

## Flashing (USB DFU)

The board has no bootloader of its own. Firmware is written at the start of flash through the STM32's built-in DFU bootloader.

1. Switch OpenPnP's machine **off** so the serial port is free.
2. **Turn 24 V off** and keep only USB connected (see the note below).
3. Hold **BOOT**, short **RESET**, release RESET, and keep holding BOOT.
4. Check that the Mac or PC lists a DFU device (`dfu-util -l` shows `0483:df11`), then upload from PlatformIO.
5. Release BOOT after the upload finishes.

**Only run `M502` + `M500` after a flash if you want factory defaults.** `M502` wipes every value saved on the board (steps/mm, currents, StallGuard thresholds, home offsets). Run `M503` first and keep a copy.

### Why DFU entry is flaky on REV05

When BOOT is held, the STM32F407's built-in bootloader listens on USART1, USART3, CAN2 and USB at the same time, and the first interface that sees activity wins.
On REV05, three of those listening pins are TMC2209 DIAG lines:

| Bootloader pin | REV05 use |
|---|---|
| PB11 (USART3 RX) | Y_DIAG |
| PC11 (USART3 RX, alternate) | I/J DIAG |
| PB5 (CAN2 RX) | Z_DIAG |

A blip on any of them while the bootloader starts makes it pick USART3 or CAN2, and USB DFU never shows up.

**Fixes:**
- **Reliable today:** flash over SWD with an ST-Link V2 (PA13 SWDIO, PA14 SWCLK, GND, 3.3 V) and `upload_protocol = stlink`. This bypasses the built-in bootloader completely.
- **Next board revision:** move the DIAG lines off PB11, PC11 and PB5, or add 10 kΩ pull-downs.
- **Planned:** a small USB-only bootloader, so firmware updates go over the normal USB cable with no buttons.

## Tuning notes (30 Nov 2026)

Measured on a new PS 4.2 machine with the top camera over a fiducial. Full details are in [`../../docs/2026-11-30-bringup-reliability-and-speed.md`](../../docs/2026-11-30-bringup-reliability-and-speed.md).

- **Acceleration:** 5000 mm/s² at 500 mm/s runs 40 long moves with no measurable drift (0.001 / 0.007 mm). **8000 mm/s² lost steps on Y** (1.9 mm), so 5000 is the ceiling on the current motors and currents.
- **Input shaping:** swept 0, 12–27 Hz and 30–70 Hz. At 5000 mm/s² it cuts camera settle from 0.18 s to about 0.12 s, but adds about 40 ms to every move, so the net gain is roughly 0.03 s. It is left **off**. Re-test after any change to the head's mass or stiffness.
- **Homing vibration:** X/Y homing is quiet. Y homing from far away can still hit hard, because Y and Y2 share one StallGuard threshold and stall at different moments. Next firmware step: separate Y/Y2 sensitivity and a 40 mm/s homing speed. OpenPnP's visual homing corrects the resulting 0.3–0.9 mm homing scatter on every home.

## Upstream

| Project | Repository | License |
|---|---|---|
| Marlin | https://github.com/MarlinFirmware/Marlin | GPLv3 |
| Opulo's fork (base) | https://github.com/sphawes/Marlin (`rev05` branch) | GPLv3 |
| Jorropo's LumenPnP REV5 Marlin (microstep and hybrid-threshold settings) | https://github.com/Jorropo/Marlin | GPLv3 |

## License

GPLv3. See [`../../licenses/GPL-v3.txt`](../../licenses/GPL-v3.txt).
