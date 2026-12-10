#include "interpreter.h"

static size_t reply(uint8_t *out, uint8_t seq, uint8_t cmd, uint8_t status,
                    const uint8_t *extra, uint8_t extra_len)
{
    uint8_t data[PROTO_MAX_DATA];
    data[0] = status;
    for (uint8_t i = 0; i < extra_len; i++) {
        data[1 + i] = extra[i];
    }
    return proto_encode(out, seq, (uint8_t)(cmd | RESPONSE_FLAG), data,
                        (uint8_t)(1u + extra_len));
}

void interp_init(interp_t *it)
{
    it->reset_requested = 0;
}

size_t interp_handle(interp_t *it, proto_event_t ev, const proto_parser_t *p,
                     uint8_t *out)
{
    switch (ev) {
    case PROTO_NONE:
        return 0;

    case PROTO_BAD_LEN:
        return reply(out, 0, 0, ST_BAD_LEN, NULL, 0);

    case PROTO_BAD_CRC:
        return reply(out, proto_frame_seq(p), proto_frame_cmd(p), ST_BAD_CRC,
                     NULL, 0);

    case PROTO_FRAME_OK:
        break;

    default:
        return 0;
    }

    uint8_t seq = proto_frame_seq(p);
    uint8_t cmd = proto_frame_cmd(p);
    uint8_t dlen = proto_frame_dlen(p);

    switch (cmd) {
    case CMD_GET_VERSION: {
        if (dlen != 0) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        const uint8_t version[2] = { FW_VERSION_MAJOR, FW_VERSION_MINOR };
        return reply(out, seq, cmd, ST_OK, version, 2);
    }

    case CMD_RESET:
        if (dlen != 0) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        it->reset_requested = 1;
        return reply(out, seq, cmd, ST_OK, NULL, 0);

    default:
        /* Includes the hardware commands (GPIO, PWM, DAC, ADC), added on days 2-5. */
        return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
    }
}
