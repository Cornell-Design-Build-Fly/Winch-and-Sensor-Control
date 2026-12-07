from machine import Pin, time_pulse_us
from time import sleep_ms

receiver = Pin(13, Pin.IN, Pin.PULL_DOWN)
home = Pin(10, Pin.IN, Pin.PULL_UP)

while True:
    pulse = time_pulse_us(receiver, 1, 30_000)
    print("Switch 1:", pulse, "us | Home:", home.value())
    sleep_ms(200)