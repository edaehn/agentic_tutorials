import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Sum Claude Code JSONL usage. One response id counts once, last record wins.
parser = argparse.ArgumentParser()
parser.add_argument("--root", type=Path, default=Path.home() / ".claude" / "projects")
parser.add_argument("--since", default="", help="first day or time to include, YYYY-MM-DD or YYYY-MM-DDTHH:MM")
parser.add_argument("--until", default="", help="last day or time to include, YYYY-MM-DD or YYYY-MM-DDTHH:MM")
parser.add_argument("--export", type=Path, help="write one CSV row per response")
parser.add_argument("--top", type=int, default=10, help="how many heaviest sessions to list")
parser.add_argument("--cost", action="store_true", help="price the usage at list rates")
parser.add_argument("--gaps", action="store_true", help="measure idle gaps, test a five-minute cache")
args = parser.parse_args()

# USD per million tokens: input, 5-minute write, 1-hour write, cache read, output.
# Published rates checked on 24 November 2026. Add your own models here.
# Tiered models such as claude-haiku-5-5 (rates change above 100K prompt tokens) are not in this flat table.
PRICES = {
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5": (5, 6.25, 10, 0.50, 25),
    "claude-sonnet-5-5": (2, 2.5, 4, 0.10, 10),
    "claude-sonnet-5": (2, 2.5, 4, 0.20, 10),
}
KINDS = ("input", "output", "cache_read", "write_5m", "write_1h", "write_unsplit")
totals = defaultdict(int)
by_model = defaultdict(lambda: defaultdict(int))
skipped = defaultdict(int)
sessions = []
rows = []

# One directory level. Sub-agent transcripts live under <session>/subagents/ and are excluded.
for path in sorted(args.root.glob("*/*.jsonl")):
    latest = {}
    anonymous = 0
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if '"usage"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                skipped["malformed JSON"] += 1
                continue
            message = record.get("message") or {}
            usage = message.get("usage")
            if not isinstance(usage, dict):
                skipped["no usage object"] += 1
                continue
            stamp = record.get("timestamp") or ""
            day = stamp[:10]
            if (args.since or args.until) and not day:
                skipped["no timestamp"] += 1
                continue
            if (args.since and stamp[:len(args.since)] < args.since) or (args.until and stamp[:len(args.until)] > args.until):
                continue
            key = (record.get("requestId"), message.get("id"))
            if key == (None, None):
                anonymous += 1
                key = ("line", anonymous)
            latest[key] = (stamp, message.get("model") or "unknown", usage)

    reads = 0
    for stamp, model, usage in latest.values():
        created = usage.get("cache_creation") or {}
        w5 = created.get("ephemeral_5m_input_tokens") or 0
        w1 = created.get("ephemeral_1h_input_tokens") or 0
        # Older records carry one combined figure with no lifetime split.
        unsplit = 0 if (w5 or w1) else usage.get("cache_creation_input_tokens") or 0
        row = {
            "session": path.stem,
            "project": path.parent.name,
            "timestamp": stamp,
            "model": model,
            "input": usage.get("input_tokens") or 0,
            "output": usage.get("output_tokens") or 0,
            "cache_read": usage.get("cache_read_input_tokens") or 0,
            "write_5m": w5,
            "write_1h": w1,
            "write_unsplit": unsplit,
        }
        for kind in KINDS:
            totals[kind] += row[kind]
            by_model[model][kind] += row[kind]
        row["accounted_input"] = row["input"] + row["cache_read"] + w5 + w1 + unsplit
        reads += row["cache_read"]
        rows.append(row)
    if latest:
        sessions.append((reads, len(latest), path.parent.name))

if not rows:
    raise SystemExit(f"no usage records found under {args.root}")

grand = sum(totals.values())
for name, value in sorted(totals.items(), key=lambda kv: -kv[1]):
    print(f"{name:<14} {value:>16,}  {100 * value / grand:6.2f}% of all tokens")

writes = totals["write_5m"] + totals["write_1h"] + totals["write_unsplit"]
accounted = totals["input"] + totals["cache_read"] + writes
print(f"\ncache reads / accounted input   {100 * totals['cache_read'] / accounted:.2f}%")
one_hour = 100 * totals["write_1h"] / writes if writes else 0
print(f"1-hour share of cache writes    {one_hour:.1f}%")
misses = sum(1 for r in rows if r["cache_read"] == 0)
print(f"responses with zero cache reads {misses:,} of {len(rows):,}")

sizes = sorted(r["accounted_input"] for r in rows)


def pick(q):
    return sizes[min(len(sizes) - 1, int(q * len(sizes)))]


print(
    f"accounted input per response: median {pick(.5):,}, "
    f"p90 {pick(.9):,}, p99 {pick(.99):,}, max {sizes[-1]:,}"
)

