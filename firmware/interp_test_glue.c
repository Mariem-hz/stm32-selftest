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

static const hw_ops_t fake_hw = {
    .gpio_write = fake_gpio_write,
    .gpio_read = fake_gpio_read,
    .gpio_latency_cycles = fake_gpio_latency,
};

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
#endif