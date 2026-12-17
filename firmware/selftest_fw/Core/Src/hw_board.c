#include "hw_board.h"
#include "main.h"   /* pulls in the HAL */

/* Loopback wire: PD0 (output) -> PD1 (input, EXTI1 on both edges). */
#define LOOP_OUT_PORT  GPIOD
#define LOOP_OUT_PIN   GPIO_PIN_0
#define LOOP_IN_PORT   GPIOD
#define LOOP_IN_PIN    GPIO_PIN_1

#define LATENCY_TIMEOUT_MS  10u

static volatile uint32_t exti_cycles;   /* DWT->CYCCNT captured in the EXTI callback */
static volatile uint8_t  exti_seen;

void hw_board_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;   /* enable the trace unit */
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;              /* start the cycle counter */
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

const hw_ops_t hw_board_ops = {
    .gpio_write = board_gpio_write,
    .gpio_read = board_gpio_read,
    .gpio_latency_cycles = board_gpio_latency_cycles,
};
