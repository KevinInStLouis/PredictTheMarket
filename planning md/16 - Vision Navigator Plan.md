# Vision Navigator Plan

## Goal
Replace menu option [19] with a vision-based screen navigator that can:
1. Take screenshots of the screen
2. Use llava-phi3 (.210) to identify UI elements and text
3. Navigate/click based on what it sees (PyAutoGUI)
4. Ultimately: highlight and copy text from the screen automatically

## Architecture

### Grid-Based Coordinate System
- Screen divided into 3x3 grid (9 regions, numbered 1-9)
- Vision model identifies which region contains target element
- Click center of chosen region
- Subdivide region further for precision (recursive zoom)

### Modes for Option [19]
1. **describe** - Standard screen description
2. **navigate** - Grid-based find-and-click on elements
3. **highlight** - Click-drag to select text
4. **read** - Extract/transcribe text from screenshot

### Key Dependencies
- PyAutoGUI (installed in .venv)
- PIL/Pillow (available)
- vision_config.py (llava-phi3 on .210)

## Implementation Notes

### Grid Prompting Technique
```
"The screen is divided into a 3x3 grid numbered 1-9 
(starting top-left, left-to-right, top-to-bottom).
Which region contains [target]?"
```

### Region Math
```python
screen = ImageGrab.grab()  # (left, top, right, bottom)
cell_w = screen.width // 3
cell_h = screen.height // 3
# Region 5 (center) = (cell_w, cell_h, 2*cell_w, 2*cell_h)
```

### Text Highlighting Flow
1. Screenshot → identify text region via grid
2. Ask model: best selection strategy (triple-click, Ctrl+A, click-drag)
3. PyAutoGUI executes:
   - `pyautogui.click(x, y)`
   - `pyautogui.dragTo(x2, y2, duration=0.5)`
   - `pyautogui.keyDown('ctrl'); pyautogui.keyDown('c'); pyautogui.keyUp('c'); pyautogui.keyUp('ctrl')`

## Current State (2026-05-20)
- llava-phi3 pulled and working on .210 ✅
- PyAutoGUI installed ✅
- vision_config.py exists ✅
- vision_test.py exists (basic screenshot → describe)
- Need to BUILD: vision_navigator.py (replace vision_test.py)

## Files to Modify
- `vision_test.py` → rename/replace with `vision_navigator.py`
- `main.py` option [19] handler

## Pending Decisions
- Should we overlay grid numbers ON the screenshot before sending to model?
  - Pro: model can directly read numbers
  - Con: requires PIL drawing code
  - Alternative: describe grid in prompt without visual overlay
- How many zoom levels? 2-3 should be enough for most UI elements
- Should we save screenshots for debugging? Yes → `debugging/vision_navigator/`
