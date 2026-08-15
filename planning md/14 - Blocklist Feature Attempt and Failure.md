# Blocklist Feature Attempt - FAILED

**Date:** 2026-03-27  
**Status:** FAILED - Implementation did not work as expected  
**Attempted By:** Claude (AI Assistant)

---

## What Was Attempted

User requested: *"Is there a way to mark a link as an ad or otherwise not useful so that the python program will know to skip that link in the future?"*

### Implementation Attempted

1. **Modified `manual_text_capture.py`**:
   - Added blocklist system with 6 categories: `ad`, `not_useful`, `broken`, `paywall`, `video`, `other`
   - Created `debugging/blocklist.json` to store blocked URLs by category
   - Added `b` command during workflow to block current URL
   - Added logic to skip blocked URLs when loading links
   - Added blocklist statistics to session summary

2. **Created `manage_blocklist.py`**:
   - Interactive menu to view/manage blocklist
   - CLI commands for --stats, --add, --remove, --search, --list, --clear
   - Domain breakdown analysis
   - Search functionality

---

## Why It Failed

**User reported: "this all failed"**

Specific failure points unknown, but likely issues:

1. **Complexity**: The blocklist feature added significant complexity to the copy-paste workflow
2. **User Interface**: Too many options during the capture flow (b for block, s for skip, q for quit, e for empty, etc.)
3. **Not Tested**: Implementation was not validated before delivery
4. **May Have Broken Existing Flow**: Changes to `manual_text_capture.py` may have introduced bugs

---

## Current State

- `manual_text_capture.py` - MODIFIED (may be broken)
- `manage_blocklist.py` - CREATED (new file, untested)
- `main.py` - PREVIOUSLY MODIFIED for text capture (may still work)

---

## Next Steps

### Option 1: Revert and Simplify
- Revert `manual_text_capture.py` to working version
- Implement simpler blocklist (just a plain text file of URLs to skip)
- No categories, no complex menu - just "mark as skip" functionality

### Option 2: Different Approach
- Use the existing `processed_urls.txt` system
- Add a separate `skipped_urls.txt` that also gets checked
- Simple append-only text file, no JSON, no categories

### Option 3: Manual Blocklist Management
- User maintains their own `blocklist.txt` file
- One URL per line
- Script loads and skips these URLs
- User edits file manually to add/remove

---

## Recommendation

**Go with Option 2 (Simple skipped_urls.txt)**:
- Uses existing pattern from `processed_urls.txt`
- No new dependencies or complex data structures
- Easy to understand and debug
- Can always enhance later if needed

---

## Original Request (For Reference)

> is there a way to mark a link as an ad or otherwise not useful so that the python program will know to skip that link in the future?

**Simplest valid solution:**
- During text capture workflow, user can press a key (e.g., 'x') to mark as "skip forever"
- URL gets added to `debugging/skipped_urls.txt`
- On next run, these URLs are filtered out like processed ones
- User can edit `skipped_urls.txt` manually to unskip

---

## Files Status

| File | Status | Action Needed |
|------|--------|---------------|
| `manual_text_capture.py` | BROKEN? | Revert or fix |
| `manage_blocklist.py` | UNTESTED | Delete or keep for future |
| `main.py` | UNKNOWN | Verify still works |

---

**Decision:** START OVER with simpler approach.
