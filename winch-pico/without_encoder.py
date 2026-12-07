from machine import Pin, PWM, time_pulse_us
from time import ticks_ms, ticks_diff

UP_IS_HIGH = True  # True if physical UP reads about 1900 us
UNWIND_DIR = 1     # Change to 0 if UP physically winds the line in
MAX_RUN_MS = 200_000
CENTER_HOLD_MS = 300
MOTOR_DUTY = int(0.10 * 65535)

pwm_pin = Pin(16, Pin.OUT, value=0)
motor_dir = Pin(17, Pin.OUT, value=0)
receiver = Pin(13, Pin.IN, Pin.PULL_DOWN)
home = Pin(10, Pin.IN, Pin.PULL_UP)  # Pressed = 0
motor_pwm = PWM(pwm_pin, freq=20_000, duty_u16=0)

CENTER, UNWIND, REWIND = range(3)
active_command = None
center_since = None
armed = False

try:
    print("Timed test ready. Hold Switch 1 in the middle.")

    while True:
        pulse = time_pulse_us(receiver, 1, 25_000)
        now = ticks_ms()

        if 900 <= pulse < 1350:
            command = REWIND if UP_IS_HIGH else UNWIND
        elif 1350 <= pulse <= 1650:
            command = CENTER
        elif 1650 < pulse <= 2100:
            command = UNWIND if UP_IS_HIGH else REWIND
        else:
            command = None

        if active_command is not None:
            reason = None
            if command is None:
                reason = "Receiver signal missing or invalid."
            elif command != active_command:
                reason = "Switch moved."
            elif active_command == REWIND and home.value() == 0:
                reason = "Home switch pressed."
            elif ticks_diff(now, run_started) >= MAX_RUN_MS:
                reason = "20-second limit reached."

            if reason is not None:
                motor_pwm.duty_u16(0)
                active_command = None
                center_since = None
                armed = False
                print(reason, "Motor stopped.")
            continue

        if command == CENTER:
            if center_since is None:
                center_since = now
            armed = ticks_diff(now, center_since) >= CENTER_HOLD_MS
            continue

        center_since = None
        if command is None:
            armed = False
            continue
        if not armed:
            continue
        armed = False

        if command == REWIND and home.value() == 0:
            print("Already at home.")
            continue

        motor_dir.value(UNWIND_DIR if command == UNWIND else 1 - UNWIND_DIR)
        active_command = command
        run_started = ticks_ms()
        motor_pwm.duty_u16(MOTOR_DUTY)
        print("Unwinding." if command == UNWIND else "Rewinding.")

finally:
    motor_pwm.duty_u16(0)
    motor_pwm.deinit()
    pwm_pin.init(Pin.OUT, value=0)