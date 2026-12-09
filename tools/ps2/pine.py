"""
PINE: PCSX2's built-in remote-control protocol (a TCP socket on this PC
only, 127.0.0.1:<PINESlot>). Game-independent.

Lets a program read and write the emulated PS2's memory and save or load
save states while the game runs, without any keyboard input.

Message: u32 total size (including itself), u8 opcode, arguments.
Reply:   u32 total size, u8 result (0 = OK, 0xFF = failed), data.
"""
import socket
import struct

READ8, READ16, READ32, READ64 = 0, 1, 2, 3
WRITE8, WRITE16, WRITE32, WRITE64 = 4, 5, 6, 7
VERSION, SAVE_STATE, LOAD_STATE = 8, 9, 10
TITLE, ID, UUID, GAME_VERSION, STATUS = 11, 12, 13, 14, 15
STATUS_NAMES = {0: "running", 1: "paused", 2: "shutdown"}


class PineError(Exception):
    pass


class Pine:
    def __init__(self, port, host="127.0.0.1", timeout=5.0):
        self.s = socket.create_connection((host, port), timeout=timeout)

    def close(self):
        self.s.close()

    def _call(self, opcode, args=b""):
        msg = struct.pack("<IB", 5 + len(args), opcode) + args
        self.s.sendall(msg)
        head = self._recv(4)
        size = struct.unpack("<I", head)[0]
        body = self._recv(size - 4)
        if body[0] != 0:
            raise PineError(f"PCSX2 refused opcode {opcode}")
        return body[1:]

    def _recv(self, n):
        out = b""
        while len(out) < n:
            chunk = self.s.recv(n - len(out))
            if not chunk:
                raise PineError("connection closed")
            out += chunk
        return out

    def _string(self, opcode):
        data = self._call(opcode)
        n = struct.unpack_from("<I", data)[0]
        return data[4:4 + n].split(b"\0")[0].decode("utf-8", "replace")

    # memory (addresses are the PS2's own, e.g. 0x0058AC38)
    def read8(self, addr):
        return self._call(READ8, struct.pack("<I", addr))[0]

    def read32(self, addr):
        return struct.unpack("<I", self._call(READ32, struct.pack("<I", addr)))[0]

    def read32_many(self, addrs):
        """Read many 32-bit words in one message (PINE batches commands:
        one reply with one result byte, then each command's answer)."""
        out = []
        for i in range(0, len(addrs), 4096):
            part = addrs[i:i + 4096]
            args = b"".join(struct.pack("<BI", READ32, a) for a in part)
            msg = struct.pack("<I", 4 + len(args)) + args
            self.s.sendall(msg)
            head = self._recv(4)
            size = struct.unpack("<I", head)[0]
            body = self._recv(size - 4)
            if body[0] != 0:
                raise PineError("PCSX2 refused a batched read")
            out += list(struct.unpack("<%dI" % len(part), body[1:1 + 4 * len(part)]))
        return out

    def write8(self, addr, value):
        self._call(WRITE8, struct.pack("<IB", addr, value & 0xFF))

    def write32(self, addr, value):
        self._call(WRITE32, struct.pack("<II", addr, value & 0xFFFFFFFF))

    def read_block(self, addr, size):
        """Read `size` bytes (four at a time)."""
        out = bytearray()
        for a in range(addr, addr + size, 4):
            out += struct.pack("<I", self.read32(a))
        return bytes(out[:size])

    # emulator
    def version(self):
        return self._string(VERSION)

    def title(self):
        return self._string(TITLE)

    def game_id(self):
        return self._string(ID)

    def status(self):
        return STATUS_NAMES.get(struct.unpack("<I", self._call(STATUS))[0], "?")

    def save_state(self, slot):
        self._call(SAVE_STATE, bytes([slot]))

    def load_state(self, slot):
        self._call(LOAD_STATE, bytes([slot]))
