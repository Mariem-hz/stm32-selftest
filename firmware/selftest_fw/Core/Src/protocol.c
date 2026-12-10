#include "protocol.h"

#ifdef PROTO_HOST_TEST
#include <stdlib.h>
#endif

enum { ST_SOF = 0, ST_LEN, ST_BODY, ST_CRC_HI, ST_CRC_LO };

uint16_t proto_crc16(const uint8_t *data, size_t n)
{
    uint16_t crc = 0xFFFFu; /* CRC-16/CCITT-FALSE */
    for (size_t i = 0; i < n; i++) {
        crc ^= (uint16_t)((uint16_t)data[i] << 8);
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u)
                                  : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

size_t proto_encode(uint8_t *out, uint8_t seq, uint8_t cmd,
                    const uint8_t *data, uint8_t dlen)
{
    if (dlen > PROTO_MAX_DATA) {
        return 0;
    }
    out[0] = PROTO_SOF;
    out[1] = (uint8_t)(1u + dlen);
    out[2] = seq;
    out[3] = cmd;
    for (uint8_t i = 0; i < dlen; i++) {
        out[4 + i] = data[i];
    }
    uint16_t crc = proto_crc16(&out[1], (size_t)dlen + 3u);
    out[4 + dlen] = (uint8_t)(crc >> 8);
    out[5 + dlen] = (uint8_t)(crc & 0xFFu);
    return (size_t)dlen + 6u;
}

void proto_init(proto_parser_t *p)
{
    p->state = ST_SOF;
    p->len = 0;
    p->idx = 0;
    p->crc_hi = 0;
}

void proto_reset(proto_parser_t *p)
{
    proto_init(p);
}

proto_event_t proto_feed(proto_parser_t *p, uint8_t b)
{
    switch (p->state) {
    case ST_SOF:
        if (b == PROTO_SOF) {
            p->state = ST_LEN;
        }
        return PROTO_NONE;

    case ST_LEN:
        if (b < 1u || b > PROTO_MAX_PAYLOAD) {
            p->state = ST_SOF;
            return PROTO_BAD_LEN;
        }
        p->len = b;
        p->buf[0] = b;
        p->idx = 1;
        p->state = ST_BODY;
        return PROTO_NONE;

    case ST_BODY:
        p->buf[p->idx++] = b;
        if (p->idx == (uint8_t)(p->len + 2u)) { /* LEN + SEQ + CMD/DATA */
            p->state = ST_CRC_HI;
        }
        return PROTO_NONE;

    case ST_CRC_HI:
        p->crc_hi = b;
        p->state = ST_CRC_LO;
        return PROTO_NONE;

    case ST_CRC_LO: {
        uint16_t rx = (uint16_t)(((uint16_t)p->crc_hi << 8) | b);
        p->state = ST_SOF;
        if (proto_crc16(p->buf, (size_t)p->len + 2u) != rx) {
            return PROTO_BAD_CRC;
        }
        return PROTO_FRAME_OK;
    }

    default:
        p->state = ST_SOF;
        return PROTO_NONE;
    }
}

uint8_t proto_frame_seq(const proto_parser_t *p) { return p->buf[1]; }
uint8_t proto_frame_cmd(const proto_parser_t *p) { return p->buf[2]; }
const uint8_t *proto_frame_data(const proto_parser_t *p) { return &p->buf[3]; }
uint8_t proto_frame_dlen(const proto_parser_t *p) { return (uint8_t)(p->len - 1u); }

#ifdef PROTO_HOST_TEST
proto_parser_t *proto_test_new(void)
{
    proto_parser_t *p = malloc(sizeof *p);
    if (p) {
        proto_init(p);
    }
    return p;
}

void proto_test_free(proto_parser_t *p)
{
    free(p);
}
#endif
