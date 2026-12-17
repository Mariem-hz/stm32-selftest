"""GPIO commands at C level: the interpreter is compiled with gcc and wired to a
fake board (PD0 connected to PD1). These tests check the logic, not the hardware."""
import pytest

from host import frame
from host.protocol import Cmd, Status

from test_interpreter_c import board, lib, send  # noqa: F401  (shared fixtures)


@pytest.fixture
def gpio_board(lib, board):  # noqa: F811
    lib.glue_enable_fake_hw(board)
    return board


@pytest.mark.req("REQ-GPIO-01")
@pytest.mark.parametrize("level", [0, 1])
def test_read_returns_last_written_level(lib, gpio_board, level):
    (w,) = send(lib, gpio_board, frame.encode(1, Cmd.GPIO_WRITE, bytes([level])))
    assert list(w.data) == [Status.OK]
    (r,) = send(lib, gpio_board, frame.encode(2, Cmd.GPIO_READ))
    assert list(r.data) == [Status.OK, level]


@pytest.mark.req("REQ-GPIO-01")
def test_write_read_sequence(lib, gpio_board):
    for i, level in enumerate([1, 0, 0, 1, 1, 0, 1, 0]):
        send(lib, gpio_board, frame.encode(i, Cmd.GPIO_WRITE, bytes([level])))
        (r,) = send(lib, gpio_board, frame.encode(i, Cmd.GPIO_READ))
        assert r.data[1] == level


@pytest.mark.parametrize("level", [2, 255])
def test_write_rejects_level_above_one(lib, gpio_board, level):
    (w,) = send(lib, gpio_board, frame.encode(3, Cmd.GPIO_WRITE, bytes([level])))
    assert w.data[0] == Status.BAD_PARAM


def test_write_rejected_value_does_not_change_the_output(lib, gpio_board):
    send(lib, gpio_board, frame.encode(1, Cmd.GPIO_WRITE, b"\x01"))
    send(lib, gpio_board, frame.encode(2, Cmd.GPIO_WRITE, b"\x07"))
    (r,) = send(lib, gpio_board, frame.encode(3, Cmd.GPIO_READ))
    assert r.data[1] == 1


@pytest.mark.parametrize("data", [b"", b"\x00\x01"])
def test_write_with_wrong_data_size_is_bad_len(lib, gpio_board, data):
    (w,) = send(lib, gpio_board, frame.encode(4, Cmd.GPIO_WRITE, data))
    assert w.data[0] == Status.BAD_LEN


def test_read_with_data_is_bad_len(lib, gpio_board):
    (r,) = send(lib, gpio_board, frame.encode(5, Cmd.GPIO_READ, b"\x00"))
    assert r.data[0] == Status.BAD_LEN


@pytest.mark.req("REQ-GPIO-02")
def test_latency_is_returned_big_endian(lib, gpio_board):
    lib.glue_set_latency(0x0123, 0)
    (r,) = send(lib, gpio_board, frame.encode(6, Cmd.GPIO_LATENCY))
    assert list(r.data) == [Status.OK, 0x01, 0x23]


@pytest.mark.req("REQ-GPIO-02")
def test_latency_timeout_is_reported(lib, gpio_board):
    lib.glue_set_latency(0, 1)
    (r,) = send(lib, gpio_board, frame.encode(7, Cmd.GPIO_LATENCY))
    assert list(r.data) == [Status.TIMEOUT]


def test_gpio_commands_without_hardware_are_unknown(lib, board):  # noqa: F811
    for cmd in (Cmd.GPIO_READ, Cmd.GPIO_LATENCY):
        (r,) = send(lib, board, frame.encode(8, cmd))
        assert r.data[0] == Status.UNKNOWN_CMD
