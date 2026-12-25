/* Command interpreter (see docs/PROTOCOL.md). Hardware-independent: it only
 * turns a parser event into a response frame. The hardware is reached through
 * a table of function pointers (hw_ops_t), so the same code runs on the PC
 * (fake hardware in the tests) and on the STM32 (firmware/hw_board.c). */
#ifndef INTERPRETER_H
#define INTERPRETER_H

#include "protocol.h"

#define FW_VERSION_MAJOR 0u
#define FW_VERSION_MINOR 1u

#define RESPONSE_FLAG 0x80u

/* Accepted PWM range (anything else answers BAD_PARAM). */
#define PWM_FREQ_MIN_HZ   10u
#define PWM_FREQ_MAX_HZ   20000u
#define PWM_DUTY_MAX      1000u   /* duty is in permille: 1000 = 100 % */

/* DAC and ADC are 12 bits: codes 0..4095 (anything above answers BAD_PARAM). */
#define DAC_MAX           4095u

typedef enum {
    ST_OK = 0x00,
    ST_BAD_CRC = 0x01,
    ST_BAD_LEN = 0x02,
    ST_UNKNOWN_CMD = 0x03,
    ST_BAD_PARAM = 0x04,
    ST_BUSY = 0x05,
    ST_TIMEOUT = 0x06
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

/* What the interpreter needs from the board. A NULL pointer means the
 * feature is not available: the command answers UNKNOWN_CMD. */
typedef struct {
    void (*gpio_write)(uint8_t level);              /* drive the loopback output */
    uint8_t (*gpio_read)(void);                     /* read the loopback input   */
    /* Measures write-to-interrupt latency in CPU cycles. Returns 1 and fills
     * *cycles on success, 0 if no edge was seen (wire missing). */
    int (*gpio_latency_cycles)(uint16_t *cycles);

    /* Starts the PWM output. Returns 1 on success, 0 if the timer could not start. */
    int (*pwm_set)(uint16_t freq_hz, uint16_t duty_permille);
    /* Measures the duty on the capture input. Returns 1 and fills *duty_permille,
     * 0 if the signal could not be measured (edges seen only once). */
    int (*pwm_measure)(uint16_t *duty_permille);

    /* Sets the DAC output (12-bit code, already range-checked). Returns 1 on success. */
    int (*dac_set)(uint16_t value);
    /* Reads the ADC (average of 16 conversions, 12-bit result). Returns 1 and fills
     * *value, 0 if a conversion did not finish in time. */
    int (*adc_read)(uint16_t *value);
} hw_ops_t;

typedef struct {
    uint8_t reset_requested; /* set by RESET; main loop resets after the reply is sent */
    const hw_ops_t *hw;      /* set with interp_set_hw(); NULL = no hardware commands */
} interp_t;

void interp_init(interp_t *it);
void interp_set_hw(interp_t *it, const hw_ops_t *hw);

/* Builds the response for one parser event into out (>= PROTO_MAX_FRAME bytes).
 * Returns the response size, or 0 when nothing must be sent. */
size_t interp_handle(interp_t *it, proto_event_t ev, const proto_parser_t *p,
                     uint8_t *out);

#endif /* INTERPRETER_H */
