#Contient les commandes et les statuts.
"""Protocol constants, shared with firmware/protocol.h (see docs/PROTOCOL.md)."""
from enum import IntEnum

SOF = 0xA5
MAX_PAYLOAD = 64          # LEN field: CMD + DATA, 1..64
MAX_DATA = MAX_PAYLOAD - 1
RESPONSE_FLAG = 0x80      # response CMD = request CMD | 0x80


class Cmd(IntEnum):
    GET_VERSION = 0x01
    GPIO_WRITE = 0x02
    GPIO_READ = 0x03
    GPIO_LATENCY = 0x04
    PWM_SET = 0x10
    PWM_MEASURE = 0x11
    DAC_SET = 0x20
    ADC_READ = 0x21
    RESET = 0x30


class Status(IntEnum):
    OK = 0x00
    BAD_CRC = 0x01
    BAD_LEN = 0x02
    UNKNOWN_CMD = 0x03
    BAD_PARAM = 0x04
    BUSY = 0x05
    TIMEOUT = 0x06

CPU_HZ = 168_000_000      # STM32F407 core clock: converts DWT cycles to time
PWM_FREQ_MIN_HZ = 10      # accepted PWM range, same values as firmware/interpreter.h
PWM_FREQ_MAX_HZ = 20000
PWM_DUTY_MAX = 1000       # duty is in permille: 1000 = 100 %
DAC_MAX = 4095

def cycles_to_us(cycles: int) -> float:
    """Convert CPU cycles (GPIO_LATENCY answer) to microseconds."""
    return cycles * 1_000_000 / CPU_HZ
