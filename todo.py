# todo.py
from __future__ import annotations
from typing import List, Dict

TXT_DIR = r"C:\Users\Kevin\Documents\Coding\LMAgent\txtLibrary"

TASKS: List[Dict[str, str]] = [
    # --- Task 1: read memory ---
    {
        "id": "memory-read",
        "title": "Read heartbeat memory",
        "kind": "memory_read",
        "mem_key": "global",
    },
    # --- Task 2: update memory ---
    # LLM will decide what to write into memory based on what it just did/learned.
    {
        "id": "memory-update",
        "title": "Update heartbeat memory",
        "kind": "memory_update",
        "mem_key": "global",
    },

    # --- Ingestion tasks (your originals) ---
    {
        "id": "ingest-chayei",
        "title": "Ingest Chayei Moharan (1000->250 words summary+comment)",
        "kind": "ingest_file_tokens",
        "path": rf"{TXT_DIR}\ChayeiMoharanmerged.txt",
        "source": "ChayeiMoharanmerged.txt",
        "read_tokens": "1000",
        "write_tokens": "250",
    },
    {
        "id": "ingest-bible",
        "title": "Ingest Bible (1000->250 words summary+comment)",
        "kind": "ingest_file_tokens",
        "path": rf"{TXT_DIR}\Bible.txt",
        "source": "Bible.txt",
        "read_tokens": "1000",
        "write_tokens": "250",
    },
]

def get_tasks() -> List[Dict[str, str]]:
    return list(TASKS)
