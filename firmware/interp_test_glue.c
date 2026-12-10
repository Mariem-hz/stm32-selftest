/* PC-only glue for tests/test_interpreter_c.py. Not part of the STM32 build. */
#ifdef PROTO_HOST_TEST
#include <stdlib.h>
#include "interpreter.h"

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
#endif
