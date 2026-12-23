# Wiring and CubeMX configuration (STM32F4DISCOVERY, STM32F407VGT6)

> Pin choices below are proposed from the F407 pin-mux tables and the
> Discovery schematic (UM1472). Before soldering/wiring, confirm each pin is
> on a header of your board revision. Mark each line "verified" when done.

## 1. Loopback wires (board only, no external parts except the UART adapter)

| # | Test path | From (output) | To (input) | Peripheral |
|---|-----------|---------------|------------|------------|
| 1 | GPIO -> EXTI | PD0 (GPIO out) | PD1 (EXTI1, both edges) | GPIO_WRITE/READ/LATENCY |
| 2 | PWM -> capture | PE9 (TIM1_CH1, AF1) | PE5 (TIM9_CH1, AF3) | PWM_SET / PWM_MEASURE |
| 3 | DAC -> ADC | PA4 (DAC_OUT1) | PA1 (ADC1_IN1) | DAC_SET / ADC_READ |
| 4 | UART | PA2 (USART2_TX) | adapter RX | host link |
|   |      | PA3 (USART2_RX) | adapter TX | host link |
|   |      | GND | adapter GND | common ground |

Rules: 3.3 V logic only (never a 5 V adapter level), TX crosses to RX,
power the board from its own USB (ST-LINK) connector.

## 2. UART path to the PC: important

The STM32F4DISCOVERY's on-board ST-LINK/V2 provides debug/programming only.
**It does not expose a virtual COM port** (that is a Nucleo feature). Options:

- **A. USB-UART adapter (CP2102, CH340, FT232...), 3.3 V** on USART2 as in the
  table. Simplest. Recommended.
- **B. USB CDC on the board's USB OTG FS micro-USB** (PA11/PA12). No adapter,
  but needs the CubeMX USB_DEVICE middleware and a second USB cable; more
  firmware work and a small change to how `link.py` opens the port.

Decision needed: do you own an adapter? (Check this before J1.)

## 3. Pin caveats on this board (check with a multimeter/scope)

- PA4 is also wired to the CS43L22 audio codec (I2S3_WS). Keep the codec in
  reset (PD4 low, default) so it does not load the DAC. If the DAC->ADC
  reading is off, switch to DAC_OUT2 = PA5 (shared with the accelerometer SCK,
  an input) and update README.
- PE5/PE9, PD0/PD1, PA1, PA2/PA3: free of on-board peripherals as far as the
  schematic shows. Avoid PD12-PD15 (LEDs), PB6/PB9 (codec I2C), PB10 (mic),
  PC7/PC10/PC12 (I2S), PA0 (user button).
- ADC full scale = VDDA (about 3.0 V on the Discovery). Measure it with a
  multimeter and record it; do not assume 3.3 V.

## 4. CubeMX configuration

Clock: HSE 8 MHz crystal (RCC: Crystal/Ceramic Resonator), PLL -> SYSCLK
168 MHz, APB1 42 MHz (timers 84 MHz), APB2 84 MHz (timers 168 MHz).
Debug: SYS -> Serial Wire.

| Peripheral | Settings |
|-----------|----------|
| USART2 | Async, 115200 8N1, PA2 TX / PA3 RX. NVIC: USART2 global interrupt ON (RX interrupt + ring buffer, needed for the RX timeout) |
| GPIO PD0 | Output push-pull, no pull, low speed, initial low |
| GPIO PD1 / EXTI1 | EXTI mode, rising+falling edge, pull-down (defined level if the wire is missing). NVIC: EXTI1 ON |
| TIM1 CH1 (PE9) | PWM Generation CH1, mode PWM1, polarity high, pin PE9 (AF1), no pull. PSC/ARR/CCR1 set at runtime by PWM_SET (the CubeMX values are placeholders). HAL_TIM_PWM_Start enables the main output (MOE) |
| TIM9 CH1 (PE5) | PWM Input mode: CH1 rising -> period (direct TI), CH2 falling -> pulse width (indirect TI), slave mode Reset on TI1FP1. CubeMX: TIM9 Combined Channels = "PWM Input on CH1"; pin PE5 (AF3) with a **pull-down**, so the level is 0 when nothing drives it. PSC is set at runtime by PWM_SET (same value as TIM1). 32-bit not available: 16-bit counter, choose PSC so the period fits. 0 % and 100 % produce no edges: PWM_MEASURE must detect "no edge within timeout" and read PE5's level instead |
| DAC | OUT1 on PA4, output buffer ON (default); it limits the low end near 0 V, so record the measured offset as a finding |
| ADC1 | IN1 (PA1), 12-bit, single conversion, software trigger, sampling time 144 cycles (high source impedance margin), right alignment |
| DWT CYCCNT | Not in CubeMX: enable in code (`CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk; DWT->CYCCNT = 0; DWT->CTRL |= 1;`). Resolution 1/168 MHz = 5.95 ns |

Project: STM32CubeIDE, "Generate peripheral initialization as a pair of .c/.h
files" ON. Put `firmware/protocol.{h,c}` in the project's Core/Src and Core/Inc
(or add `firmware/` as a source folder).

## 5. First bring-up check (J1)

1. Flash an empty project, confirm ST-LINK detects the board (SWD).
2. USART2 echo: type in a terminal at 115200, bytes come back.
3. Only then run `pytest tests/ --port COMx` (the 3 hardware tests).
