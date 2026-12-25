#!/usr/bin/env python3
"""
Build a Fallout 3 .esp translation patch from Fallout3.esm + translated JSONL/JSON.

- Never modifies Fallout3.esm.
- Outputs a lightweight override .esp plugin encoded in Windows-1251 (cp1251).
- Properly nests INFO records inside DIAL Topic Children GRUPs (group_type=7)
  as required by the Gamebryo/Fallout 3 engine.
- Also adds/overrides engine-default GMST string settings (for main/pause menus).
"""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Iterator

COMPRESSED_FLAG = 0x00040000


def iter_subrecords(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    offset = 0
    length = len(data)
    next_size_override: int | None = None

    while offset + 6 <= length:
        sub_type = data[offset : offset + 4]
        raw_size = struct.unpack_from("<H", data, offset + 4)[0]
        offset += 6

        if sub_type == b"XXXX" and raw_size == 4:
            if offset + 4 > length:
                break
            next_size_override = struct.unpack_from("<I", data, offset)[0]
            offset += 4
            continue

        sub_size = next_size_override if next_size_override is not None else raw_size
        next_size_override = None

        if offset + sub_size > length:
            break

        yield sub_type, data[offset : offset + sub_size]
        offset += sub_size


def iter_records_with_parent(
    data: bytes,
    start: int = 0,
    end: int | None = None,
    parent_dial: int | None = None,
) -> Iterator[tuple[bytes, int, int, int, int, int, bytes, int | None]]:
    """Yield (rec_type, form_id, flags, revision, version, unknown, body, parent_dial_fid)."""
    if end is None:
        end = len(data)
    offset = start

    while offset + 24 <= end:
        rec_type = data[offset : offset + 4]
        size = struct.unpack_from("<I", data, offset + 4)[0]

        if rec_type == b"GRUP":
            grup_end = offset + size
            if grup_end > end or size < 24:
                break
            label = data[offset + 8 : offset + 12]
            gtype = struct.unpack_from("<i", data, offset + 12)[0]
            next_parent = struct.unpack("<I", label)[0] if gtype == 7 else parent_dial
            yield from iter_records_with_parent(data, offset + 24, grup_end, next_parent)
            offset = grup_end
        else:
            body_start = offset + 24
            body_end = body_start + size
            if body_end > end:
                break
            flags, form_id, revision, version, unknown = struct.unpack_from("<IIIHH", data, offset + 8)
            yield rec_type, form_id, flags, revision, version, unknown, data[body_start:body_end], parent_dial
            offset = body_end


def pack_subrecord(sub_type: bytes, data: bytes) -> bytes:
    if len(data) > 0xFFFF:
        return (
            b"XXXX"
            + struct.pack("<HI", 4, len(data))
            + sub_type
            + struct.pack("<H", 0)
            + data
        )
    return sub_type + struct.pack("<H", len(data)) + data


def pack_record(
    rec_type: bytes,
    form_id: int,
    flags: int,
    revision: int,
    version: int,
    unknown: int,
    body: bytes,
) -> bytes:
    clean_flags = flags & ~COMPRESSED_FLAG
    header = struct.pack("<4sIIIIHH", rec_type, len(body), clean_flags, form_id, revision, version, unknown)
    return header + body


def pack_grup(label: bytes, payload_parts: list[bytes], group_type: int = 0) -> bytes:
    payload = b"".join(payload_parts)
    group_size = 24 + len(payload)
    header = struct.pack("<4sI4sIII", b"GRUP", group_size, label, group_type, 0, 0)
    return header + payload


def encode_zstring(text: str, encoding: str) -> bytes:
    replacements = {
        "\u2019": "'",
        "\u2018": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u00a0": " ",
        "\u00ab": '"',
        "\u00bb": '"',
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode(encoding, errors="replace") + b"\x00"


def build_tes4_header(master_name: str, num_records: int, next_object_id: int) -> bytes:
    hedr = struct.pack("<fII", 0.94, num_records, next_object_id)
    body = (
        pack_subrecord(b"HEDR", hedr)
        + pack_subrecord(b"CNAM", b"fallout3-ukr\x00")
        + pack_subrecord(b"MAST", master_name.encode("ascii") + b"\x00")
        + pack_subrecord(b"DATA", struct.pack("<Q", 0))
    )
    return pack_record(b"TES4", 0, 0, 0, 15, 0, body)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Fallout 3 Ukrainian override .esp patch.")
    parser.add_argument(
        "--esm",
        type=Path,
        default=Path(r"C:\Program Files (x86)\Steam\steamapps\common\Fallout 3\Data\Fallout3.esm"),
        help="Master Fallout3.esm path.",
    )
    parser.add_argument(
        "--translations",
        type=Path,
        default=None,
        help="Optional JSONL file with translated entries (non-empty dst).",
    )
    parser.add_argument(
        "--gmst",
        type=Path,
        default=Path("translations_gmst.json"),
        help="JSON dict of {EDID: translated_text} for GMST UI strings.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/Fallout3_UKR_Menu.esp"),
        help="Output .esp patch path.",
    )
    parser.add_argument(
        "--encoding",
        default="cp1251",
        help="Target text encoding (default: cp1251).",
    )
    args = parser.parse_args()

    # Load JSONL record overrides: (rec_name, form_id) -> {(sub_name, idx): dst_text}
    overrides: dict[tuple[str, int], dict[tuple[str, int], str]] = defaultdict(dict)
    if args.translations and args.translations.is_file():
        with args.translations.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                dst = row.get("dst", "")
                if dst:
                    key = (row["rec"], int(row["form_id"], 16))
                    overrides[key][(row["sub"], int(row["idx"]))] = dst

    # Load GMST overrides by EDID
    gmst_map: dict[str, str] = {}
    if args.gmst and args.gmst.is_file():
        gmst_map = json.loads(args.gmst.read_text(encoding="utf-8"))

    # Storage
    grouped: dict[bytes, list[bytes]] = defaultdict(list)
    dial_records: dict[int, bytes] = {}
    info_by_dial: dict[int, list[bytes]] = defaultdict(list)
    dial_order: list[int] = []
    seen_dials: set[int] = set()
    seen_gmst_edids: set[str] = set()
    overridden_from_esm = 0

    raw_esm = args.esm.read_bytes()
    for rec_type, form_id, flags, revision, version, unknown, body, parent_dial in iter_records_with_parent(raw_esm):
        rec_name = rec_type.decode("ascii", errors="replace")
        rec_patches = overrides.get((rec_name, form_id))

        is_gmst_match = False
        edid = ""
        if rec_type == b"GMST":
            raw_body = zlib.decompress(body[4:]) if (flags & COMPRESSED_FLAG) else body
            for st, sd in iter_subrecords(raw_body):
                if st == b"EDID":
                    edid = sd.rstrip(b"\x00").decode("cp1252", errors="replace")
                    break
            if edid in gmst_map:
                is_gmst_match = True
                seen_gmst_edids.add(edid)

        if not rec_patches and not is_gmst_match:
            continue

        raw_body = zlib.decompress(body[4:]) if (flags & COMPRESSED_FLAG) else body
        new_body = bytearray()
        tag_counts: defaultdict[bytes, int] = defaultdict(int)

        for st, sd in iter_subrecords(raw_body):
            idx = tag_counts[st]
            tag_counts[st] += 1
            sub_name = st.decode("ascii", errors="replace")

            if is_gmst_match and st == b"DATA":
                new_body += pack_subrecord(st, encode_zstring(gmst_map[edid], args.encoding))
            elif rec_patches and (sub_name, idx) in rec_patches:
                new_body += pack_subrecord(st, encode_zstring(rec_patches[(sub_name, idx)], args.encoding))
            else:
                new_body += pack_subrecord(st, sd)

        packed = pack_record(rec_type, form_id, flags, revision, version, unknown, bytes(new_body))
        overridden_from_esm += 1

        if rec_type == b"DIAL":
            dial_records[form_id] = packed
            if form_id not in seen_dials:
                seen_dials.add(form_id)
                dial_order.append(form_id)
        elif rec_type == b"INFO" and parent_dial is not None:
            info_by_dial[parent_dial].append(packed)
            if parent_dial not in seen_dials:
                seen_dials.add(parent_dial)
                dial_order.append(parent_dial)
        else:
            grouped[rec_type].append(packed)

    # Add new GMST records for engine-default UI strings not stored in Fallout3.esm
    next_form_id = 0x01000800
    added_gmst = 0
    for edid, text in gmst_map.items():
        if edid in seen_gmst_edids:
            continue
        body = pack_subrecord(b"EDID", edid.encode("ascii") + b"\x00") + pack_subrecord(
            b"DATA", encode_zstring(text, args.encoding)
        )
        grouped[b"GMST"].append(pack_record(b"GMST", next_form_id, 0, 0, 15, 0, body))
        next_form_id += 1
        added_gmst += 1

    # Build top-level GRUPs
    grups: list[bytes] = []
    num_records = 0

    for rt, recs in grouped.items():
        if not recs:
            continue
        grups.append(pack_grup(rt, recs, group_type=0))
        num_records += len(recs) + 1  # records + GRUP header

    # Build nested DIAL + Topic Children GRUPs for INFO overrides
    if dial_order:
        dial_payload: list[bytes] = []
        dial_count = 0
        for dial_fid in dial_order:
            if dial_fid in dial_records:
                dial_payload.append(dial_records[dial_fid])
                dial_count += 1
            infos = info_by_dial.get(dial_fid)
            if infos:
                dial_payload.append(pack_grup(struct.pack("<I", dial_fid), infos, group_type=7))
                dial_count += len(infos) + 1
        if dial_payload:
            grups.append(pack_grup(b"DIAL", dial_payload, group_type=0))
            num_records += dial_count + 1

    header = build_tes4_header(args.esm.name, num_records, next_form_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(header + b"".join(grups))

    print(f"Built {args.output.resolve()} ({args.output.stat().st_size:,} bytes)")
    print(f"  Overridden from ESM: {overridden_from_esm}")
    print(f"  Added default GMSTs: {added_gmst}")
    print(f"  Nested DIAL topics:  {len(dial_order)} (with INFO overrides: {len(info_by_dial)})")
    print(f"  Top-level GRUPs:     {len(grups)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
