"""Frame codec: SOF | LEN | SEQ | CMD | DATA | CRC16 (CRC-16/CCITT-FALSE over LEN..DATA)."""
#C'est le fichier qui construit et analyse les trames.
from dataclasses import dataclass

from .protocol import MAX_DATA, MAX_PAYLOAD, SOF


class FrameError(Exception):
    """Base class for every decoding error."""


class BadSof(FrameError):
    pass


class BadLen(FrameError):
    pass


class Truncated(FrameError):
    pass


class BadCrc(FrameError):
    pass


@dataclass(frozen=True)
class Frame:
    seq: int
    cmd: int
    data: bytes = b""


#Le calcul CRC16.
def crc16_ccitt_false(data: bytes, crc: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor."""
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

#encode() : transforme les informations en octets.
def encode(seq: int, cmd: int, data: bytes = b"") -> bytes:
    if not 0 <= seq <= 0xFF:
        raise ValueError("seq must fit in one byte")
    if not 0 <= cmd <= 0xFF:
        raise ValueError("cmd must fit in one byte")
    if len(data) > MAX_DATA:
        raise ValueError(f"data too long ({len(data)} > {MAX_DATA})")
    body = bytes([1 + len(data), seq, cmd]) + bytes(data)
    return bytes([SOF]) + body + crc16_ccitt_false(body).to_bytes(2, "big")


#decode() : vérifie les octets reçus et extrait les informations.
def decode(raw: bytes) -> Frame:
    """Decode exactly one complete frame, raising a FrameError subclass otherwise."""
    if len(raw) < 1:
        raise Truncated("empty input")
    if raw[0] != SOF:
        raise BadSof(f"expected 0x{SOF:02X}, got 0x{raw[0]:02X}")
    if len(raw) < 2:
        raise Truncated("missing LEN")
    length = raw[1]
    if not 1 <= length <= MAX_PAYLOAD:
        raise BadLen(f"LEN={length} outside 1..{MAX_PAYLOAD}")
    total = length + 5  # SOF + LEN + SEQ + (CMD+DATA) + CRC(2)
    if len(raw) < total:
        raise Truncated(f"need {total} bytes, got {len(raw)}")
    if len(raw) > total:
        raise FrameError(f"{len(raw) - total} trailing byte(s)")
    received = int.from_bytes(raw[total - 2:total], "big")
    if crc16_ccitt_false(raw[1:total - 2]) != received:
        raise BadCrc("CRC mismatch")
    return Frame(seq=raw[2], cmd=raw[3], data=bytes(raw[4:total - 2]))
