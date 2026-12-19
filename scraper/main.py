"""Run: python -m scraper.main [--dry-run] [--only "Ask HN"]"""
import argparse
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .fetchers import FETCHERS
from .filters import classify, keyword_pass

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="fetch + keyword filter only; no AI, no DB")
    ap.add_argument("--only", help="run a single source by name")
    args = ap.parse_args()

    sources = yaml.safe_load((ROOT / "sources.yaml").read_text())["sources"]
    if args.only:
        sources = [s for s in sources if s["name"] == args.only]

    conn = client = None
    if not args.dry_run:
        import anthropic
        from . import db
        conn, client = db.connect(), anthropic.Anthropic()

    for src in sources:
        try:
            items = FETCHERS[src["type"]](src)
        except Exception as e:  # one broken source must not stop the rest
            print(f"[{src['name']}] FAILED: {e}")
            continue

        hits = [i for i in items if keyword_pass(i)]
        if conn:
            seen = db.known_urls(conn, [i["url"] for i in hits])
            hits = [i for i in hits if i["url"] not in seen]

        saved = 0
        for item in hits:
            if args.dry_run:
                print(f"  - {item['title'][:90]}  {item['url']}")
                continue
            item.update(classify(client, item))
            db.save(conn, item)
            saved += item["is_pain"]

        print(f"[{src['name']}] fetched {len(items)}, keyword hits {len(hits)}"
              + ("" if args.dry_run else f", pain points saved {saved}"))


if __name__ == "__main__":
    main()
