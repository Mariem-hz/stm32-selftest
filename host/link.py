#Utilise pyserial pour communiquer avec la carte via un port série
"""Serial link to the board. pyserial is imported lazily so the codec and its
tests work on a machine without pyserial or without any hardware.

NOTE: not exercised against real hardware yet; validate it on your board.
"""
from . import frame
from .protocol import RESPONSE_FLAG


class SerialLink:
    def __init__(self, port: str, baud: int = 115200, timeout: float = 0.5):
        import serial  # lazy import (pip install pyserial)

        self._ser = serial.Serial(port, baud, timeout=timeout)
        self._seq = 0

    def close(self) -> None:
        self._ser.close()

    def send_raw(self, data: bytes) -> None:
        """Send arbitrary bytes (used for fault injection)."""
        self._ser.write(data)

    def flush_input(self) -> None:
        """Drop bytes already received (answers left over from a previous test)."""
        self._ser.reset_input_buffer()    

    def read_frame(self) -> frame.Frame:
        """Read one response frame; raises frame.Truncated on timeout."""
        head = self._ser.read(2)  # SOF + LEN
        if len(head) < 2:
            raise frame.Truncated("timeout waiting for response header")
        rest = self._ser.read(head[1] + 3)  # SEQ + (CMD+DATA) + CRC(2)
        return frame.decode(head + rest)

    def transact(self, cmd: int, data: bytes = b"") -> frame.Frame:
        seq = self._seq
        self._seq = (self._seq + 1) & 0xFF
        self._ser.reset_input_buffer()
        self.send_raw(frame.encode(seq, cmd, data))
        resp = self.read_frame()
        if resp.seq != seq or resp.cmd != (cmd | RESPONSE_FLAG):
            raise frame.FrameError(
                f"unexpected response seq={resp.seq} cmd=0x{resp.cmd:02X}"
            )
        return resp
