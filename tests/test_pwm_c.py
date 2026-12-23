"""PWM commands at C level: the interpreter is compiled with gcc and wired to a
fake board whose capture input sees exactly the duty that was set. These tests
check the logic (ranges, sizes, encoding), not the timers."""
import pytest

from host import frame
from host.protocol import Cmd, Status

from test_interpreter_c import board, lib, send  # noqa: F401  (shared fixtures)


def pwm_data(freq, duty):
    return bytes([freq >> 8, freq & 0xFF, duty >> 8, duty & 0xFF])


@pytest.fixture
def pwm_board(lib, board):  # noqa: F811
    lib.glue_enable_fake_hw(board)
    return board


def test_set_passes_freq_and_duty_big_endian(lib, pwm_board):
    # 1000 Hz and 500 permille is DATA = 03 E8 01 F4 (docs/PROTOCOL.md)
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, bytes([0x03, 0xE8, 0x01, 0xF4])))
    assert list(r.data) == [Status.OK]
    assert lib.glue_pwm_freq() == 1000
    assert lib.glue_pwm_duty() == 500


@pytest.mark.req("REQ-PWM-01")
def test_measure_returns_duty_big_endian(lib, pwm_board):
    send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, pwm_data(1000, 750)))
    (r,) = send(lib, pwm_board, frame.encode(2, Cmd.PWM_MEASURE))
    assert list(r.data) == [Status.OK, 0x02, 0xEE]   # 750 = 0x02EE


@pytest.mark.req("REQ-PWM-02")
@pytest.mark.parametrize("duty", [0, 1000])
def test_extreme_duties_are_accepted_and_measured(lib, pwm_board, duty):
    (s,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, pwm_data(1000, duty)))
    assert s.data[0] == Status.OK
    (r,) = send(lib, pwm_board, frame.encode(2, Cmd.PWM_MEASURE))
    assert (r.data[1] << 8) | r.data[2] == duty


@pytest.mark.parametrize("freq", [10, 20000])
def test_frequency_limits_are_accepted(lib, pwm_board, freq):
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, pwm_data(freq, 500)))
    assert r.data[0] == Status.OK


@pytest.mark.req("REQ-PWM-03")
@pytest.mark.parametrize("freq", [0, 9, 20001, 65535])
def test_frequency_out_of_range_is_bad_param(lib, pwm_board, freq):
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, pwm_data(freq, 500)))
    assert r.data[0] == Status.BAD_PARAM


@pytest.mark.req("REQ-PWM-03")
@pytest.mark.parametrize("duty", [1001, 65535])
def test_duty_above_1000_is_bad_param(lib, pwm_board, duty):
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, pwm_data(1000, duty)))
    assert r.data[0] == Status.BAD_PARAM


@pytest.mark.req("REQ-PWM-03")
def test_rejected_parameters_do_not_change_the_output(lib, pwm_board):
    send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, pwm_data(2000, 250)))
    send(lib, pwm_board, frame.encode(2, Cmd.PWM_SET, pwm_data(9, 900)))
    assert lib.glue_pwm_freq() == 2000
    assert lib.glue_pwm_duty() == 250


@pytest.mark.parametrize("size", [0, 3, 5])
def test_set_with_wrong_data_size_is_bad_len(lib, pwm_board, size):
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_SET, bytes(size)))
    assert r.data[0] == Status.BAD_LEN


def test_measure_with_data_is_bad_len(lib, pwm_board):
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_MEASURE, b"\x00"))
    assert r.data[0] == Status.BAD_LEN


def test_measure_failure_is_reported_as_timeout(lib, pwm_board):
    lib.glue_set_pwm_fail(1)
    (r,) = send(lib, pwm_board, frame.encode(1, Cmd.PWM_MEASURE))
    assert list(r.data) == [Status.TIMEOUT]


def test_pwm_commands_without_hardware_are_unknown(lib, board):  # noqa: F811
    (a,) = send(lib, board, frame.encode(1, Cmd.PWM_SET, pwm_data(1000, 500)))
    (b,) = send(lib, board, frame.encode(2, Cmd.PWM_MEASURE))
    assert a.data[0] == Status.UNKNOWN_CMD
    assert b.data[0] == Status.UNKNOWN_CMD
