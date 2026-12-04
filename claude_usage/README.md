# claude_usage

`claude_usage.py` reads Claude Code session transcripts and totals the tokens. One response id counts once. The same response is often written on more than one line, and adding those lines up would count it twice, so the last usage record wins.

I wrote the longer reading of my own transcripts in [I counted 7.9 billion Claude Code tokens](https://daehnhardt.com/blog/2026/11/21/what-claude-code-actually-costs/). This folder is the script from that post.

## What you need

Python 3.9 or newer. Nothing outside the standard library. Claude Code stores one JSONL file per session under `~/.claude/projects/`. The script reads `*/*.jsonl` there, so a sub-agent transcript under `<session>/subagents/` stays out of the tally.

## Run it

```bash
python3 claude_usage.py
python3 claude_usage.py --cost --gaps
python3 claude_usage.py --since 2026-07-14 --until 2026-11-24 --top 10
python3 claude_usage.py --export usage.csv
```

`--cost` prices the usage from the `PRICES` table at the top of the script. Those rates were checked on 24 November 2026. A model with no row is reported as unpriced, and it is not treated as free. Edit the table when your rates change. Tiered prices, such as a model whose rate changes above 100K prompt tokens, do not fit this flat table.

`--gaps` measures the idle time between responses and estimates what a five-minute cache lifetime would have cost against a one-hour one.

`--export` writes one CSV row per response. That file holds session names and timestamps. Look at it before you share it.

Accounted input for a response is uncached input, plus cache reads, plus cache writes. Project names in the session list are cut at 40 characters, so two directories can share a label.
