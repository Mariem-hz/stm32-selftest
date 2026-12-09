# UART Command Protocol (draft v0.1)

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
0x00 OK | 0x01 BAD_CRC | 0x02 BAD_LEN | 0x03 UNKNOWN_CMD | 0x04 BAD_PARAM | 0x05 BUSY

## Commands
| ID | Name | DATA | Response DATA |
|----|------|------|---------------|
| 0x01 | GET_VERSION | none | major, minor |
| 0x02 | GPIO_WRITE | level (0/1) | status |
| 0x03 | GPIO_READ | none | level (read through loopback) |
| 0x04 | GPIO_LATENCY | none | latency in us (u16) |
| 0x10 | PWM_SET | freq_hz (u16), duty_permille (u16) | status |
| 0x11 | PWM_MEASURE | none | measured duty_permille (u16) |
| 0x20 | DAC_SET | value (u12) | status |
| 0x21 | ADC_READ | none | value (u12) |
| 0x30 | RESET | none | status |

## Requirements (examples, traceability IDs)
- REQ-PROTO-01: invalid CRC shall be rejected with BAD_CRC.
- REQ-PROTO-02: unknown command shall return UNKNOWN_CMD.
- REQ-GPIO-01: GPIO read shall match last GPIO write (loopback).
- REQ-PWM-01: measured duty shall be within +/- [x]% of requested duty.
- REQ-ADC-01: ADC reading shall follow DAC value within +/- [x] LSB.
- REQ-ROB-01: firmware shall recover after a truncated frame (timeout).

Tests are tagged with @pytest.mark.req("REQ-...") so the report maps each
requirement to its tests and results.
