"""
Heartbeat - Scriptural Meditation & Task Executor

A meditative heartbeat that cycles through:
1. Hebrew (Tanach from Sefaria)  
2. Greek (NT from GreekResources)
3. Commentary (Sefaria commentaries)
4. Apocrypha (GreekResources apodat)

Usage:
    python heartbeat.py
    python heartbeat.py --category hebrew  # Force specific category
    python heartbeat.py --task "Review module X"
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass, asdict
from enum import Enum, auto

from llm_router import get_router

# Configuration
TANACH_DIR = Path("scriptures")
GREEK_DIR = Path("scriptures")
HEARTBEAT_MD = Path("HEARTBEAT.md")
HEARTBEAT_DB = Path("heartbeat.db.json")

# Reading sizes
TOKENS_PER_READ = {
    'hebrew': 30,
    'greek': 30,
    'commentary': 50,
    'apocrypha': 30,
}

TANACH_BOOKS = ['Genesis', 'Exodus', 'Leviticus', 'Numbers', 'Deuteronomy',
                'Joshua', 'Judges', 'I Samuel', 'II Samuel', 'I Kings', 'II Kings',
                'Isaiah', 'Jeremiah', 'Ezekiel', 'Hosea', 'Joel', 'Amos',
                'Psalms', 'Proverbs', 'Job', 'Song of Songs', 'Ruth',
                'Lamentations', 'Ecclesiastes', 'Esther', 'Daniel', 'Ezra',
                'Nehemiah', 'I Chronicles', 'II Chronicles']


class ReadingCategory(Enum):
    HEBREW = auto()
    GREEK = auto()
    COMMENTARY = auto()
    APOCRYPHA = auto()


@dataclass
class ReadingState:
    hebrew_cursor: int = 0
    hebrew_file: str = ""
    hebrew_book: str = "Genesis"
    greek_cursor: int = 0
    greek_file: str = ""
    greek_book: str = "Matthew"
    commentary_cursor: int = 0
    commentary_file: str = ""
    commentary_title: str = ""
    apocrypha_cursor: int = 0
    apocrypha_file: str = ""
    apocrypha_book: str = ""
    last_category: Optional[str] = None
    last_beat: Optional[str] = None
    total_beats: int = 0


class ScriptureLibrary:
    """Manages scripture file discovery with caching."""
    
    def __init__(self):
        self._cache_file = Path("scriptures/library_cache.json")
        self.tanach_files: List[Path] = []
        self.greek_files: List[Path] = []
        self.commentary_files: List[Path] = []
        self.apocrypha_files: List[Path] = []
        self._load_cache()
    
    def _load_cache(self):
        """Load from cache or scan."""
        if self._cache_file.exists():
            try:
                data = json.loads(self._cache_file.read_text(encoding='utf-8'))
                self.tanach_files = [Path(p) for p in data.get('tanach', [])]
                self.greek_files = [Path(p) for p in data.get('greek', [])]
                self.commentary_files = [Path(p) for p in data.get('commentary', [])]
                self.apocrypha_files = [Path(p) for p in data.get('apocrypha', [])]
                return
            except:
                pass
        
        self._quick_scan()
        self._save_cache()
    
    def _save_cache(self):
        """Save cache to disk."""
        self._cache_file.parent.mkdir(exist_ok=True)
        data = {
            'tanach': [str(p) for p in self.tanach_files[:20]],  # Limit cache
            'greek': [str(p) for p in self.greek_files],
            'commentary': [str(p) for p in self.commentary_files[:10]],
            'apocrypha': [str(p) for p in self.apocrypha_files],
        }
        self._cache_file.write_text(json.dumps(data, indent=2), encoding='utf-8')
    
    def _quick_scan(self):
        """Quick scan of directories."""
        # Greek files
        if GREEK_DIR.exists():
            for f in ['new_testament_greek.txt', 'ugntdat.txt', 'sept.txt']:
                fp = GREEK_DIR / f
                if fp.exists():
                    self.greek_files.append(fp)
            
            apo_dir = GREEK_DIR / "apodat"
            if apo_dir.exists():
                try:
                    self.apocrypha_files = [apo_dir / f for f in os.listdir(apo_dir) 
                                           if f.endswith('.txt')][:10]
                except:
                    pass
        
        # Hebrew files
        if TANACH_DIR.exists():
            for f in ['tanach_hebrew.txt']:
                fp = TANACH_DIR / f
                if fp.exists():
                    self.tanach_files.append(fp)
            # Also scan for any JSON exports
            for root, dirs, files in os.walk(TANACH_DIR):
                for f in files:
                    if f.endswith('.json') and 'merged' in f.lower():
                        self.tanach_files.append(Path(root) / f)
                if len(self.tanach_files) >= 20:
                    break
    
    def refresh_cache(self):
        """Force refresh of cache."""
        self.tanach_files = []
        self.greek_files = []
        self.commentary_files = []
        self.apocrypha_files = []
        self._quick_scan()
        self._save_cache()
    
    def get_next_file(self, category: ReadingCategory, current_file: str = "") -> Optional[Path]:
        """Get next file to read."""
        files = {
            ReadingCategory.HEBREW: self.tanach_files,
            ReadingCategory.GREEK: self.greek_files,
            ReadingCategory.COMMENTARY: self.commentary_files,
            ReadingCategory.APOCRYPHA: self.apocrypha_files,
        }.get(category, [])
        
        if not files:
            return None
        
        if current_file:
            try:
                idx = [str(f) for f in files].index(current_file)
                return files[(idx + 1) % len(files)]
            except ValueError:
                pass
        
        return files[0] if files else None
    
    def read_tokens(self, filepath: Path, cursor: int, count: int) -> Tuple[List[str], int]:
        """Read tokens from file."""
        if not filepath.exists():
            return [], cursor
        
        try:
            # Check size
            size = filepath.stat().st_size
            if size > 5_000_000:  # 5MB limit
                print(f"      [WARN] File too large ({size/1_000_000:.1f}MB)")
                return [], cursor
            
            text = filepath.read_text(encoding='utf-8', errors='ignore')
            
            # Parse JSON if needed
            if filepath.suffix == '.json':
                try:
                    data = json.loads(text[:50_000])
                    if isinstance(data, dict):
                        if 'text' in data:
                            text = str(data['text'])
                        elif 'he' in data:
                            text = str(data['he'])
                    elif isinstance(data, list):
                        text = ' '.join(str(i) for i in data[:500])
                except:
                    pass
            
            tokens = text.split()
            start = min(cursor, len(tokens))
            end = min(start + count, len(tokens))
            return tokens[start:end], end
            
        except Exception as e:
            print(f"      [WARN] Error reading file: {e}")
            return [], cursor


class HeartbeatManager:
    """Manages HEARTBEAT.md"""
    
    def __init__(self):
        self.heartbeat_path = HEARTBEAT_MD
        self.content = ""
        self.sections: Dict[str, str] = {}
    
    def read(self) -> str:
        if self.heartbeat_path.exists():
            self.content = self.heartbeat_path.read_text(encoding='utf-8')
        else:
            self.content = self._create_template()
            self.heartbeat_path.write_text(self.content, encoding='utf-8')
        self._parse_sections()
        return self.content
    
    def _create_template(self) -> str:
        return f"""# LMAgent Heartbeat

