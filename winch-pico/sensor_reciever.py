from machine import Pin, time_pulse_us
from time import ticks_ms, ticks_diff

receiver = Pin(14, Pin.IN, Pin.PULL_DOWN)
lights = Pin(17, Pin.OUT, value=0)

UP_IS_HIGH = True
LOW_THRESHOLD_US = 1300
HIGH_THRESHOLD_US = 1700
SIGNAL_TIMEOUT_MS = 250
FLASH_INTERVAL_MS = 500

mode = 0  # No receiver command yet
light_on = False
last_signal = ticks_ms()
last_flash = last_signal

try:
    while True:
        pulse_us = time_pulse_us(receiver, 1, 30_000)
        now = ticks_ms()

        if 900 <= pulse_us <= 2100:
            last_signal = now

            if pulse_us < LOW_THRESHOLD_US:
                new_mode = 3 if UP_IS_HIGH else 1
            elif pulse_us > HIGH_THRESHOLD_US:
                new_mode = 1 if UP_IS_HIGH else 3
            else:
                new_mode = 2

            if new_mode != mode:
                mode = new_mode
                light_on = mode in (2, 3)
                last_flash = now
                print("Sensor Mode", mode, "| pulse:", pulse_us, "us")

        elif ticks_diff(now, last_signal) >= SIGNAL_TIMEOUT_MS:
            if mode != 0:
                print("Receiver signal lost")
            mode = 0
            light_on = False

        if mode == 3 and ticks_diff(now, last_flash) >= FLASH_INTERVAL_MS:
            light_on = not light_on
            last_flash = now

        lights.value(light_on)

finally:
    lights.value(0)