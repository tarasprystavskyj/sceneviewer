# OLX Web Worker Task Registry

This project does not currently have an OLX-specific web-worker runtime. The copied `vendor/workers_automate_seed/` code is reference material only.

`src/olx_web_worker_tasks.py` is a conservative local registry so the main agent can create a worker brief and leave a durable record without opening browsers, sending messages, or bypassing OLX access controls.

## Create a Worker Job

```powershell
cd <repo-root>
python src\olx_web_worker_tasks.py create `
  --project "listing-copy-research" `
  --title "Compare first-screen OLX battery copy" `
  --prompt "Review local chats and docs only. Produce hypotheses with file references." `
  --tags "copy,research,olx" `
  --priority 40
```

The command writes:

- SQLite registry: `data/processed/olx_web_workers.sqlite`
- Prompt brief: `data/processed/web_workers/jobs/*.md`
- Metadata JSON: `data/processed/web_workers/jobs/*.json`

## List and Update Jobs

```powershell
python src\olx_web_worker_tasks.py list
python src\olx_web_worker_tasks.py show 1
python src\olx_web_worker_tasks.py update 1 --status done --result-path docs/SOME_RESULT.md
```

Allowed statuses: `new`, `briefed`, `running`, `blocked`, `done`, `cancelled`.

## Boundaries

- This registry creates local task artifacts only.
- It does not launch browser automation.
- It does not contact customers.
- It is intended for OLX project work inside `<repo-root>`.

