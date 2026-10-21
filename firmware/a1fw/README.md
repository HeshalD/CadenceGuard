# CadenceGuard A1 — Phase 1: Acquisition Engine

## What this is

A PlatformIO project, separate from your bench sanity-check sketch. It samples
all five channels continuously in the background at fixed rates and holds the
data in PSRAM ring buffers. It does not analyse or store anything permanently
yet — that's Phases 2 and 4.

## Setup

1. Install the PlatformIO extension in VS Code, if not already installed.
2. Open this folder (`a1fw/`) as a PlatformIO project — File > Open Folder.
3. Wiring is unchanged from your soldered board (same GPIO assignments as
   `config.h`, which match what you already confirmed working).
4. Build and upload. Watch the Serial Monitor at 115200 baud.

## What you should see

On boot: initialisation messages for the MPU6050, ADC timer, and I2S mic. If
the MPU6050 shows a WHO_AM_I warning, check wiring/address before going
further — everything downstream depends on this working.

Every 5 seconds, a stats block prints automatically, e.g.:

```
---- Rate check (target vs achieved) ----
Accel:   target 1000 Hz   achieved  998.2 Hz   FIFO overflows: 0
AE:      target 20000 Hz  achieved 19850.3 Hz
Current: target ~2000 Hz  achieved 1985.0 Hz  (decimated x10)
Mic:     target 16000 Hz  achieved 16000.0 Hz
Temp:    OK   last reading: 27.31 C
```

## Serial commands

Type the letter and press Enter in the Serial Monitor:

| Command | Effect |
|---|---|
| `s` | Print the rate-verification stats immediately |
| `a` | Dump last 500 accelerometer samples as CSV (x_g, y_g, z_g) |
| `e` | Dump last 2000 AE raw ADC samples |
| `c` | Dump last 500 current (decimated) samples |
| `m` | Dump last 2000 mic samples |
| `t` | Print the last temperature reading |

To plot a dump, copy the CSV output from the Serial Monitor into a `.csv`
file and load it in Python/Excel. A proper laptop-side reader arrives in
Phase 2.

## What "done" looks like for Phase 1

Run it for at least an hour and check:

1. Every channel's achieved rate is within about 1% of its target — except
   possibly AE/current, see below.
2. `FIFO overflows` stays at 0. If it climbs, the accel task isn't draining
   the FIFO often enough — this would need the drain interval in
   `accelTask()` shortened.
3. Buffer fill counts in the stats block stay sane (not stuck at 0, not
   overflowing).
4. A serial dump (`a`, `e`, `c`, `m`) gives numbers that look like real
   signals, not all-zero or pinned at the ADC rails.

## Known things to verify, not assume

- **AE/current sample rate.** `AE_TARGET_SAMPLE_RATE_HZ` in `config.h` is a
  first guess (20 kHz), sampled via a software timer calling `adc_oneshot`,
  not the ESP32's DMA-based continuous ADC. This is simpler to get working
  first, but it may not hit 20 kHz cleanly — check the achieved rate. If it's
  far short, lower the target constant and retest. If you need a genuinely
  higher rate later, the next step is the continuous ADC driver
  (`adc_continuous.h`), which is a separate piece of work — flag it if you
  hit this wall.
- **`ADC_ATTEN_DB_12`** — this constant's name has changed between ESP-IDF
  versions (older cores use `ADC_ATTEN_DB_11` for the same ~0–3.3V range). If
  the build fails on this line, swap the constant name.
- **PSRAM memory type** in `platformio.ini` (`qio_opi`) assumes Octal PSRAM,
  which matches the N16R8 part. If the board fails to boot with a PSRAM
  error, this is the first thing to check.
- **I2C bus length.** The accel task will report short-read failures
  (silently dropped batches, not crashes) if the cable to Pod A is too long
  for reliable 400kHz I2C. If achieved accel rate is unstable or low, this is
  a likely cause — see the cable-length discussion from earlier in the
  project.

## Next steps after this is verified working

- Phase 2: write recordings to the SD card once the 5V supply is available,
  and build the Python-side loader/plotter.
- Tune `AE_TARGET_SAMPLE_RATE_HZ` down (or up) based on what you actually
  observe, and record the final achieved figure — that becomes the stated AE
  band limit in the project documentation.
