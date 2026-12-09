/* Hardware-independent UART frame protocol (see docs/PROTOCOL.md).
 * No HAL dependency: it compiles on the PC (used by the cross-check tests)
 * and on the STM32 unchanged. */
#ifndef PROTOCOL_H
#define PROTOCOL_H

#include <stddef.h>
#include <stdint.h>

#define PROTO_SOF          0xA5u
#define PROTO_MAX_PAYLOAD  64u                 /* LEN = CMD + DATA        */
#define PROTO_MAX_DATA     (PROTO_MAX_PAYLOAD - 1u)
#define PROTO_BUF_SIZE     (PROTO_MAX_PAYLOAD + 2u) /* LEN + SEQ + payload */
#define PROTO_MAX_FRAME    (PROTO_MAX_PAYLOAD + 5u)

typedef enum {
    PROTO_NONE = 0,      /* byte consumed, frame not complete   */
    PROTO_FRAME_OK = 1,  /* complete frame, CRC valid           */
    PROTO_BAD_CRC = 2,   /* complete frame, CRC wrong           */
    PROTO_BAD_LEN = 3    /* LEN outside 1..PROTO_MAX_PAYLOAD    */
} proto_event_t;

typedef struct {
    uint8_t state;
    uint8_t len;
    uint8_t idx;
    uint8_t crc_hi;
    uint8_t buf[PROTO_BUF_SIZE]; /* LEN, SEQ, CMD, DATA... */
} proto_parser_t;

uint16_t proto_crc16(const uint8_t *data, size_t n);

/* Builds a frame into out (>= PROTO_MAX_FRAME bytes). Returns its size,
 * or 0 if dlen > PROTO_MAX_DATA. */
size_t proto_encode(uint8_t *out, uint8_t seq, uint8_t cmd,
                    const uint8_t *data, uint8_t dlen);

void proto_init(proto_parser_t *p);
/* Call from a receive timeout to drop a truncated frame (REQ-ROB-01). */
void proto_reset(proto_parser_t *p);
proto_event_t proto_feed(proto_parser_t *p, uint8_t byte);

/* Valid only right after proto_feed() returned PROTO_FRAME_OK. */
uint8_t proto_frame_seq(const proto_parser_t *p);
uint8_t proto_frame_cmd(const proto_parser_t *p);
const uint8_t *proto_frame_data(const proto_parser_t *p);
uint8_t proto_frame_dlen(const proto_parser_t *p);

#ifdef PROTO_HOST_TEST
proto_parser_t *proto_test_new(void);
void proto_test_free(proto_parser_t *p);
#endif

#endif /* PROTOCOL_H */
