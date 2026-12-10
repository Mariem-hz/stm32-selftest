"""Tests that talk to the real board. Skipped unless --port is given.
The command interpreter is firmware/interpreter.c; these tests need it flashed on the board."""
import pytest

from host import frame
from host.protocol import Cmd, Status

pytestmark = pytest.mark.hardware


def test_get_version_answers_ok(link):
    resp = link.transact(Cmd.GET_VERSION)
    assert resp.data[0] == Status.OK
    assert len(resp.data) == 3  # status, major, minor


@pytest.mark.req("REQ-PROTO-01")
def test_bad_crc_is_rejected(link):
    raw = bytearray(frame.encode(1, Cmd.GET_VERSION))
    raw[-1] ^= 0xFF
    link.send_raw(bytes(raw))
    resp = link.read_frame()
    assert resp.data[0] == Status.BAD_CRC


@pytest.mark.req("REQ-PROTO-02")
def test_unknown_command_is_rejected(link):
    resp = link.transact(0x7F)
    assert resp.data[0] == Status.UNKNOWN_CMD
