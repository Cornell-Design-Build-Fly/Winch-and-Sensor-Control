from machine import Pin, PWM, disable_irq, enable_irq, time_pulse_us
from time import ticks_ms, ticks_diff

COUNTS_PER_9FT = 200000 # Positive encoder count measured over 9 ft
MAX_RUN_MS = 30000     # Maximum motor run time in milliseconds

UP_IS_HIGH = True     # True if UP reads 1900 us; False if UP reads 1100 us
UNWIND_DIR = 1        # GP17 level that physically unwinds the spool
DEPLOY_COUNT_SIGN = 1 # Change to -1 if raw counts decrease during unwind

MOTOR_DUTY = int(0.20 * 65535)
CENTER_HOLD_MS = 300
STOP_SETTLE_MS = 300
STALL_MS = 1000

# Hold the motor command low before checking the configuration.
pwm_pin = Pin(16, Pin.OUT, value=0)
motor_dir = Pin(17, Pin.OUT, value=0)

if not isinstance(COUNTS_PER_9FT, int) or COUNTS_PER_9FT <= 0:
    raise ValueError("Set COUNTS_PER_9FT to your measured positive count.")

if not isinstance(MAX_RUN_MS, int) or MAX_RUN_MS <= 0:
    raise ValueError("Set MAX_RUN_MS to a positive timeout in milliseconds.")

receiver = Pin(13, Pin.IN, Pin.PULL_DOWN)
home = Pin(10, Pin.IN, Pin.PULL_UP)  # Pressed = 0
encoder_a = Pin(14, Pin.IN)  # Encoder A → GP15, physical pin 20
encoder_b = Pin(15, Pin.IN)  # Encoder B → GP14, physical pin 19

QUADRATURE = (
     0,  1, -1,  0,
    -1,  0,  0,  1,
     1,  0,  0, -1,
     0, -1,  1,  0,
)
raw_count = 0
previous_ab = (encoder_a.value() << 1) | encoder_b.value()


def encoder_edge(pin):
    global raw_count, previous_ab
    current_ab = (encoder_a.value() << 1) | encoder_b.value()
    raw_count += QUADRATURE[(previous_ab << 2) | current_ab]
    previous_ab = current_ab


def zero_encoder():
    global raw_count
    irq_state = disable_irq()
    raw_count = 0
    enable_irq(irq_state)


edges = Pin.IRQ_RISING | Pin.IRQ_FALLING
encoder_a.irq(handler=encoder_edge, trigger=edges, hard=True)
encoder_b.irq(handler=encoder_edge, trigger=edges, hard=True)

CENTER, DEPLOY, RETRACT = range(3)


def read_command():
    pulse = time_pulse_us(receiver, 1, 25_000)
    if 900 <= pulse < 1350:
        return RETRACT if UP_IS_HIGH else DEPLOY
    if 1350 <= pulse <= 1650:
        return CENTER
    if 1650 < pulse <= 2100:
        return DEPLOY if UP_IS_HIGH else RETRACT
    return None


motor_pwm = PWM(pwm_pin, freq=20_000, duty_u16=0)
active_command = None
center_since = None
armed = False
home_hit_at = None
homed = home.value() == 0

if homed:
    zero_encoder()

last_printed_count = 0
last_encoder_print = ticks_ms()

try:
    Pin(25, Pin.OUT, value=1)
    print("Winch ready. Hold Switch 1 in the middle.")

    while True:
        command = read_command()
        now = ticks_ms()
        at_home = home.value() == 0
        position = DEPLOY_COUNT_SIGN * raw_count

        if active_command is None:
            encoder_count = raw_count
            if (encoder_count != last_printed_count
                    and ticks_diff(now, last_encoder_print) >= 200):
                print("Raw encoder:", encoder_count,
                      "| Position:", DEPLOY_COUNT_SIGN * encoder_count)
                last_printed_count = encoder_count
                last_encoder_print = now

        if home_hit_at is not None:
            if ticks_diff(now, home_hit_at) >= STOP_SETTLE_MS:
                homed = at_home
                if homed:
                    zero_encoder()
                    print("Home confirmed. Encoder zeroed.")
                else:
                    print("Home switch released. Position unknown.")
                home_hit_at = None
            continue

        if active_command is not None:
            stop_reason = None

            if active_command == RETRACT and at_home:
                stop_reason = "Home switch pressed."
                home_hit_at = now
            elif active_command == DEPLOY and position >= COUNTS_PER_9FT:
                stop_reason = "9 ft limit reached."
            elif command != active_command:
                stop_reason = "Command changed or receiver signal lost."
            else:
                progress = position if active_command == DEPLOY else -position
                if progress > best_progress:
                    best_progress = progress
                    last_progress = now

                if ticks_diff(now, run_started) >= MAX_RUN_MS:
                    stop_reason = "Motor timeout."
                    homed = False
                elif ticks_diff(now, last_progress) >= STALL_MS:
                    stop_reason = "No encoder progress in commanded direction."
                    homed = False

            if stop_reason is not None:
                motor_pwm.duty_u16(0)
                active_command = None
                armed = False
                center_since = None
                print(stop_reason, "Motor stopped.")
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

        if command == DEPLOY:
            if not homed:
                print("Position unknown. Rewind to the home switch first.")
                continue
            if position >= COUNTS_PER_9FT:
                print("Already at the 9 ft limit.")
                continue
        elif at_home:
            home_hit_at = now
            continue

        motor_dir.value(UNWIND_DIR if command == DEPLOY else 1 - UNWIND_DIR)
        best_progress = position if command == DEPLOY else -position
        run_started = ticks_ms()
        last_progress = run_started
        active_command = command
        motor_pwm.duty_u16(MOTOR_DUTY)
        print("Unwinding." if active_command == DEPLOY else "Rewinding.")

finally:
    motor_pwm.duty_u16(0)
    motor_pwm.deinit()
    pwm_pin.init(Pin.OUT, value=0)