#include "hw_board.h"
#include "main.h"   /* pulls in the HAL */

/* Loopback wire: PD0 (output) -> PD1 (input, EXTI1 on both edges). */
#define LOOP_OUT_PORT  GPIOD
#define LOOP_OUT_PIN   GPIO_PIN_0
#define LOOP_IN_PORT   GPIOD
#define LOOP_IN_PIN    GPIO_PIN_1

#define LATENCY_TIMEOUT_MS  10u

/* PWM loopback: TIM1_CH1 (PE9) generates, TIM9 (PE5, PWM-input) measures. */
extern TIM_HandleTypeDef htim1;
extern TIM_HandleTypeDef htim9;
extern DAC_HandleTypeDef hdac;
extern ADC_HandleTypeDef hadc1;

#define ADC_AVERAGE_SHIFT   4u        /* 2^4 = 16 conversions averaged */
#define ADC_TIMEOUT_MS      10u

#define TIMER_CLK_HZ     168000000u   /* APB2 timers: 2 x 84 MHz (see docs/WIRING.md) */
#define PWM_MAX_TICKS    65000u       /* keeps one period inside the 16-bit counter */
#define PWM_IN_PORT      GPIOE
#define PWM_IN_PIN       GPIO_PIN_5

static uint16_t pwm_freq_hz;          /* 0 until PWM_SET has been called */
static uint8_t  pwm_started;

static volatile uint32_t exti_cycles;   /* DWT->CYCCNT captured in the EXTI callback */
static volatile uint8_t  exti_seen;

void hw_board_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;   /* enable the trace unit */
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;              /* start the cycle counter */
    HAL_DAC_SetValue(&hdac, DAC_CHANNEL_1, DAC_ALIGN_12B_R, 0u);
    HAL_DAC_Start(&hdac, DAC_CHANNEL_1);              /* output stays at code 0 */
}

/* Called by the HAL from EXTI1_IRQHandler. Both edges of PD1 come here. */
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
    if (GPIO_Pin == LOOP_IN_PIN) {
        exti_cycles = DWT->CYCCNT;
        exti_seen = 1;
    }
}

static void board_gpio_write(uint8_t level)
{
    HAL_GPIO_WritePin(LOOP_OUT_PORT, LOOP_OUT_PIN,
                      level ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static uint8_t board_gpio_read(void)
{
    return (HAL_GPIO_ReadPin(LOOP_IN_PORT, LOOP_IN_PIN) == GPIO_PIN_SET) ? 1u : 0u;
}

/* Latency = DWT cycles between the write to PD0 and the entry in the EXTI
 * callback. It therefore includes the interrupt entry and the HAL handler. */
static int board_gpio_latency_cycles(uint16_t *cycles)
{
    LOOP_OUT_PORT->BSRR = (uint32_t)LOOP_OUT_PIN << 16;   /* PD0 low */
    HAL_Delay(2);

    exti_seen = 0;
    const uint32_t t0 = DWT->CYCCNT;
    LOOP_OUT_PORT->BSRR = LOOP_OUT_PIN;                    /* PD0 high: rising edge */

    const uint32_t start = HAL_GetTick();
    while (!exti_seen) {
        if ((HAL_GetTick() - start) > LATENCY_TIMEOUT_MS) {
            return 0;   /* no edge seen: wire missing or EXTI not configured */
        }
    }

    const uint32_t delta = exti_cycles - t0;   /* unsigned: correct across a wrap */
    *cycles = (delta > 0xFFFFu) ? 0xFFFFu : (uint16_t)delta;
    return 1;
}
/* PWM_SET: choose PSC so that one period fits in 16 bits, then ARR and CCR1.
 * TIM9 gets the same PSC, so its period also fits and the duty is a pure ratio. */
static int board_pwm_set(uint16_t freq_hz, uint16_t duty_permille)
{
    const uint32_t ticks  = TIMER_CLK_HZ / freq_hz;
    const uint32_t psc    = ticks / PWM_MAX_TICKS;
    const uint32_t period = ticks / (psc + 1u);              /* ARR + 1 */
    const uint32_t pulse  = (period * duty_permille) / 1000u; /* 0 = low, period = high */

    __HAL_TIM_SET_PRESCALER(&htim1, psc);
    __HAL_TIM_SET_AUTORELOAD(&htim1, period - 1u);
    __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, pulse);
    htim1.Instance->EGR = TIM_EGR_UG;                         /* load the new values now */

    /* TIM9 must count the whole period: with a small ARR (CubeMX default is 0)
     * the counter wraps at once and every capture reads 0. */
    __HAL_TIM_SET_PRESCALER(&htim9, psc);
    __HAL_TIM_SET_AUTORELOAD(&htim9, 0xFFFFu);
    htim9.Instance->EGR = TIM_EGR_UG;

    if (!pwm_started) {
        if (HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1) != HAL_OK) {
            return 0;
        }
        pwm_started = 1;
    }
    pwm_freq_hz = freq_hz;
    return 1;
}

