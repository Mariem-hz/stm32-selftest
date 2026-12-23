# Requirements

Every pytest test carries `@pytest.mark.req("REQ-...")`; the HTML report maps each
requirement to its tests. Thresholds in square brackets are fixed before the
measurement campaign, never after.

| ID | Requirement | Test file | Status |
|----|-------------|-----------|--------|
| REQ-PROTO-01 | A frame with an invalid CRC is rejected with BAD_CRC. | test_protocol_hw.py, test_interpreter_c.py | C level: passing. Board: to run (day 2) |
| REQ-PROTO-02 | An unknown command returns UNKNOWN_CMD. | test_protocol_hw.py, test_interpreter_c.py | C level: passing. Board: to run (day 2) |
| REQ-PROTO-03 | A LEN outside 1..64 returns BAD_LEN. | test_interpreter_c.py, test_robustness.py | C level: passing. Board: to write |
| REQ-PROTO-04 | The response echoes SEQ and uses CMD OR 0x80. | test_interpreter_c.py | C level: passing |
| REQ-GPIO-01 | GPIO_READ returns the last level written by GPIO_WRITE. | test_gpio.py, test_gpio_c.py | C level: passing. Board: to run |
| REQ-GPIO-02 | GPIO_LATENCY returns the EXTI latency (in CPU cycles, converted to microseconds by the PC). | test_gpio.py, test_gpio_c.py | C level: passing. Board: to run |
| REQ-PWM-01 | Measured duty cycle is within +/- 1 % (10 permille) of the requested duty, from 10 Hz to 20 kHz. Threshold fixed on 17/12/2026, before any PWM measurement. | test_pwm.py, test_pwm_c.py | C level: passing. Board: to run |
| REQ-PWM-02 | Duty cycles of 0 % and 100 % are detected without edges. | test_pwm.py, test_pwm_c.py | C level: passing. Board: to run |
| REQ-PWM-03 | An out-of-range PWM parameter returns BAD_PARAM. | test_pwm.py, test_pwm_c.py | C level: passing. Board: to run |
| REQ-ADC-01 | ADC reading follows the DAC value within +/- [..] LSB. | test_adc_dac.py | To write (day 5) |
| REQ-ADC-02 | Offset and gain are measured over the full range. | test_adc_dac.py | To write (day 5) |
| REQ-ROB-01 | After a truncated frame, the firmware resynchronises. | test_interpreter_c.py, test_robustness.py | C level: passing. Board: to run (day 5) |
| REQ-ROB-02 | After a burst of invalid frames, a valid frame is processed. | test_interpreter_c.py, test_robustness.py | C level: passing. Board: to run (day 5) |

"C level" means the C code compiled with gcc on the PC. It validates the logic,
not the hardware: only runs on the real board count as measurements.
