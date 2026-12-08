import struct
import sys
import os

def lzo1x_decompress(src: bytes, out_len: int) -> bytes:
    """Decompress raw LZO1X stream (standard miniLZO / LZO1X-1)."""
    ip = 0
    n = len(src)
    out = bytearray()

    def copy_match(m_pos, length):
        for _ in range(length):
            out.append(out[m_pos])
            m_pos += 1

    if n == 0:
        return b""

    out = bytearray()
    ip = 0
    state = "top"

    t = src[ip]
    if t > 17:
        ip += 1
        t -= 17
        if t < 4:
            state = "match_next"
        else:
            out.extend(src[ip:ip+t]); ip += t
            state = "first_literal_run"

    while True:
        if state == "top":
            t = src[ip]; ip += 1
            if t >= 16:
                state = "match"
                continue
            if t == 0:
                while src[ip] == 0:
                    t += 255
                    ip += 1
                t += 15 + src[ip]; ip += 1
            out.extend(src[ip:ip+t+3]); ip += t + 3
            state = "first_literal_run"

        if state == "first_literal_run":
            t = src[ip]; ip += 1
            if t >= 16:
                state = "match"
                continue
            m_pos = len(out) - 1 - 0x800
            m_pos -= (t >> 2)
            m_pos -= (src[ip] << 2); ip += 1
            copy_match(m_pos, 3)
            state = "match_done"

        if state == "match":
            if t >= 64:
                m_pos = len(out) - 1
                m_pos -= (t >> 2) & 7
                m_pos -= (src[ip] << 3); ip += 1
                length = (t >> 5) - 1 + 2
                copy_match(m_pos, length)
                state = "match_done"
            elif t >= 32:
                length = t & 31
                if length == 0:
                    while src[ip] == 0:
                        length += 255
                        ip += 1
                    length += 31 + src[ip]; ip += 1
                m_pos = len(out) - 1
                v = struct.unpack_from("<H", src, ip)[0]; ip += 2
                m_pos -= (v >> 2)
                copy_match(m_pos, length + 2)
                state = "match_done"
            elif t >= 16:
                m_pos = len(out)
                m_pos -= (t & 8) << 11
                length = t & 7
                if length == 0:
                    while src[ip] == 0:
                        length += 255
                        ip += 1
                    length += 7 + src[ip]; ip += 1
                v = struct.unpack_from("<H", src, ip)[0]; ip += 2
                m_pos -= (v >> 2)
                if m_pos == len(out):
                    # EOF marker
                    break
                m_pos -= 0x4000
                copy_match(m_pos, length + 2)
                state = "match_done"
            else:
                m_pos = len(out) - 1
                m_pos -= (t >> 2)
                m_pos -= (src[ip] << 2); ip += 1
                copy_match(m_pos, 2)
                state = "match_done"

        if state == "match_done":
            t = src[ip - 2] & 3
            if t == 0:
                state = "top"
                continue
            # match_next
            out.extend(src[ip:ip+t]); ip += t
            t = src[ip]; ip += 1
            state = "match"

        if state == "match_next":
            out.extend(src[ip:ip+t]); ip += t
            t = src[ip]; ip += 1
            state = "match"

    return bytes(out)

def read_rfa(path):
    with open(path, "rb") as f:
        data = f.read()
    dir_off, compressed = struct.unpack_from("<II", data, 0)
    pos = dir_off
    num_files = struct.unpack_from("<I", data, pos)[0]; pos += 4
    entries = []
    for _ in range(num_files):
        nlen = struct.unpack_from("<I", data, pos)[0]; pos += 4
        name = data[pos:pos+nlen].decode("latin1"); pos += nlen
        csz, usz, doff, u1, u2, u3 = struct.unpack_from("<IIIIII", data, pos); pos += 24
        entries.append((name, csz, usz, doff, compressed))
    return data, entries

