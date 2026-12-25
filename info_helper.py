import json
import sys
import os

SRC_FILE = "output/info_split/info_part3.jsonl"
MAP_FILE = "output/info_split/info_part3_map.json"
OUT_FILE = "output/info_split/info_part3_done.jsonl"

def load_rows():
    with open(SRC_FILE, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

def load_map():
    if os.path.exists(MAP_FILE):
        with open(MAP_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_map(m):
    with open(MAP_FILE, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)

def cmd_next(n=80):
    rows = load_rows()
    m = load_map()
    uniq = list(dict.fromkeys(r["src"] for r in rows))
    rem = [s for s in uniq if s not in m]
    print(f"PROGRESS: {len(uniq)-len(rem)}/{len(uniq)} unique ({len(rem)} left)")
    for i, s in enumerate(rem[:n]):
        print(f"{i}\t{json.dumps(s, ensure_ascii=False)}")

def cmd_add(batch_file):
    m = load_map()
    with open(batch_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    # support list of [src, dst] or dict {src: dst}
    items = data.items() if isinstance(data, dict) else data
    added = 0
    bad = []
    for k, v in items:
        try:
            v.encode("cp1251")
        except UnicodeEncodeError as e:
            bad.append((k, v, str(e)))
            continue
        m[k] = v
        added += 1
    save_map(m)
    rows = load_rows()
    uniq = list(dict.fromkeys(r["src"] for r in rows))
    rem = len([s for s in uniq if s not in m])
    print(f"ADDED: {added}, BAD_CP1251: {len(bad)}, PROGRESS: {len(uniq)-rem}/{len(uniq)} unique ({rem} left)")
    for b in bad:
        print("BAD:", b)

def cmd_export():
    rows = load_rows()
    m = load_map()
    done = 0
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        for r in rows:
            if r["src"] in m:
                r["dst"] = m[r["src"]]
                done += 1
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"EXPORTED: {done}/{len(rows)} rows to {OUT_FILE}")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "next"
    if cmd == "next":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 80
        cmd_next(n)
    elif cmd == "add":
        cmd_add(sys.argv[2])
    elif cmd == "export":
        cmd_export()
