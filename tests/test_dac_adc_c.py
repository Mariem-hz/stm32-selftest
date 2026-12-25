"""DAC_SET and ADC_READ at C level: the interpreter is compiled with gcc and wired
to a fake board where the ADC reads back exactly the DAC code. These tests check
the logic (ranges, sizes, big-endian encoding), not the analog hardware."""
import pytest

from host import frame
from host.protocol import DAC_MAX, Cmd, Status

from test_interpreter_c import board, lib, send  # noqa: F401  (shared fixtures)


def dac_data(value):
    return bytes([value >> 8, value & 0xFF])


@pytest.fixture
def hw(lib, board):  # noqa: F811
    lib.glue_enable_fake_hw(board)
    return board


def test_dac_set_passes_value_big_endian(lib, hw):
    # 2048 = 0x0800
    (r,) = send(lib, hw, frame.encode(1, Cmd.DAC_SET, bytes([0x08, 0x00])))
    assert list(r.data) == [Status.OK]
    assert lib.glue_dac_value() == 2048


@pytest.mark.req("REQ-ADC-01")
@pytest.mark.parametrize("value", [0, 1, 2048, 4094, DAC_MAX])
def test_adc_follows_dac_on_ideal_wire(lib, hw, value):
    send(lib, hw, frame.encode(1, Cmd.DAC_SET, dac_data(value)))
    (r,) = send(lib, hw, frame.encode(2, Cmd.ADC_READ))
    assert r.data[0] == Status.OK
    assert int.from_bytes(r.data[1:3], "big") == value


@pytest.mark.req("REQ-ADC-03")
@pytest.mark.parametrize("value", [DAC_MAX + 1, 5000, 0xFFFF])
def test_dac_value_above_4095_is_bad_param_and_output_unchanged(lib, hw, value):
    send(lib, hw, frame.encode(1, Cmd.DAC_SET, dac_data(1234)))
    (r,) = send(lib, hw, frame.encode(2, Cmd.DAC_SET, dac_data(value)))
    assert r.data[0] == Status.BAD_PARAM
    assert lib.glue_dac_value() == 1234


@pytest.mark.req("REQ-ADC-03")
@pytest.mark.parametrize("data", [b"", b"\x01", b"\x00\x01\x02"])
def test_dac_set_wrong_size_is_bad_len(lib, hw, data):
    (r,) = send(lib, hw, frame.encode(1, Cmd.DAC_SET, data))
    assert r.data[0] == Status.BAD_LEN


@pytest.mark.req("REQ-ADC-03")
def test_adc_read_with_data_is_bad_len(lib, hw):
    (r,) = send(lib, hw, frame.encode(1, Cmd.ADC_READ, b"\x00"))
    assert r.data[0] == Status.BAD_LEN


def test_adc_conversion_failure_is_timeout(lib, hw):
    lib.glue_set_adc_fail(1)
    (r,) = send(lib, hw, frame.encode(1, Cmd.ADC_READ))
    assert list(r.data) == [Status.TIMEOUT]


def test_dac_failure_is_busy(lib, hw):
    lib.glue_set_dac_fail(1)
    (r,) = send(lib, hw, frame.encode(1, Cmd.DAC_SET, dac_data(100)))
    assert r.data[0] == Status.BUSY


def test_dac_and_adc_answer_unknown_cmd_without_hardware(lib, board):  # noqa: F811
    (a,) = send(lib, board, frame.encode(1, Cmd.DAC_SET, dac_data(1)))
    (b,) = send(lib, board, frame.encode(2, Cmd.ADC_READ))
    assert a.data[0] == Status.UNKNOWN_CMD
    assert b.data[0] == Status.UNKNOWN_CMD


def test_response_echoes_seq_and_response_bit(lib, hw):
    (r,) = send(lib, hw, frame.encode(77, Cmd.ADC_READ))
    assert r.seq == 77 and r.cmd == Cmd.ADC_READ | 0x80