**Last Updated:** {datetime.now().isoformat()}  
**Total Beats:** 0

---

## System Status

| Component | Status | Notes |
|-----------|--------|-------|
| Heartbeat | 🟢 Active | Multi-category reading |
| Hebrew (Tanach) | 📖 From Sefaria | Cursor: 0 |
| Greek (NT) | 📖 From GreekResources | Cursor: 0 |
| Commentary | 📖 From Sefaria | Cursor: 0 |
| Apocrypha | 📖 From GreekResources | Cursor: 0 |
| Tasks | ✅ None | Ready |

---

## Reading Progress

| Category | Current File | Cursor | Last Preview |
|----------|-------------|--------|--------------|
| Hebrew | - | 0 | Not started |
| Greek | - | 0 | Not started |
| Commentary | - | 0 | Not started |
| Apocrypha | - | 0 | Not started |

---

## Assigned Tasks

**No tasks assigned.**

---

## Activity Log

| Date | Category | Event |
|------|----------|-------|
| {datetime.now().strftime('%Y-%m-%d')} | System | Initialized |

---

## Meditation Space

[For reflections on readings...]
"""
    
    def _parse_sections(self):
        current = "header"
        lines = []
        for line in self.content.split('\n'):
            if line.startswith('##'):
                if current:
                    self.sections[current] = '\n'.join(lines)
                current = line.strip('# ').strip()
                lines = [line]
            else:
                lines.append(line)
        if current:
            self.sections[current] = '\n'.join(lines)
    
    def get_assigned_tasks(self) -> List[str]:
        section = self.sections.get("Assigned Tasks", "")
        tasks = []
        for line in section.split('\n'):
            line = line.strip()
            if line.startswith('- [ ]'):
                task = line[5:].strip()
                if task and not task.startswith('**'):
                    tasks.append(task)
        return tasks
    
    def add_log(self, category: str, event: str):
        log = self.sections.get("Activity Log", "")
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        new_line = f"| {timestamp} | {category} | {event} |"
        lines = log.split('\n')
        for i, line in enumerate(lines):
            if '|------' in line:
                lines.insert(i + 1, new_line)
                break
        self.sections["Activity Log"] = '\n'.join(lines)
    
    def add_meditation(self, category: str, text: str, source: str):
        """Append a meditation to the Meditation Space section."""
        section = self.sections.get("Meditation Space", "")
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        entry = (
            f"\n### {timestamp} — {category} ({source})\n\n"
            f"{text}\n"
        )
        if "[For reflections on readings...]" in section:
            section = section.replace("[For reflections on readings...]", "")
        self.sections["Meditation Space"] = section.rstrip() + entry
    
    def update_progress(self, category: str, filepath: str, cursor: int, preview: str):
        section = self.sections.get("Reading Progress", "")
        lines = section.split('\n')
        new_lines = []
        cat_row = False
        for line in lines:
            if f'| {category} ' in line or f'| {category} |' in line:
                cat_row = True
                parts = [p.strip() for p in line.split('|')]
                if len(parts) >= 5:
                    fname = Path(filepath).name[:20]
                    prev = preview[:30] + '...' if len(preview) > 30 else preview
                    new_lines.append(f"| {category} | {fname} | {cursor} | {prev} |")
                    continue
            new_lines.append(line)
        self.sections["Reading Progress"] = '\n'.join(new_lines)
        
        # Update status too
        status = self.sections.get("System Status", "")
        self.sections["System Status"] = re.sub(
            rf'\| {category} .*? \|',
            f'| {category} | 📖 Reading | Cursor: {cursor} |',
            status
        )
    
    def save(self):
        lines = []
        for name, content in self.sections.items():
            if name != "header":
                lines.append(content)
        self.content = '\n\n'.join(lines)
        self.content = re.sub(r'\*\*Last Updated:\*\* .*', 
                             f'**Last Updated:** {datetime.now().isoformat()}',
                             self.content)
        self.heartbeat_path.write_text(self.content, encoding='utf-8')


class StateManager:
    def __init__(self):
        self.state = ReadingState()
        self._load()
    
    def _load(self):
        if HEARTBEAT_DB.exists():
            try:
                data = json.loads(HEARTBEAT_DB.read_text(encoding='utf-8'))
                self.state = ReadingState(**data)
            except:
                pass
    
    def save(self):
        data = asdict(self.state)
        data['last_beat'] = datetime.now().isoformat()
        data['total_beats'] = self.state.total_beats + 1
        HEARTBEAT_DB.write_text(json.dumps(data, indent=2), encoding='utf-8')
    
    def get_state(self, cat: ReadingCategory) -> Tuple[str, int]:
        if cat == ReadingCategory.HEBREW:
            return self.state.hebrew_file, self.state.hebrew_cursor
        elif cat == ReadingCategory.GREEK:
            return self.state.greek_file, self.state.greek_cursor
        elif cat == ReadingCategory.COMMENTARY:
            return self.state.commentary_file, self.state.commentary_cursor
        elif cat == ReadingCategory.APOCRYPHA:
            return self.state.apocrypha_file, self.state.apocrypha_cursor
        return "", 0
    
    def set_state(self, cat: ReadingCategory, filepath: str, cursor: int):
        if cat == ReadingCategory.HEBREW:
            self.state.hebrew_file, self.state.hebrew_cursor = filepath, cursor
        elif cat == ReadingCategory.GREEK:
            self.state.greek_file, self.state.greek_cursor = filepath, cursor
        elif cat == ReadingCategory.COMMENTARY:
            self.state.commentary_file, self.state.commentary_cursor = filepath, cursor
        elif cat == ReadingCategory.APOCRYPHA:
            self.state.apocrypha_file, self.state.apocrypha_cursor = filepath, cursor
        self.state.last_category = cat.name.lower()


def choose_category(state: ReadingState, lib: ScriptureLibrary, force: Optional[str]) -> ReadingCategory:
    if force:
        return ReadingCategory[force.upper()]
    
    order = [ReadingCategory.HEBREW, ReadingCategory.GREEK, 
             ReadingCategory.COMMENTARY, ReadingCategory.APOCRYPHA]
    
    # Build available list
    avail = []
    if lib.tanach_files:
        avail.append(ReadingCategory.HEBREW)
    if lib.greek_files:
        avail.append(ReadingCategory.GREEK)
    if lib.commentary_files:
        avail.append(ReadingCategory.COMMENTARY)
    if lib.apocrypha_files:
        avail.append(ReadingCategory.APOCRYPHA)
    
    if not avail:
        return ReadingCategory.HEBREW
    
    # Rotate
    if state.last_category:
        try:
            last = ReadingCategory[state.last_category.upper()]
            idx = order.index(last)
            for i in range(1, len(order) + 1):
                cand = order[(idx + i) % len(order)]
                if cand in avail:
                    return cand
        except:
            pass
    
    return avail[0]


def main():
    ap = argparse.ArgumentParser(description="Heartbeat - Scriptural meditation")
    ap.add_argument("--task", help="Task to execute")
    ap.add_argument("--category", choices=['hebrew', 'greek', 'commentary', 'apocrypha'],
                   help="Force specific category")
    ap.add_argument("--refresh-cache", action="store_true", help="Refresh file cache")
    ap.add_argument("--dry-run", action="store_true", help="Preview only")
    args = ap.parse_args()
    
    print("=" * 70)
    print("  HEARTBEAT - Scriptural Meditation")
    print("  Hebrew | Greek | Commentary | Apocrypha")
    print("=" * 70)
    print()
    
    # Initialize
    print("[INIT] Loading scripture library...")
    lib = ScriptureLibrary()
    
    if args.refresh_cache:
        print("      Refreshing cache...")
        lib.refresh_cache()
    
    print(f"      Hebrew: {len(lib.tanach_files)} files")
    print(f"      Greek: {len(lib.greek_files)} files")
    print(f"      Commentary: {len(lib.commentary_files)} files")
    print(f"      Apocrypha: {len(lib.apocrypha_files)} files")
    
    # Step 1: Read HEARTBEAT.md
    print("\n[1/6] Reading HEARTBEAT.md...")
    hb = HeartbeatManager()
    hb.read()
    print("      [OK] Loaded")
    
    # Step 2: Choose category
    print("[2/6] Choosing category...")
    state = StateManager()
    cat = choose_category(state.state, lib, args.category)
    print(f"      [OK] {cat.name}")
    
    # Step 3: Read scripture
    print(f"[3/6] Reading {cat.name.lower()}...")
    curr_file, cursor = state.get_state(cat)
    filepath = lib.get_next_file(cat, curr_file)
    
    if not filepath:
        print(f"      [WARN] No files for {cat.name}")
        return
    
    print(f"      File: {filepath.name}")
    count = TOKENS_PER_READ.get(cat.name.lower(), 30)
    tokens, new_cursor = lib.read_tokens(filepath, cursor, count)
    
    if tokens:
        preview = ' '.join(tokens[:5])
        print(f"      Read {len(tokens)} tokens")
        print(f"      Preview: [Greek/Hebrew text omitted for console]")
        print(f"      Cursor: {cursor} -> {new_cursor}")
        state.set_state(cat, str(filepath), new_cursor)
    else:
        print("      [WARN] No tokens read")
    
    # Step 4: Check tasks
    print("[4/6] Checking tasks...")
    tasks = hb.get_assigned_tasks()
    if args.task:
        tasks.insert(0, args.task)
    
    if tasks:
        print(f"      Found {len(tasks)} tasks:")
        for t in tasks:
            print(f"        - {t}")
    else:
        print("      No tasks")
    
    # Step 5: Kimi interface + LLM meditation
    print("[5/6] Presenting to Kimi...")
    meditation = ""
    if tokens:
        print(f"      [OK] {cat.name} text presented")
        scripture_text = ' '.join(tokens)
        print("      Querying both LLMs for meditation...")
        
        try:
            router = get_router()
            prompt_text = (
                "You are a contemplative scholar. Read the following sacred text "
                "and provide a brief, thoughtful meditation or insight in 2-3 sentences.\n\n"
                f"Text: {scripture_text[:800]}"
            )
            payload = {
                "system": "You are a wise contemplative scholar offering brief, thoughtful meditations on sacred texts.",
                "prompt": prompt_text,
                "num_predict": 256,
                "temperature": 0.4,
                "stream": False,
            }
            results = router.query_all_endpoints(payload, timeout=(10, 120))
            
            meditations: List[str] = []
            for idx, data, err in results:
                if err or not data:
                    print(f"      [WARN] Endpoint {idx} failed: {err}")
                    continue
                text = (data.get("response") or "").strip()
                if text:
                    meditations.append(text)
                    print(f"      [OK] Meditation received from endpoint {idx}")
            
            if meditations:
                meditation = "\n\n".join(meditations)
            else:
                print("      [WARN] No meditation received from any endpoint")
        except Exception as e:
            print(f"      [WARN] LLM meditation failed: {e}")
    
    for t in tasks:
        print(f"      [OK] Task: {t}")
    
    # Step 6: Save
    print("[6/6] Saving...")
    if not args.dry_run:
        if tokens:
            hb.update_progress(cat.name, str(filepath), new_cursor, ' '.join(tokens[:10]))
            hb.add_log(cat.name, f"Read {len(tokens)} tokens from {filepath.name}")
        if meditation:
            hb.add_meditation(cat.name, meditation, filepath.name)
            hb.add_log("Meditation", f"LLM reflection on {filepath.name}")
        if tasks:
            hb.add_log("TASK", f"Executed {len(tasks)} tasks")
        hb.save()
        state.save()
        print("      [OK] Saved")
    else:
        print("      [DRY RUN]")
    
    print()
    print("=" * 70)
    print("  Shalom / Peace")
    print("=" * 70)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted.")
