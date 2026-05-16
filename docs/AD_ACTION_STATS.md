# OLX Ad Action Stats

Generated: 2026-05-16T17:58:34+00:00

This report is a data scaffold for comparing paid promotion, manual boost, copy/title/price changes, and later sales outcomes. Empty metric cells mean no observed data has been entered yet.

CSV table: `data/processed/ad_action_stats_report.csv`

| Event | Time UTC | Ad | Action | Cost UAH | Window | Views | Replies | Chats | Sales | Cost/chat | Cost/sale | Notes |
| ---: | --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
|  |  |  |  |  |  |  |  |  |  |  |  | No ad action events entered yet. |

## Recommendation Logic

- Prefer the action with lower cost per qualified chat when sales data is still sparse.
- Prefer the action with lower cost per sale once at least several comparable windows exist.
- Do not compare actions unless the window length, ad, price, and seasonality are noted.

## Commands

```powershell
python src\olx_ad_action_stats.py add-event --action-at-utc 2026-05-16T10:00:00+00:00 --ad-id EXAMPLE_AD --action-type boost --cost-uah 99 --notes "manual boost"
python src\olx_ad_action_stats.py add-metrics --event-id 1 --window-start-utc 2026-05-16T10:00:00+00:00 --window-end-utc 2026-05-17T10:00:00+00:00 --views 0 --replies 0 --chats 0 --sales 0
python src\olx_ad_action_stats.py import-csv data\processed\ad_action_events_template.csv
python src\olx_ad_action_stats.py report
```

## CSV Import Columns

`action_at_utc`, `ad_id`, `ad_url`, `action_type`, `cost_uah`, `title_snapshot`, `description_variant`, `source`, `notes`, `window_start_utc`, `window_end_utc`, `views`, `replies`, `chats`, `sales`, `revenue_uah`.

No facts are inferred as real ad performance. Empty metrics mean the event exists but outcomes have not been entered yet.