def extract_entry(data, entry):
    name, csz, usz, doff, compressed = entry
    raw = data[doff:doff+csz]
    if not compressed:
        return raw
    if csz == 0 and usz == 0:
        return b""
    num_blocks = struct.unpack_from("<I", raw, 0)[0]
    headers = []
    p = 4
    for _ in range(num_blocks):
        b_csz, b_usz, b_off = struct.unpack_from("<III", raw, p); p += 12
        headers.append((b_csz, b_usz, b_off))
    data_start = 4 + 12 * num_blocks
    out = bytearray()
    for b_csz, b_usz, b_off in headers:
        if b_usz == 0:
            continue
        block = raw[data_start + b_off : data_start + b_off + b_csz]
        if b_csz == b_usz:
            try:
                dec = lzo1x_decompress(block, b_usz)
                if len(dec) == b_usz:
                    out.extend(dec)
                    continue
            except Exception:
                pass
            out.extend(block)
        else:
            dec = lzo1x_decompress(block, b_usz)
            out.extend(dec)
    return bytes(out)

def write_uncompressed_rfa(out_path: str, header_156: bytes, file_items: list[tuple[str, bytes]]):
    """Write an uncompressed BF1942 .rfa archive preserving the 156-byte header template."""
    assert len(header_156) == 0x9c
    buf = bytearray()
    buf.extend(b"\x00" * 8)
    buf.extend(header_156[8:0x9c])

    offsets = []
    for name, content in file_items:
        off = len(buf)
        buf.extend(content)
        offsets.append((name, len(content), off))

    dir_off = len(buf)
    buf.extend(struct.pack("<I", len(offsets)))
    for name, sz, off in offsets:
        nb = name.encode("latin1")
        buf.extend(struct.pack("<I", len(nb)))
        buf.extend(nb)
        buf.extend(struct.pack("<IIIIII", sz, sz, off, 0x1321e0, 0, 0))
    buf.extend(b"\x00\x00\x00\x00")

    struct.pack_into("<II", buf, 0, dir_off, 0)
    with open(out_path, "wb") as f:
        f.write(buf)

def patch_rfa(rfa_path: str, replacements: dict[str, bytes], backup_path: str = None):
    """Update or add entries in an RFA archive, optionally backing up the original first."""
    with open(rfa_path, "rb") as f:
        orig = f.read()
    if backup_path and not os.path.exists(backup_path):
        os.makedirs(os.path.dirname(backup_path), exist_ok=True)
        with open(backup_path, "wb") as bf:
            bf.write(orig)

    data, entries = read_rfa(rfa_path)
    rep_low = {k.lower(): (k, v) for k, v in replacements.items()}
    used = set()
    items = []
    for e in entries:
        low = e[0].lower()
        if low in rep_low:
            _, new_bytes = rep_low[low]
            items.append((e[0], new_bytes))
            used.add(low)
        else:
            raw_bytes = extract_entry(data, e)
            assert len(raw_bytes) == e[2], f"Decompress mismatch for {e[0]}"
            items.append((e[0], raw_bytes))
    for low, (orig_name, new_bytes) in rep_low.items():
        if low not in used:
            items.append((orig_name, new_bytes))

    tmp_path = rfa_path + ".tmp"
    write_uncompressed_rfa(tmp_path, orig[:0x9c], items)
    # Verify round-trip read
    vd, ventries = read_rfa(tmp_path)
    assert len(ventries) == len(items)
    for ve, (_, expected) in zip(ventries, items):
        got = extract_entry(vd, ve)
        assert got == expected, f"Verification mismatch on {ve[0]}"
    os.replace(tmp_path, rfa_path)
    return len(items)

if __name__ == "__main__":
    cmd = sys.argv[1]
    path = sys.argv[2]
    data, entries = read_rfa(path)
    if cmd == "list":
        for e in entries:
            print(f"{e[2]:8d}  {e[0]}")
    elif cmd == "cat":
        target = sys.argv[3].lower()
        for e in entries:
            if e[0].lower() == target or target in e[0].lower():
                content = extract_entry(data, e)
                print(f"=== {e[0]} ({len(content)} bytes) ===")
                print(content.decode("latin1", errors="replace"))
    elif cmd == "grep":
        pat = sys.argv[3].lower()
        for e in entries:
            if e[0].lower().endswith((".con", ".inc", ".ai", ".txt", ".cfg")):
                try:
                    content = extract_entry(data, e).decode("latin1", errors="replace")
                    for idx, line in enumerate(content.splitlines(), 1):
                        if pat in line.lower():
                            print(f"{e[0]}:{idx}: {line}")
                except Exception as ex:
                    print(f"ERR {e[0]}: {ex}", file=sys.stderr)
