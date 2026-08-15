import sqlite3

conn = sqlite3.connect("heartbeat.db")
conn.row_factory = sqlite3.Row

print("Latest snippets:")
for r in conn.execute("SELECT source, start_token, end_token, substr(text,1,120) as preview FROM ingested_snippets ORDER BY id DESC LIMIT 5"):
    print(dict(r))

print("\nLatest prompt log:")
r = conn.execute("SELECT ts, event, length(payload) AS payload_len FROM heartbeat_log WHERE event='llm_prompt' ORDER BY id DESC LIMIT 1").fetchone()
print(dict(r) if r else None)
