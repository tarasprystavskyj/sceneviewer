# AI Sales Loop Lab

A small public, sanitized lab around an AI-assisted sales loop for a small business.

This repository intentionally contains only public-safe scaffolding:

- a conservative public OLX listing probe;
- a local ad/action metrics tracker;
- a local web-worker task registry;
- a draft article about the process and tradeoffs.

It does not contain private OLX chats, customer data, phone numbers, payment details,
raw browser captures, SQLite databases, logs, or private business proposals.

## Why this exists

The goal is to show the shape of the system, not the private data:

1. collect public observations carefully;
2. log business actions such as ad boosts or copy changes;
3. compare outcomes in fixed time windows;
4. keep risky customer communication behind human review.

## What is excluded

The following are deliberately kept out of git:

- `data/raw/*`
- `data/processed/*`
- `*.sqlite`, `*.db`, `*.jsonl`, `*.log`
- screenshots and raw HTML captures
- customer conversations and identifiers
- payment or delivery details

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python src\olx_probe.py --url "https://www.olx.ua/uk/list/" --limit 5
```

The probe writes local JSONL artifacts under `data/raw/`, which is ignored by git.

## Ad action stats

```powershell
python src\olx_ad_action_stats.py init
python src\olx_ad_action_stats.py add-event --action-at-utc 2026-05-16T10:00:00+00:00 --ad-id EXAMPLE_AD --action-type boost --cost-uah 99 --notes "manual boost"
python src\olx_ad_action_stats.py add-metrics --event-id 1 --window-start-utc 2026-05-16T10:00:00+00:00 --window-end-utc 2026-05-17T10:00:00+00:00 --views 0 --replies 0 --chats 0 --sales 0
python src\olx_ad_action_stats.py report
```

## Article draft

See `docs/ARTICLE_DRAFT.md`.

It is an anonymized draft. Confirm all numbers and privacy boundaries before publishing.
