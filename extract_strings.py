#!/usr/bin/env python3
"""
Fallout 3 (.esm / .esp) text string extractor.

Reads Bethesda FO3 plugin files, extracts player-visible strings with stable
identifiers (record type, FormID, EditorID, subrecord tag, occurrence index),
and outputs a JSONL file ready for batch translation + re-import.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterator

COMPRESSED_FLAG = 0x00040000

# Subrecords that contain player-visible text, mapped per record type.
# For GMST, DATA is only extracted when EDID starts with 's' (string setting).
# For NOTE, TNAM is only extracted when DATA indicates a text note (type 1).
TEXT_SUBRECORDS: dict[bytes, set[bytes]] = {
    b"ACTI": {b"FULL", b"RNAM"},
    b"ALCH": {b"FULL"},
    b"AMMO": {b"FULL"},
    b"ARMO": {b"FULL"},
    b"AVIF": {b"FULL", b"DESC"},
    b"BOOK": {b"FULL", b"DESC"},
    b"CELL": {b"FULL"},
    b"CLAS": {b"FULL", b"DESC"},
    b"CONT": {b"FULL"},
    b"CREA": {b"FULL"},
    b"DIAL": {b"FULL"},
    b"DOOR": {b"FULL"},
    b"ENCH": {b"FULL"},
    b"EXPL": {b"FULL"},
    b"EYES": {b"FULL"},
    b"FACT": {b"FULL", b"MNAM", b"FNAM"},
    b"FURN": {b"FULL"},
    b"GMST": {b"DATA"},
    b"HAIR": {b"FULL"},
    b"HDPT": {b"FULL"},
    b"INFO": {b"NAM1", b"RNAM"},
    b"INGR": {b"FULL"},
    b"KEYM": {b"FULL"},
    b"LCTN": {b"FULL"},
    b"LSCR": {b"DESC"},
    b"MESG": {b"FULL", b"DESC", b"ITXT"},
    b"MGEF": {b"FULL", b"DESC"},
    b"MISC": {b"FULL"},
    b"NPC_": {b"FULL"},
    b"NOTE": {b"FULL", b"TNAM"},
    b"PERK": {b"FULL", b"DESC", b"EPF2"},
    b"PROJ": {b"FULL"},
    b"QUST": {b"FULL", b"CNAM", b"NNAM"},
    b"RACE": {b"FULL", b"DESC"},
    b"REFR": {b"FULL"},
    b"REGN": {b"FULL"},
    b"SPEL": {b"FULL"},
    b"TACT": {b"FULL"},
    b"TERM": {b"FULL", b"DESC", b"ITXT", b"RNAM"},
    b"TREE": {b"FULL"},
    b"WATR": {b"FULL"},
    b"WEAP": {b"FULL"},
    b"WRLD": {b"FULL"},
}


def iter_subrecords(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    """Yield (subrecord_type, subrecord_data) from a record body."""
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


def iter_records(data: bytes, start: int = 0, end: int | None = None) -> Iterator[tuple[bytes, int, int, bytes]]:
    """Yield (record_type, form_id, flags, raw_body) recursively across GRUPs."""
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
            yield from iter_records(data, offset + 24, grup_end)
            offset = grup_end
        else:
            body_start = offset + 24
            body_end = body_start + size
            if body_end > end:
                break
            flags = struct.unpack_from("<I", data, offset + 8)[0]
            form_id = struct.unpack_from("<I", data, offset + 12)[0]
            yield rec_type, form_id, flags, data[body_start:body_end]
            offset = body_end


def decode_zstring(raw: bytes, encoding: str) -> str | None:
    """Decode a null-terminated byte string, rejecting obvious binary blobs."""
    if not raw:
        return None
    # Strip trailing null bytes (FO3 strings are null-terminated).
    trimmed = raw.rstrip(b"\x00")
    if not trimmed:
        return None
    # If null bytes remain inside, this is almost certainly binary data.
    if b"\x00" in trimmed:
        return None
    try:
        text = trimmed.decode(encoding)
    except UnicodeDecodeError:
        return None
    # Reject control characters other than tab, newline, carriage return.
    if any(ord(ch) < 32 and ch not in "\t\n\r" for ch in text):
        return None
    return text


def is_meaningful_text(text: str) -> bool:
    """Skip empty or whitespace-only strings."""
    return bool(text.strip())


def extract_plugin(input_path: Path, encoding: str) -> tuple[list[dict], dict]:
    raw_file = input_path.read_bytes()
    entries: list[dict] = []
    stats_by_type: Counter[str] = Counter()
    stats_by_tag: Counter[str] = Counter()
    record_counts: Counter[str] = Counter()
    skipped_binary = 0
    total_words = 0

    for rec_type, form_id, flags, body in iter_records(raw_file):
        rec_name = rec_type.decode("ascii", errors="replace")
        record_counts[rec_name] += 1

        allowed_subs = TEXT_SUBRECORDS.get(rec_type)
        if not allowed_subs:
            continue

        if flags & COMPRESSED_FLAG:
            if len(body) < 4:
                continue
            try:
                body = zlib.decompress(body[4:])
            except zlib.error:
                continue

        subs = list(iter_subrecords(body))
        edid = ""
        note_type: int | None = None

        for st, sd in subs:
            if st == b"EDID":
                decoded = decode_zstring(sd, encoding)
                if decoded is not None:
                    edid = decoded
            elif rec_type == b"NOTE" and st == b"DATA" and len(sd) >= 1:
                note_type = sd[0]

        if rec_type == b"GMST":
            if not edid.startswith("s"):
                continue

        tag_occurrence: defaultdict[bytes, int] = defaultdict(int)

        for st, sd in subs:
            if st not in allowed_subs:
                continue

            idx = tag_occurrence[st]
            tag_occurrence[st] += 1

            # In NOTE records, TNAM is only text when DATA == 1 (Text note).
            if rec_type == b"NOTE" and st == b"TNAM" and note_type != 1:
                continue

            # Ignore genuinely empty null-terminated subrecords.
            if not sd.rstrip(b"\x00"):
                continue

            text = decode_zstring(sd, encoding)
            if text is None:
                skipped_binary += 1
                continue
            if not is_meaningful_text(text):
                continue

            sub_name = st.decode("ascii", errors="replace")
            key = f"{rec_name}:{form_id:08X}:{sub_name}:{idx}"
            entries.append(
                {
                    "id": key,
                    "rec": rec_name,
                    "form_id": f"{form_id:08X}",
                    "edid": edid,
                    "sub": sub_name,
                    "idx": idx,
                    "src": text,
                    "dst": "",
                }
            )
            stats_by_type[rec_name] += 1
            stats_by_tag[f"{rec_name}.{sub_name}"] += 1
            total_words += len(text.split())

    unique_strings = len({e["src"] for e in entries})
    unique_words = sum(len(s.split()) for s in {e["src"] for e in entries})

    summary = {
        "source_file": str(input_path),
        "encoding": encoding,
        "total_records": sum(record_counts.values()),
        "total_strings": len(entries),
        "unique_strings": unique_strings,
        "total_words": total_words,
        "unique_words": unique_words,
        "skipped_binary_or_undecodable": skipped_binary,
        "by_record_type": dict(stats_by_type.most_common()),
        "by_subrecord": dict(stats_by_tag.most_common()),
    }
    return entries, summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract localizable strings from Fallout 3 ESM/ESP.")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path(r"C:\Program Files (x86)\Steam\steamapps\common\Fallout 3\Data\Fallout3.esm"),
        help="Path to Fallout 3 .esm or .esp file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/fallout3_strings.jsonl"),
        help="Output JSONL file path.",
    )
    parser.add_argument(
        "--stats",
        type=Path,
        default=Path("output/fallout3_stats.json"),
        help="Output stats JSON file path.",
    )
    parser.add_argument(
        "--encoding",
        default="cp1252",
        help="Source text encoding (default: cp1252 for English Fallout 3).",
    )
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"Error: input file not found: {args.input}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.stats.parent.mkdir(parents=True, exist_ok=True)

    print(f"Reading {args.input} ...")
    entries, summary = extract_plugin(args.input, args.encoding)

    with args.output.open("w", encoding="utf-8", newline="\n") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    args.stats.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Done! Extracted {summary['total_strings']} strings ({summary['unique_strings']} unique).")
    print(f"Words: {summary['total_words']} total ({summary['unique_words']} unique).")
    print(f"Skipped binary/undecodable: {summary['skipped_binary_or_undecodable']}")
    print(f"Saved strings to: {args.output.resolve()}")
    print(f"Saved stats to:   {args.stats.resolve()}")
    print("\nTop record types:")
    for rec, count in list(summary["by_record_type"].items())[:15]:
        print(f"  {rec:5s}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
