import os

import psycopg


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)


def known_urls(conn, urls: list[str]) -> set[str]:
    if not urls:
        return set()
    rows = conn.execute("SELECT url FROM items WHERE url = ANY(%s)", (urls,)).fetchall()
    return {r[0] for r in rows}


def save(conn, item: dict) -> None:
    conn.execute(
        """INSERT INTO items (source, url, title, body, posted_at, is_pain, field, summary, score, demand, target_audience)
           VALUES (%(source)s, %(url)s, %(title)s, %(body)s, %(posted_at)s,
                   %(is_pain)s, %(field)s, %(summary)s, %(score)s, %(demand)s, %(target_audience)s)
           ON CONFLICT (url) DO NOTHING""",
        item,
    )
