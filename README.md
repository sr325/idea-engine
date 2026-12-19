# Idea Engine — watched sources

Nightly job: fetch sources → keyword filter → Claude tags real pain points → save to Postgres.

## Layout
```
idea-engine/
├── sources.yaml        # what to watch
├── schema.sql          # one table: items
├── docker-compose.yml  # local Postgres
├── requirements.txt
├── .env.example
├── scraper/
│   ├── main.py         # entry point
│   ├── fetchers.py     # hn, reddit, rss
│   ├── filters.py      # keyword + Claude
│   └── db.py           # save items
└── .github/workflows/nightly.yml
```

## Run locally
```bash
cp .env.example .env              # add your keys
docker compose up -d              # starts Postgres, creates the table
pip install -r requirements.txt
python -m scraper.main --dry-run  # fetch + filter, print, no AI, no DB
python -m scraper.main            # full run
```

## See results
```bash
docker compose exec db psql -U idea -d ideas \
  -c "select field, score, summary, url from items where is_pain order by score desc limit 20;"
```

## Add a source
Add an entry to `sources.yaml`. Types: `hn`, `reddit`, `rss`.

## Next steps
1. Embedding-based duplicate check (pgvector)
2. Weekly health email
3. Sorter agent + weekly top 5
