/* Command interpreter (see docs/PROTOCOL.md). Hardware-independent: it only
 * turns a parser event into a response frame, so it compiles on the PC
 * (tests/test_interpreter_c.py) and on the STM32 unchanged. */
#ifndef INTERPRETER_H
#define INTERPRETER_H

#include "protocol.h"

#define FW_VERSION_MAJOR 0u
#define FW_VERSION_MINOR 1u

#define RESPONSE_FLAG 0x80u

typedef enum {
    ST_OK = 0x00,
    ST_BAD_CRC = 0x01,
    ST_BAD_LEN = 0x02,
    ST_UNKNOWN_CMD = 0x03,
    ST_BAD_PARAM = 0x04,
    ST_BUSY = 0x05
} cmd_status_t;

typedef enum {
    CMD_GET_VERSION = 0x01,
    CMD_GPIO_WRITE = 0x02,
    CMD_GPIO_READ = 0x03,
    CMD_GPIO_LATENCY = 0x04,
    CMD_PWM_SET = 0x10,
    CMD_PWM_MEASURE = 0x11,
    CMD_DAC_SET = 0x20,
    CMD_ADC_READ = 0x21,
    CMD_RESET = 0x30
} cmd_id_t;

typedef struct {
    uint8_t reset_requested; /* set by RESET; main loop resets after sending the reply */
} interp_t;

void interp_init(interp_t *it);

/* Builds the response for one parser event into out (>= PROTO_MAX_FRAME bytes).
 * Returns the response size, or 0 when nothing must be sent (PROTO_NONE).
 *  - PROTO_FRAME_OK : executes the command, replies with CMD | 0x80
 *  - PROTO_BAD_CRC  : replies BAD_CRC, SEQ/CMD taken from the corrupted frame
 *  - PROTO_BAD_LEN  : replies BAD_LEN with SEQ = 0 and CMD = 0x80 (the frame
 *                     was never read, so SEQ and CMD are unknown) */
size_t interp_handle(interp_t *it, proto_event_t ev, const proto_parser_t *p,
                     uint8_t *out);

#endif /* INTERPRETER_H */
