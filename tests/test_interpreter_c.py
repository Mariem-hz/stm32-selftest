"""The C command interpreter (the code that runs on the STM32) is compiled
with gcc and driven byte by byte, like the real UART would."""
import ctypes
import shutil
import subprocess
from pathlib import Path

import pytest

from host import frame
from host.protocol import Cmd, Status

FIRMWARE = Path(__file__).resolve().parent.parent / "firmware"
EVENT_NONE = 0


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not available")
    out = tmp_path_factory.mktemp("cbuild_interp") / "libinterp.so"
    subprocess.run(
        ["gcc", "-shared", "-fPIC", "-std=c99", "-Wall", "-Wextra", "-Werror",
         "-DPROTO_HOST_TEST", "-o", str(out),
         str(FIRMWARE / "protocol.c"), str(FIRMWARE / "interpreter.c"),
         str(FIRMWARE / "interp_test_glue.c")],
        check=True,
    )
    c = ctypes.CDLL(str(out))
    c.glue_new.restype = ctypes.c_void_p
    c.glue_free.argtypes = [ctypes.c_void_p]
    c.glue_feed.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_char_p]
    c.glue_feed.restype = ctypes.c_int
    c.glue_reset_requested.argtypes = [ctypes.c_void_p]
    c.glue_reset_requested.restype = ctypes.c_int
    c.glue_parser_reset.argtypes = [ctypes.c_void_p]
    c.glue_enable_fake_hw.argtypes = [ctypes.c_void_p]
    c.glue_set_latency.argtypes = [ctypes.c_uint16, ctypes.c_int]
    c.glue_pwm_freq.restype = ctypes.c_uint16
    c.glue_pwm_duty.restype = ctypes.c_uint16
    c.glue_set_pwm_fail.argtypes = [ctypes.c_int]
    c.glue_dac_value.restype = ctypes.c_uint16
    c.glue_set_adc_fail.argtypes = [ctypes.c_int]
    c.glue_set_dac_fail.argtypes = [ctypes.c_int]
    return c


@pytest.fixture
def board(lib):
    g = lib.glue_new()
    yield g
    lib.glue_free(g)


def send(lib, board, raw):
    """Feed bytes one at a time; return the responses decoded by the Python codec."""
    responses = []
    for byte in raw:
        buf = ctypes.create_string_buffer(80)
        n = lib.glue_feed(board, byte, buf)
        if n:
            responses.append(frame.decode(buf.raw[:n]))
    return responses


def test_get_version_replies_ok_with_version(lib, board):
    (resp,) = send(lib, board, frame.encode(7, Cmd.GET_VERSION))
    assert resp.seq == 7
    assert resp.cmd == Cmd.GET_VERSION | 0x80
    assert list(resp.data) == [Status.OK, 0, 1]


def test_get_version_with_data_is_bad_len(lib, board):
    (resp,) = send(lib, board, frame.encode(3, Cmd.GET_VERSION, b"\x00"))
    assert resp.data[0] == Status.BAD_LEN


@pytest.mark.req("REQ-PROTO-02")
def test_unknown_command(lib, board):
    (resp,) = send(lib, board, frame.encode(9, 0x7F))
    assert resp.seq == 9
    assert resp.cmd == 0x7F | 0x80
    assert resp.data[0] == Status.UNKNOWN_CMD


@pytest.mark.req("REQ-PROTO-01")
def test_bad_crc_is_answered(lib, board):
    raw = bytearray(frame.encode(1, Cmd.GET_VERSION))
    raw[-1] ^= 0xFF
    (resp,) = send(lib, board, bytes(raw))
    assert resp.data[0] == Status.BAD_CRC


@pytest.mark.req("REQ-PROTO-03")
@pytest.mark.parametrize("length", [0, 65, 255])
def test_bad_len_is_answered(lib, board, length):
    (resp,) = send(lib, board, bytes([0xA5, length]))
    assert resp.data[0] == Status.BAD_LEN


@pytest.mark.req("REQ-PROTO-04")
def test_response_echoes_seq_and_sets_response_bit(lib, board):
    for seq in (0, 1, 127, 255):
        (resp,) = send(lib, board, frame.encode(seq, Cmd.GET_VERSION))
        assert resp.seq == seq
        assert resp.cmd == Cmd.GET_VERSION | 0x80


def test_reset_replies_ok_and_requests_reset(lib, board):
    assert lib.glue_reset_requested(board) == 0
    (resp,) = send(lib, board, frame.encode(2, Cmd.RESET))
    assert resp.data[0] == Status.OK
    assert lib.glue_reset_requested(board) == 1


@pytest.mark.req("REQ-ROB-01")
def test_truncated_frame_then_parser_reset_then_valid_frame(lib, board):
    raw = frame.encode(4, Cmd.GET_VERSION)
    assert send(lib, board, raw[:3]) == []       # truncated, nothing sent
    lib.glue_parser_reset(board)                 # what the 100 ms RX timeout does
    (resp,) = send(lib, board, raw)
    assert resp.data[0] == Status.OK


@pytest.mark.req("REQ-ROB-02")
def test_burst_of_invalid_frames_then_valid_frame(lib, board):
    bad = bytearray(frame.encode(1, Cmd.GET_VERSION))
    bad[-1] ^= 0x55
    for _ in range(100):
        (resp,) = send(lib, board, bytes(bad))
        assert resp.data[0] == Status.BAD_CRC
    (resp,) = send(lib, board, frame.encode(8, Cmd.GET_VERSION))
    assert resp.data[0] == Status.OK and resp.seq == 8
