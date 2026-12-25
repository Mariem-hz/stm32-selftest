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
    it->hw = NULL;
}

void interp_set_hw(interp_t *it, const hw_ops_t *hw)
{
    it->hw = hw;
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
    const uint8_t *data = proto_frame_data(p);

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

    case CMD_GPIO_WRITE:
        if (it->hw == NULL || it->hw->gpio_write == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 1) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        if (data[0] > 1u) {
            return reply(out, seq, cmd, ST_BAD_PARAM, NULL, 0);
        }
        it->hw->gpio_write(data[0]);
        return reply(out, seq, cmd, ST_OK, NULL, 0);

    case CMD_GPIO_READ: {
        if (it->hw == NULL || it->hw->gpio_read == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 0) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        const uint8_t level = it->hw->gpio_read() ? 1u : 0u;
        return reply(out, seq, cmd, ST_OK, &level, 1);
    }

    case CMD_GPIO_LATENCY: {
        if (it->hw == NULL || it->hw->gpio_latency_cycles == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 0) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        uint16_t cycles = 0;
        if (!it->hw->gpio_latency_cycles(&cycles)) {
            return reply(out, seq, cmd, ST_TIMEOUT, NULL, 0);
        }
        const uint8_t be[2] = { (uint8_t)(cycles >> 8), (uint8_t)(cycles & 0xFFu) };
        return reply(out, seq, cmd, ST_OK, be, 2);
    }

    case CMD_PWM_SET: {
        if (it->hw == NULL || it->hw->pwm_set == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 4) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        const uint16_t freq = (uint16_t)(((uint16_t)data[0] << 8) | data[1]);
        const uint16_t duty = (uint16_t)(((uint16_t)data[2] << 8) | data[3]);
        if (freq < PWM_FREQ_MIN_HZ || freq > PWM_FREQ_MAX_HZ || duty > PWM_DUTY_MAX) {
            return reply(out, seq, cmd, ST_BAD_PARAM, NULL, 0);
        }
        if (!it->hw->pwm_set(freq, duty)) {
            return reply(out, seq, cmd, ST_BUSY, NULL, 0);
        }
        return reply(out, seq, cmd, ST_OK, NULL, 0);
    }

    case CMD_PWM_MEASURE: {
        if (it->hw == NULL || it->hw->pwm_measure == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 0) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        uint16_t duty = 0;
        if (!it->hw->pwm_measure(&duty)) {
            return reply(out, seq, cmd, ST_TIMEOUT, NULL, 0);
        }
        const uint8_t be[2] = { (uint8_t)(duty >> 8), (uint8_t)(duty & 0xFFu) };
        return reply(out, seq, cmd, ST_OK, be, 2);
    }

    case CMD_DAC_SET: {
        if (it->hw == NULL || it->hw->dac_set == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 2) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        const uint16_t value = (uint16_t)(((uint16_t)data[0] << 8) | data[1]);
        if (value > DAC_MAX) {
            return reply(out, seq, cmd, ST_BAD_PARAM, NULL, 0);
        }
        if (!it->hw->dac_set(value)) {
            return reply(out, seq, cmd, ST_BUSY, NULL, 0);
        }
        return reply(out, seq, cmd, ST_OK, NULL, 0);
    }

    case CMD_ADC_READ: {
        if (it->hw == NULL || it->hw->adc_read == NULL) {
            return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
        }
        if (dlen != 0) {
            return reply(out, seq, cmd, ST_BAD_LEN, NULL, 0);
        }
        uint16_t value = 0;
        if (!it->hw->adc_read(&value)) {
            return reply(out, seq, cmd, ST_TIMEOUT, NULL, 0);
        }
        const uint8_t be[2] = { (uint8_t)(value >> 8), (uint8_t)(value & 0xFFu) };
        return reply(out, seq, cmd, ST_OK, be, 2);
    }

    default:
        return reply(out, seq, cmd, ST_UNKNOWN_CMD, NULL, 0);
    }
}
