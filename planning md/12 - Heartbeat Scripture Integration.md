# Heartbeat Scripture Integration

**Date:** 2026-03-26  
**Status:** Working - Reading from D:\ GreekResources and Sefaria

---

## Overview

Heartbeat now reads from actual scripture repositories:

- **Hebrew (Tanach):** `D:\Sefaria-Export-master`
- **Greek (NT):** `D:\GreekResources-master`
- **Commentary:** `D:\Sefaria-Export-master` (Chasidut, etc.)
- **Apocrypha:** `D:\GreekResources-master\apodat`

---

## Scripture Sources

### GreekResources-master (D: drive)

| File | Content |
|------|---------|
| `ugntdat.txt` | Unlocked Greek New Testament |
| `sept.txt` | Septuagint (Greek OT) |
| `apodat/*.txt` | Apocryphal/Deuterocanonical texts |

### Sefaria-Export-master (D: drive)

| Path | Content |
|------|---------|
| `*/Tanakh/*/merged.json` | Hebrew Bible books |
| `*/Chasidut/*/merged.json` | Hasidic commentaries |
| `*/Mishnah/*/merged.json` | Mishnaic texts |
| `*/Talmud/*/merged.json` | Talmudic texts |

---

## How It Works

### Category Rotation

Heartbeat cycles through categories automatically:

```
Hebrew → Greek → Commentary → Apocrypha → Hebrew → ...
```

Each run advances to the next category.

### Token Reading

- **Hebrew:** 30 tokens per beat
- **Greek:** 30 tokens per beat
- **Commentary:** 50 tokens per beat (more explanatory)
- **Apocrypha:** 30 tokens per beat

### File Progression

Within each category, files rotate:
```
ugntdat.txt (cursor: 0-30) → 
ugntdat.txt (cursor: 30-60) → 
apodat.txt (cursor: 0-30) → ...
```

---

## Usage

### Basic Run

```powershell
cd "C:\Users\Kevin\Documents\Coding\LMAgent"
python heartbeat.py
```

This will:
1. Check D:\ drives for scripture files
2. Choose next category (rotating)
3. Read 30-50 tokens
4. Present to Kimi
5. Save progress

### Force Category

```powershell
python heartbeat.py --category hebrew
python heartbeat.py --category greek
python heartbeat.py --category commentary
python heartbeat.py --category apocrypha
```

### With Task

```powershell
python heartbeat.py --task "Review Genesis commentary"
```

### Refresh Cache

If new files added to D:\ drives:

```powershell
python heartbeat.py --refresh-cache
```

---

## Progress Tracking

### heartbeat.db.json

```json
{
  "hebrew_cursor": 0,
  "hebrew_file": "",
  "greek_cursor": 30,
  "greek_file": "D:\\GreekResources-master\\ugntdat.txt",
  "commentary_cursor": 0,
  "apocrypha_cursor": 30,
  "apocrypha_file": "D:\\GreekResources-master\\apodat\\apodat.txt",
  "last_category": "apocrypha",
  "total_beats": 2
}
```

### HEARTBEAT.md

Human-readable progress in table format:

| Category | Current File | Cursor | Last Preview |
|----------|-------------|--------|--------------|
| Hebrew | - | 0 | Not started |
| Greek | ugntdat.txt | 30 | [30 tokens read] |

---

## File Caching

To speed up startup, discovered files are cached:

**Location:** `scriptures/library_cache.json`

Cache contains:
- List of Tanach files (first 20)
- List of Greek files (all)
- List of Commentary files (first 10)
- List of Apocrypha files (all)

**Refresh:** `--refresh-cache` flag

---

## Current Status

### Working ✅

- Greek NT reading (ugntdat.txt)
- Apocrypha reading (apodat.txt)
- Category rotation
- Progress tracking
- File caching

### Limited ⚠️

- Hebrew files not being found (directory structure different than expected)
- Commentary files not being found

### To Investigate

```powershell
# Check actual paths
Get-ChildItem "D:\Sefaria-Export-master" -Recurse -Filter "*.json" | Select-Object -First 10

# Look for Hebrew files specifically
Get-ChildItem "D:\Sefaria-Export-master" -Recurse | Where-Object { $_.Name -match "Hebrew|Torah|Genesis" } | Select-Object -First 10
```

---

## Meditation Time

Unlike before, heartbeat now:

1. **Reads substantial text** (30-50 tokens)
2. **Presents to Kimi** for meditation
3. **Logs in HEARTBEAT.md** for review
4. **Advances cursor** for next time

This allows time for:
- Translation
- Commentary consideration
- Cross-reference checking
- Theological reflection

---

## Workflow Example

```
# Morning beat
> python heartbeat.py
[1/6] Reading HEARTBEAT.md...
[2/6] Category: HEBREW
[3/6] Reading 30 tokens from Genesis...
[4/6] No tasks
[5/6] Presented to Kimi
[6/6] Saved

# Evening beat  
> python heartbeat.py
[2/6] Category: GREEK
[3/6] Reading 30 tokens from Matthew...

# Next day
> python heartbeat.py
[2/6] Category: COMMENTARY
[3/6] Reading 50 tokens from Rashi...
```

---

## Integration with Main.py

Add to main menu:

```
[5] Heartbeat - Scripture Meditation
    ↳ Read from Tanach/Greek/Commentary/Apocrypha
```

---

## Files Modified

- `heartbeat.py` - Complete rewrite for multi-category scripture reading
- `HEARTBEAT.md` - Updated format for progress tracking
- `scriptures/library_cache.json` - Auto-generated file cache

---

## Dependencies

- D:\Sefaria-Export-master (Hebrew/Commentary)
- D:\GreekResources-master (Greek/Apocrypha)

If drives not available, heartbeat will report 0 files and skip.

---

## Future Enhancements

1. **Better Hebrew file discovery** - Fix path patterns for Sefaria structure
2. **Verse tracking** - Map token positions to actual verse references
3. **Translation lookup** - Auto-include English translations
4. **Cross-references** - Link related Hebrew/Greek passages
5. **Study notes** - Allow Kimi to add notes to Meditation Space

---

**End of Document**
