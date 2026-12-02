# knowledge/ — approved sources for the adjuster copilot

Only documents in this folder are ingested into the copilot's knowledge index (skill.md §13, BR-CLM-019).
Customer uploads are never placed here.

Each file is Markdown with a front-matter header. Files without `approved: true` are skipped.

```text
---
source_id: motor-claims-sop          # stable id across versions
title: Motor Claims Handling SOP
version: 2026.1
effective_date: 2026-04-01           # not returned before this date
product: ALL                         # ALL | CAR | TWO_WHEELER
scope: STAFF                         # STAFF (adjusters + admins) | ADMIN (admins only)
approved: true
---
## Section heading                   # becomes the citation's section
Text…
```

Ingest (operator-run, idempotent):

```bash
python -m claim_service.rag.ingest knowledge/ --database-url sqlite:///./data/local/knowledge.db
```

From Azure Blob Storage (private container `knowledge`, settings `AZURE_STORAGE_CONNECTION_STRING` or
`AZURE_STORAGE_ACCOUNT_URL`, `KNOWLEDGE_CONTAINER`):

```bash
python -m claim_service.rag.ingest --publish knowledge/   # upload approved files only
python -m claim_service.rag.ingest --from-blob --database-url sqlite:///./data/local/knowledge.db
```

`scripts/run_local.py` runs the same ingestion on start-up: from this folder, or from the container when
`KNOWLEDGE_SOURCE=azure_blob`.

> The documents shipped here are **samples** written from the platform's business rules (context/business-context.md)
> so the copilot can be demonstrated and evaluated. Replace them with the insurer's real approved wording before use.
