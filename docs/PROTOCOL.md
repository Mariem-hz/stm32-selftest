# UART Command Protocol (v0.3)

## Frame format
| Field | Size | Description |
|-------|------|-------------|
| SOF   | 1    | 0xA5 |
| LEN   | 1    | payload length (CMD + DATA), 1..64 |
| SEQ   | 1    | sequence number, echoed in the response |
| CMD   | 1    | command ID |
| DATA  | 0..63| command arguments |
| CRC16 | 2    | CRC-16/CCITT-FALSE over LEN..DATA, big-endian |

Response: same format, CMD = request CMD | 0x80, first DATA byte = status.

## Status codes
0x00 OK | 0x01 BAD_CRC | 0x02 BAD_LEN | 0x03 UNKNOWN_CMD | 0x04 BAD_PARAM | 0x05 BUSY | 0x06 TIMEOUT

## Commands
| ID | Name | DATA | Response DATA |
|----|------|------|---------------|
| 0x01 | GET_VERSION | none | major, minor |
| 0x02 | GPIO_WRITE | level (0/1) | status |
| 0x03 | GPIO_READ | none | level (read through loopback) |
| 0x04 | GPIO_LATENCY | none | latency in CPU cycles (u16) |
| 0x10 | PWM_SET | freq_hz (u16), duty_permille (u16) | status |
| 0x11 | PWM_MEASURE | none | measured duty_permille (u16) |
| 0x20 | DAC_SET | value (u12) | status |
| 0x21 | ADC_READ | none | value (u12) |
| 0x30 | RESET | none | status |

## Multi-byte fields
All 16-bit fields are big-endian (most significant byte first), like the CRC.

| Command | Request DATA | Response DATA |
|---------|--------------|---------------|
| GET_VERSION | none | status, major, minor |
| GPIO_WRITE | level (u8, 0 or 1) | status |
| GPIO_READ | none | status, level (u8) |
| GPIO_LATENCY | none | status, latency_cycles (u16), or TIMEOUT alone |
| PWM_SET | freq_hz (u16), duty_permille (u16, 0..1000) | status |
| PWM_MEASURE | none | status, duty_permille (u16) |
| DAC_SET | value (u16, 0..4095) | status |
| ADC_READ | none | status, value (u16, 0..4095) |
| RESET | none | status |

Example: PWM_SET with 1000 Hz and 500 permille gives DATA = 03 E8 01 F4.
Every response starts with the status byte, so the values above come after it.

## Error handling (implemented in firmware/interpreter.c)
| Event | Response |
|-------|----------|
| Valid frame, known command | status OK (or the command's own error) |
| Valid frame, unknown CMD | UNKNOWN_CMD, SEQ and CMD echoed |
| Valid frame, wrong number of DATA bytes | BAD_LEN, SEQ and CMD echoed |
| CRC mismatch | BAD_CRC, SEQ and CMD read from the corrupted frame (they may be wrong) |
| LEN outside 1..64 | BAD_LEN with SEQ = 0 and CMD = 0x80 (frame never read) |
| Truncated frame | no response; the RX timeout (about 100 ms) resets the parser |

GPIO commands (0x02 to 0x04) work once the board is registered with interp_set_hw();
PWM commands (0x10, 0x11) work the same way. DAC and ADC commands (0x20, 0x21) answer
UNKNOWN_CMD until they are implemented (day 5).

## GPIO commands (v0.3)
| Command | Rules |
|---------|-------|
| GPIO_WRITE | DATA = 1 byte, 0 or 1. Other size: BAD_LEN. Value above 1: BAD_PARAM, output unchanged. |
| GPIO_READ | No DATA (else BAD_LEN). Returns the level read on the input pin. |
| GPIO_LATENCY | No DATA (else BAD_LEN). Sets the output low, waits 2 ms, then raises it and counts DWT cycles until the EXTI callback runs. No edge within 10 ms: TIMEOUT. |

The latency is sent in CPU cycles, not microseconds: at 168 MHz one cycle is 5.95 ns,
so a whole number of microseconds would hide the value (it would read 0 or 1). The PC
converts with host.protocol.cycles_to_us(). The measured time includes the interrupt
entry and the HAL handler, because it stops in HAL_GPIO_EXTI_Callback.

## PWM commands (v0.3)
| Command | Rules |
|---------|-------|
| PWM_SET | DATA = 4 bytes: freq_hz (u16) then duty_permille (u16). Other size: BAD_LEN. freq outside 10..20000 Hz or duty above 1000: BAD_PARAM, output unchanged. Timer could not start: BUSY. |
| PWM_MEASURE | No DATA (else BAD_LEN). Returns status, duty_permille (u16) read on the capture input. Edges seen only once: TIMEOUT. |

Duty is in permille (500 = 50 %). At 0 and 1000 the signal has no edges, so the capture
timer sees nothing: PWM_MEASURE then reads the level of the capture pin and answers 0
or 1000. The measurement waits at most about one period (plus 5 ms) for each of two
rising edges, so at 10 Hz a measurement takes up to about 0.2 s.

## Requirements (examples, traceability IDs)
- REQ-PROTO-01: invalid CRC shall be rejected with BAD_CRC.
- REQ-PROTO-02: unknown command shall return UNKNOWN_CMD.
- REQ-GPIO-01: GPIO read shall match last GPIO write (loopback).
- REQ-PWM-01: measured duty shall be within +/- [x]% of requested duty.
- REQ-ADC-01: ADC reading shall follow DAC value within +/- [x] LSB.
- REQ-ROB-01: firmware shall recover after a truncated frame (timeout).

Tests are tagged with @pytest.mark.req("REQ-...") so the report maps each
requirement to its tests and results.
