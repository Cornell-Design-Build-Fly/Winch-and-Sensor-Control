from machine import Pin, time_pulse_us  # type: ignore[reportMissingImports]  # MicroPython built-in
from time import ticks_ms, ticks_diff

receiver = Pin(14, Pin.IN, Pin.PULL_DOWN)  # Receiver signal -> GP14
lights = Pin(17, Pin.OUT)                  # GP17 -> MOSFET IN

TEST_NO_SIGNAL = True       # Set False before flight
NO_SIGNAL_DELAY_MS = 10000  # Wait 10 seconds
DEMO_MODE_MS = 3000         # Hold each demo mode for 3 seconds
FLASH_INTERVAL_MS = 500     # Flash on/off every 0.5 seconds

OFF_BELOW_US = 1300
FLASH_ABOVE_US = 1700

lights.value(0)
mode = "OFF"
last_mode = None
last_valid_signal = ticks_ms()
demo_active = False
demo_index = 0
demo_mode_started = ticks_ms()
flash_started = ticks_ms()
flash_on = False

demo_modes = ("OFF", "ON", "FLASH")

while True:
    pulse_us = time_pulse_us(receiver, 1, 30000)
    now = ticks_ms()

    if 900 <= pulse_us <= 2100:
        # Valid receiver-style pulse: use its position.
        last_valid_signal = now
        demo_active = False

        if pulse_us < OFF_BELOW_US:
            mode = "OFF"
        elif pulse_us < FLASH_ABOVE_US:
            mode = "ON"
        else:
            mode = "FLASH"

    elif TEST_NO_SIGNAL and ticks_diff(now, last_valid_signal) >= NO_SIGNAL_DELAY_MS:
        # No signal for 10 seconds: cycle through the test modes.
        if not demo_active:
            demo_active = True
            demo_index = 0
            demo_mode_started = now
        elif ticks_diff(now, demo_mode_started) >= DEMO_MODE_MS:
            demo_index = (demo_index + 1) % len(demo_modes)
            demo_mode_started = now

        mode = demo_modes[demo_index]

    else:
        # No signal during normal operation: lights off.
        mode = "OFF"

    if mode != last_mode:
        print("Light mode:", mode)
        last_mode = mode
        flash_on = (mode == "FLASH")
        flash_started = now

    if mode == "OFF":
        lights.value(0)
    elif mode == "ON":
        lights.value(1)
    else:  # FLASH
        if ticks_diff(now, flash_started) >= FLASH_INTERVAL_MS:
            flash_on = not flash_on
            flash_started = now
        lights.value(1 if flash_on else 0)