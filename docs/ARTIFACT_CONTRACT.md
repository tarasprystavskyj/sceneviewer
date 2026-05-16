# OLX Artifact Contract V0

The project starts with append-only JSONL artifacts.

## `olx.listing_observation.v0`

One row per observed listing card.

Required fields:

- `schema`: constant `olx.listing_observation.v0`
- `captured_at_utc`: ISO timestamp
- `source_url`: page URL that was visited
- `rank_on_page`: zero-based order in the observed page
- `title`: listing title or null
- `price_text`: raw visible price text or null
- `location_text`: raw visible location/date text or null
- `listing_url`: absolute listing URL or null
- `raw_text`: compact visible text for the card

Optional fields:

- `image_url`
- `seller_type`
- `category_hint`
- `notes`

## Rules

- Store raw observations first; normalize later.
- Keep raw text even when parsed fields are empty.
- Do not infer hidden fields.
- If selectors fail, write an explicit diagnostic artifact rather than silently
  returning an empty success.

