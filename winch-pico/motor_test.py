from machine import Pin, PWM, disable_irq, enable_irq
import time

# ESP32 GPIO setup
MOTOR_PWM_PIN = 18
MOTOR_DIR_PIN = 19
SERVO_PIN = 25
RECEIVER_PIN = 26   
HOME_LIMIT_PIN = 27      # Switch to GND when pressed (active LOW).
ENCODER_A_PIN = 23       # Encoder A after level shifter.
ENCODER_B_PIN = 22       # Encoder B after level shifter.

MODE = "RUN"             # Options: "CALIBRATE" or "RUN"
DIRECTION = "RETRACT"    # In RUN mode: "DEPLOY" or "RETRACT"
COUNTS_PER_9FT = 190000  # Set to the measured absolute encoder count for 9 ft.
PWM_FREQUENCY = 20000
MOTOR_SPEED_PERCENT = 80 # Start at low speed.
DEPLOY_DIR_VALUE = 0     # Swap 1 and 0 if physical rotation is reversed.
RETRACT_DIR_VALUE = 1
ENCODER_PRINT_INTERVAL_MS = 250  # Console readout speed.

motor_pwm = PWM(Pin(MOTOR_PWM_PIN))
motor_pwm.freq(PWM_FREQUENCY)
motor_pwm.duty_u16(0)
motor_dir = Pin(MOTOR_DIR_PIN, Pin.OUT, value=0)
home_limit = Pin(HOME_LIMIT_PIN, Pin.IN, Pin.PULL_UP)
encoder_a = Pin(ENCODER_A_PIN, Pin.IN, Pin.PULL_UP)
encoder_b = Pin(ENCODER_B_PIN, Pin.IN, Pin.PULL_UP)

encoder_count = 0
previous_encoder_state = (encoder_a.value() << 1) | encoder_b.value()
QUADRATURE = (0, -1, 1, 0,
              1, 0, 0, -1,
              -1, 0, 0, 1,
              0, 1, -1, 0)

def encoder_changed(pin):
    global encoder_count, previous_encoder_state
    state = (encoder_a.value() << 1) | encoder_b.value()
    encoder_count += QUADRATURE[(previous_encoder_state << 2) | state]
    previous_encoder_state = state

encoder_a.irq(trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, handler=encoder_changed)
encoder_b.irq(trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, handler=encoder_changed)

def read_encoder():
    irq_state = disable_irq()
    count = encoder_count
    enable_irq(irq_state)
    return count

def motor_stop():
    motor_pwm.duty_u16(0)

def motor_run(direction):
    motor_stop()         # Brief pause before switching logic lines
    time.sleep_ms(10)
    motor_dir.value(direction)
    time.sleep_ms(10)     # Gives DIR hardware pin time to stabilize
    motor_pwm.duty_u16(int(65535 * MOTOR_SPEED_PERCENT / 100))

motor_stop()

# ---------------------------------------------------------
# CALIBRATE MODE
# ---------------------------------------------------------
if MODE == "CALIBRATE":
    print("CALIBRATION ONLY: motor output remains OFF.")
    print("Record count, move exactly 9 ft of rope by hand, then read the count again.")
    print("Use abs(final_count - starting_count) as COUNTS_PER_9FT.")
    print("Starting encoder count:", read_encoder())
    
    last_print = time.ticks_ms()
    while True:
        now = time.ticks_ms()
        if time.ticks_diff(now, last_print) >= ENCODER_PRINT_INTERVAL_MS:
            print("A:", encoder_a.value(),
                  "B:", encoder_b.value(),
                  "count:", read_encoder())
            last_print = now
        time.sleep_ms(10)

# ---------------------------------------------------------
# RUN MODE
# ---------------------------------------------------------
elif MODE == "RUN":
    if DIRECTION not in ("DEPLOY", "RETRACT"):
        raise ValueError("DIRECTION must be DEPLOY or RETRACT")
    if COUNTS_PER_9FT <= 0:
        raise ValueError("Set COUNTS_PER_9FT from calibration before running")

    start_count = read_encoder()
    motor_direction = DEPLOY_DIR_VALUE if DIRECTION == "DEPLOY" else RETRACT_DIR_VALUE
    last_print = time.ticks_ms()
    
    print("Home limit pin startup state:", home_limit.value())
    print("Starting", DIRECTION, "test for calibrated 9 ft. Keep clear.")
    motor_run(motor_direction)
    
    try:
        while True:
            count = read_encoder()
            moved = abs(count - start_count)
            
            if moved >= COUNTS_PER_9FT:
                print("Target distance reached.")
                break
                
            # Must move > 100 counts before allowing home switch stop (prevents instant trip at start)
            if DIRECTION == "RETRACT" and moved > 100 and home_limit.value() == 0:
                print("Home switch reached during retraction; stopping.")
                break
                
            now = time.ticks_ms()
            if time.ticks_diff(now, last_print) >= ENCODER_PRINT_INTERVAL_MS:
                print(DIRECTION, "| Current count:", count,
                      "| Moved:", moved, "Target:", COUNTS_PER_9FT)
                last_print = now
            time.sleep_ms(10)
    finally:
        motor_stop()
        
    final_count = read_encoder()
    final_moved = abs(final_count - start_count)
    print("Test stopped. Encoder:", final_count, "Counts moved:", final_moved)

else:
    motor_stop()
    raise ValueError("MODE must be CALIBRATE or RUN")