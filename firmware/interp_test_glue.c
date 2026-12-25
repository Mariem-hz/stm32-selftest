/* PC-only glue for tests/test_interpreter_c.py and tests/test_gpio_c.py.
 * Not part of the STM32 build. */
#ifdef PROTO_HOST_TEST
#include <stdlib.h>
#include "interpreter.h"

/* Fake board: PD0 is wired to PD1, so a read returns the last level written. */
static uint8_t fake_level;
static int fake_latency_timeout;
static uint16_t fake_latency_cycles = 40;

static void fake_gpio_write(uint8_t level) { fake_level = level; }
static uint8_t fake_gpio_read(void) { return fake_level; }
static int fake_gpio_latency(uint16_t *cycles)
{
    if (fake_latency_timeout) {
        return 0;
    }
    *cycles = fake_latency_cycles;
    return 1;
}

/* Fake PWM: the capture input sees exactly the duty that was set. */
static uint16_t fake_pwm_freq;
static uint16_t fake_pwm_duty;
static int fake_pwm_fail;

static int fake_pwm_set(uint16_t freq_hz, uint16_t duty_permille)
{
    fake_pwm_freq = freq_hz;
    fake_pwm_duty = duty_permille;
    return 1;
}
static int fake_pwm_measure(uint16_t *duty_permille)
{
    if (fake_pwm_fail) {
        return 0;
    }
    *duty_permille = fake_pwm_duty;
    return 1;
}

static const hw_ops_t fake_hw = {
    .gpio_write = fake_gpio_write,
    .gpio_read = fake_gpio_read,
    .gpio_latency_cycles = fake_gpio_latency,
    .pwm_set = fake_pwm_set,
    .pwm_measure = fake_pwm_measure,
    .dac_set = fake_dac_set,
    .adc_read = fake_adc_read,
};

/* Fake DAC -> ADC: the ADC reads back exactly the DAC code (ideal wire). */
static uint16_t fake_dac;
static int fake_adc_fail;
static int fake_dac_fail;

static int fake_dac_set(uint16_t value)
{
    if (fake_dac_fail) {
        return 0;
    }
    fake_dac = value;
    return 1;
}
static int fake_adc_read(uint16_t *value)
{
    if (fake_adc_fail) {
        return 0;
    }
    *value = fake_dac;
    return 1;
}

typedef struct {
    proto_parser_t parser;
    interp_t interp;
} glue_t;

glue_t *glue_new(void)
{
    glue_t *g = malloc(sizeof *g);
    if (g) {
        proto_init(&g->parser);
        interp_init(&g->interp);
    }
    fake_level = 0;
    fake_latency_timeout = 0;
    fake_latency_cycles = 40;
    fake_pwm_freq = 0;
    fake_pwm_duty = 0;
    fake_pwm_fail = 0;
    fake_dac = 0; 
    fake_adc_fail = 0; 
    fake_dac_fail = 0;
    return g;
    
}

void glue_free(glue_t *g) { free(g); }

int glue_feed(glue_t *g, uint8_t byte, uint8_t *out)
{
    proto_event_t ev = proto_feed(&g->parser, byte);
    return (int)interp_handle(&g->interp, ev, &g->parser, out);
}

int glue_reset_requested(const glue_t *g) { return g->interp.reset_requested; }
void glue_parser_reset(glue_t *g) { proto_reset(&g->parser); }

void glue_enable_fake_hw(glue_t *g) { interp_set_hw(&g->interp, &fake_hw); }
void glue_set_latency(uint16_t cycles, int timeout)
{
    fake_latency_cycles = cycles;
    fake_latency_timeout = timeout;
}

uint16_t glue_pwm_freq(void) { return fake_pwm_freq; }
uint16_t glue_pwm_duty(void) { return fake_pwm_duty; }
void glue_set_pwm_fail(int fail) { fake_pwm_fail = fail; }
uint16_t glue_dac_value(void) { return fake_dac; }
void glue_set_adc_fail(int fail) { fake_adc_fail = fail; }
void glue_set_dac_fail(int fail) { fake_dac_fail = fail; }
#endif
