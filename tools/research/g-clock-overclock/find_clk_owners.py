#!/usr/bin/env python3
"""Find which indexed EG function (if any) contains a given address (literal pools have no owner).
Usage: python find_clk_owners.py <addr-hex> [addr-hex ...]"""
import bisect
import csv
import sys

INDEX = r"Z:\proshivka\firewere\firmware\INDEX.csv"

def main():
    rows = []
    with open(INDEX, newline="", encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            try:
                a = int(r["addr"], 16)
                sz = int(r["size"])
            except ValueError:
                continue
            rows.append((a, sz, r["name"], r["file"], r["module"]))
    rows.sort()
    starts = [r[0] for r in rows]
    for x in sys.argv[1:]:
        x = int(x, 16)
        i = bisect.bisect_right(starts, x) - 1
        o = None
        if i >= 0 and rows[i][0] <= x < rows[i][0] + max(rows[i][1], 4):
            o = rows[i]
        print(f"{x:08X} ->", (o[2], o[3], o[4], hex(o[0]), o[1]) if o else "NO OWNER")

if __name__ == "__main__":
    main()
