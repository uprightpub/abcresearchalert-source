CREATE TABLE IF NOT EXISTS events (
 event_key TEXT PRIMARY KEY,
 article_id TEXT NOT NULL,
 month TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS article_month ON events(article_id,month);