print("\nby model (accounted input, output):")
for model, t in sorted(by_model.items()):
    inp = t["input"] + t["cache_read"] + t["write_5m"] + t["write_1h"] + t["write_unsplit"]
    print(f"  {model:<28} {inp:>16,} {t['output']:>12,}")

sessions.sort(reverse=True)
total_reads = totals["cache_read"]
top = sum(item[0] for item in sessions[: args.top])
share = 100 * top / total_reads if total_reads else 0
print(f"\n{len(sessions)} sessions, median {sessions[len(sessions) // 2][0]:,} cache reads")
print(f"top {args.top} sessions = {share:.1f}% of cache reads")
for reads, calls, project in sessions[: args.top]:
    print(f"{reads:>16,}  {calls:>6,} responses  {project.lstrip('-')[:40]}")

# How many sessions does it take to reach each share of all cache reads?
running = 0
targets = [50, 80, 95]
print("\nsessions needed to reach a share of cache reads:")
for count, (reads, _, _) in enumerate(sessions, start=1):
    running += reads
    while targets and total_reads and 100 * running / total_reads >= targets[0]:
        print(f"  {targets.pop(0)}%: {count} of {len(sessions)} sessions")
def when(row):
    return datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))


if args.cost:
    spend, per_model, unpriced = defaultdict(float), defaultdict(float), defaultdict(int)
    for row in rows:
        p = PRICES.get(row["model"])
        if p is None:
            unpriced[row["model"]] += row["accounted_input"] + row["output"]
            continue
        parts = {
            "uncached input": row["input"] * p[0],
            "cache writes": (row["write_5m"] + row["write_unsplit"]) * p[1] + row["write_1h"] * p[2],
            "cache reads": row["cache_read"] * p[3],
            "output": row["output"] * p[4],
        }
        for name, value in parts.items():
            spend[name] += value / 1e6
            per_model[row["model"]] += value / 1e6
    bill = sum(spend.values())
    print(f"\nlist-price estimate: ${bill:,.2f}")
    for name, value in spend.items():
        print(f"  {name:<16} ${value:>10,.2f}  {100 * value / bill if bill else 0:5.1f}%")
    for model, value in sorted(per_model.items()):
        print(f"  {model:<28} ${value:>10,.2f}")
    stamps = sorted(r["timestamp"] for r in rows if r["timestamp"])
    if stamps:
        days = (when({"timestamp": stamps[-1]}) - when({"timestamp": stamps[0]})).days + 1
        print(f"over {days} day{'' if days == 1 else 's'}: about ${bill / days * 30.44:,.0f} a month")
    for model, tokens in unpriced.items():
        if tokens:
            print(f"unpriced, no entry in PRICES: {model} ({tokens:,} tokens)")

if args.gaps:
    by_session = defaultdict(list)
    for row in rows:
        if row["timestamp"]:
            by_session[row["session"]].append(row)
    counts = defaultdict(int)
    carried = 0
    extra = 0.0
    for items in by_session.values():
        items.sort(key=lambda r: r["timestamp"])
        for before, after in zip(items, items[1:]):
            gap = (when(after) - when(before)).total_seconds()
            if gap < 60:
                counts["under 1 minute"] += 1
            elif gap < 300:
                counts["1-5 minutes"] += 1
            elif gap < 3600:
                counts["5-60 minutes"] += 1
            else:
                counts["over an hour"] += 1
            if gap >= 300:
                carried += after["cache_read"]
            p = PRICES.get(after["model"])
            if p and 300 <= gap < 3600:
                # One-hour lifetime: a cache read. Five-minute lifetime: a rewrite at the 5-minute rate.
                extra += after["cache_read"] * (p[1] - p[3]) / 1e6
    total_gaps = sum(counts.values())
    print(f"\ngap before the next response ({total_gaps:,} gaps, first response of each session has none):")
    for label in ("under 1 minute", "1-5 minutes", "5-60 minutes", "over an hour"):
        print(f"  {label:<16} {counts[label]:>7,}  {100 * counts[label] / total_gaps if total_gaps else 0:6.2f}%")
    slow = counts["5-60 minutes"] + counts["over an hour"]
    print(f"gaps over five minutes: {100 * slow / total_gaps if total_gaps else 0:.2f}%, carrying {carried:,} cache-read tokens")
    saving = sum(
        r["write_1h"] * (PRICES[r["model"]][2] - PRICES[r["model"]][1]) / 1e6
        for r in rows if r["model"] in PRICES
    )
    print(f"writing at the five-minute rate saves ${saving:,.2f}")
    print(f"rewriting prefixes after 5-60 minute gaps costs ${extra:,.2f} more")
    print(f"net, five-minute lifetime: {'+' if extra >= saving else '-'}${abs(extra - saving):,.2f}")

if skipped:
    print("\nskipped lines:", ", ".join(f"{n:,} {why}" for why, n in skipped.items()))

if args.export:
    with args.export.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows):,} rows to {args.export}")
