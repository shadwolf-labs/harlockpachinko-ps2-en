"""
Sony PSS movies (PS2): an MPEG-2 program stream with the sound in "private
stream 1" packets. Game-independent.

Video packets: stream id 0xE0 (MPEG-2 video, any normal player reads it).
Sound packets: stream id 0xBD; each payload starts with 4 bytes
(0xFF = sub-stream id, then 3 more bytes) and the sound data follows. Joined
together, the sound data is an "SShd"/"SSbd" stream:

  "SShd" u32 size (0x18)
         u32 type        1 = 16-bit PCM (seen in Headhunter)
         u32 rate        e.g. 48000
         u32 channels    e.g. 2
         u32 interleave  bytes per channel block, e.g. 0x200
         u32 loop start, u32 loop end (0xFFFFFFFF = none)
  "SSbd" u32 data size, then the data: channel blocks of `interleave` bytes
         (left, right, left, ...)

Byte order of the PCM samples: LITTLE-endian (measured on Headhunter's
movies: read little-endian the sound is smooth, about 200 average change
between samples; read big-endian it is noise, about 16,000). See
docs/FORMATS.md.
"""
import struct

SUB_HEADER = 4  # bytes in front of the sound data in each 0xBD payload


def packets(data):
    """Walk an MPEG program stream; yield (stream id, payload bytes)."""
    i, n = 0, len(data)
    while i + 6 <= n:
        if data[i:i + 3] != b"\x00\x00\x01":
            j = data.find(b"\x00\x00\x01", i + 1)
            if j < 0:
                return
            i = j
            continue
        sid = data[i + 3]
        if sid == 0xBA:  # pack header
            i += 14 + (data[i + 13] & 7) if data[i + 4] >> 6 == 1 else 12
            continue
        if sid == 0xB9:  # program end
            i += 4
            continue
        if sid < 0xBB:   # not a packet start code; keep searching
            i += 3
            continue
        ln = struct.unpack_from(">H", data, i + 4)[0]
        body = data[i + 6:i + 6 + ln]
        if sid in (0xBD,) or 0xC0 <= sid <= 0xEF:
            if len(body) >= 3 and body[0] >> 6 == 2:  # MPEG-2 packet header
                body = body[3 + body[2]:]
        yield sid, body
        i += 6 + ln


def split(data):
    """Return (video elementary stream, joined sound stream, sound packet count)."""
    video, sound, count = bytearray(), bytearray(), 0
    for sid, payload in packets(data):
        if sid == 0xE0:
            video += payload
        elif sid == 0xBD and payload[:1] == b"\xff":
            sound += payload[SUB_HEADER:]
            count += 1
    return bytes(video), bytes(sound), count


def parse_sound_header(sound):
    """Read SShd/SSbd. Returns a dict, the data offset, or raises ValueError."""
    if sound[:4] != b"SShd":
        raise ValueError("no SShd sound header")
    hsize = struct.unpack_from("<I", sound, 4)[0]
    typ, rate, channels, interleave, loop_s, loop_e = struct.unpack_from("<6I", sound, 8)
    pos = 8 + hsize
    if sound[pos:pos + 4] != b"SSbd":
        raise ValueError("no SSbd after SShd")
    size = struct.unpack_from("<I", sound, pos + 4)[0]
    info = dict(type=typ, rate=rate, channels=channels, interleave=interleave,
                loop_start=loop_s, loop_end=loop_e, data_size=size)
    return info, pos + 8


def deinterleave_pcm16(data, channels, interleave, big_endian=False):
    """PCM16 channel blocks -> interleaved little-endian frames (WAV order)."""
    import array
    block = interleave * channels
    whole = len(data) // block * block
    chans = [bytearray() for _ in range(channels)]
    for b in range(0, whole, block):
        for c in range(channels):
            chans[c] += data[b + c * interleave: b + (c + 1) * interleave]
    arrays = []
    for c in chans:
        a = array.array("h", bytes(c))
        if big_endian:
            a.byteswap()
        arrays.append(a)
    out = array.array("h", bytes(2 * len(arrays[0]) * channels))
    for c, a in enumerate(arrays):
        out[c::channels] = a
    return out