/* Waits for a capture flag on TIM9; returns 1 if it was set within timeout_ms. */
static int wait_capture(uint32_t flag, uint32_t timeout_ms)
{
    const uint32_t start = HAL_GetTick();
    while (!__HAL_TIM_GET_FLAG(&htim9, flag)) {
        if ((HAL_GetTick() - start) > timeout_ms) {
            return 0;
        }
    }
    return 1;
}

/* PWM_MEASURE: the first rising edge only restarts the counter, so the period
 * and the pulse width are read at the second one. No edge at all means the
 * signal is stuck (duty 0 % or 100 %): the level of PE5 gives the answer. */
static int board_pwm_measure(uint16_t *duty_permille)
{
    const uint32_t wait_ms = (pwm_freq_hz == 0u) ? 20u : (1000u / pwm_freq_hz) + 5u;
    int ok = 1;

    __HAL_TIM_CLEAR_FLAG(&htim9, TIM_FLAG_CC1 | TIM_FLAG_CC2 | TIM_FLAG_CC1OF | TIM_FLAG_CC2OF);
    HAL_TIM_IC_Start(&htim9, TIM_CHANNEL_1);
    HAL_TIM_IC_Start(&htim9, TIM_CHANNEL_2);

    if (!wait_capture(TIM_FLAG_CC1, wait_ms)) {
        /* no edge: constant level */
        *duty_permille = (HAL_GPIO_ReadPin(PWM_IN_PORT, PWM_IN_PIN) == GPIO_PIN_SET) ? 1000u : 0u;
    } else {
        __HAL_TIM_CLEAR_FLAG(&htim9, TIM_FLAG_CC1 | TIM_FLAG_CC2);
        if (!wait_capture(TIM_FLAG_CC1, wait_ms)) {
            ok = 0;   /* one edge only: not a stable PWM */
        } else {
            const uint32_t period = HAL_TIM_ReadCapturedValue(&htim9, TIM_CHANNEL_1);
            const uint32_t pulse  = HAL_TIM_ReadCapturedValue(&htim9, TIM_CHANNEL_2);
            if (period == 0u) {
                ok = 0;
            } else {
                uint32_t d = (pulse * 1000u + period / 2u) / period;
                *duty_permille = (uint16_t)((d > 1000u) ? 1000u : d);
            }
        }
    }

    HAL_TIM_IC_Stop(&htim9, TIM_CHANNEL_1);
    HAL_TIM_IC_Stop(&htim9, TIM_CHANNEL_2);
    return ok;
}
static int board_dac_set(uint16_t value)
{
    if (HAL_DAC_SetValue(&hdac, DAC_CHANNEL_1, DAC_ALIGN_12B_R, value) != HAL_OK) {
        return 0;
    }
    return 1;
}

/* Average of 16 software-triggered conversions, rounded to nearest. */
static int board_adc_read(uint16_t *value)
{
    uint32_t sum = 0;
    for (uint32_t i = 0; i < (1u << ADC_AVERAGE_SHIFT); i++) {
        if (HAL_ADC_Start(&hadc1) != HAL_OK) {
            return 0;
        }
        if (HAL_ADC_PollForConversion(&hadc1, ADC_TIMEOUT_MS) != HAL_OK) {
            HAL_ADC_Stop(&hadc1);
            return 0;
        }
        sum += HAL_ADC_GetValue(&hadc1);
        HAL_ADC_Stop(&hadc1);
    }
    *value = (uint16_t)((sum + (1u << (ADC_AVERAGE_SHIFT - 1u))) >> ADC_AVERAGE_SHIFT);
    return 1;
}
const hw_ops_t hw_board_ops = {
    .gpio_write = board_gpio_write,
    .gpio_read = board_gpio_read,
    .gpio_latency_cycles = board_gpio_latency_cycles,
    .pwm_set = board_pwm_set,
    .pwm_measure = board_pwm_measure,
	.dac_set = board_dac_set,
	.adc_read = board_adc_read,
};
