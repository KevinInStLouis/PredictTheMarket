# Modular Architecture Design & Best Practices

## Executive Summary

This document proposes a **decentralized, plugin-based architecture** for the LMAgent system. The goal is to transform from a monolithic script collection into an extensible system where components can be added, removed, or modified without affecting the core.

---

## Part 1: Best Practices Review

### 1.1 Module Design Principles

#### Single Responsibility Principle (SRP)
Each module does ONE thing well:
- ❌ Bad: `utils.py` with 20 unrelated functions
- ✅ Good: `popup_handler.py` only handles popups

#### Dependency Inversion
High-level modules shouldn't depend on low-level details:
```python
# ❌ Bad - tightly coupled
from selenium import webdriver
class LinkProcessor:
    def __init__(self):
        self.driver = webdriver.Chrome()  # Hard dependency

# ✅ Good - depends on abstraction
class LinkProcessor:
    def __init__(self, browser: BrowserInterface):
        self.browser = browser  # Injectable dependency
```

#### Explicit Interfaces
Define contracts that modules must follow:
```python
from abc import ABC, abstractmethod

class ExtractorInterface(ABC):
    @abstractmethod
    def extract(self, html: str, url: str) -> str:
        """Extract article text from HTML."""
        pass
    
    @abstractmethod
    def supports(self, url: str) -> bool:
        """Check if this extractor handles this URL."""
        pass
```

### 1.2 State Machine Best Practices

#### Why State Machines?
- Complex workflows have many states (idle, loading, popup_detected, extracting, done, error)
- Prevents invalid transitions (can't extract before loading)
- Makes code testable - each state is testable in isolation
- Self-documenting - the state diagram IS the documentation

#### State Machine Structure
```python
from enum import Enum, auto
from dataclasses import dataclass
from typing import Optional, Callable

class ProcessingState(Enum):
    IDLE = auto()
    INITIALIZING = auto()
    LOADING_URL = auto()
    HANDLING_POPUPS = auto()
    EXTRACTING_CONTENT = auto()
    SAVING_OUTPUT = auto()
    COMPLETED = auto()
    FAILED = auto()
    CLEANUP = auto()

@dataclass
class StateContext:
    """Shared context passed between states."""
    url: str
    html: Optional[str] = None
    extracted_text: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    output_path: Optional[Path] = None

class StateMachine:
    """Generic state machine with transitions."""
    
    def __init__(self, initial_state: ProcessingState):
        self.state = initial_state
        self.transitions: dict[ProcessingState, dict[str, ProcessingState]] = {}
        self.handlers: dict[ProcessingState, Callable] = {}
        self.context: Optional[StateContext] = None
    
    def add_transition(self, from_state: ProcessingState, event: str, to_state: ProcessingState):
        """Define valid state transitions."""
        if from_state not in self.transitions:
            self.transitions[from_state] = {}
        self.transitions[from_state][event] = to_state
    
    def on_state(self, state: ProcessingState, handler: Callable):
        """Register handler for a state."""
        self.handlers[state] = handler
    
    def trigger(self, event: str) -> bool:
        """Trigger a state transition."""
        if event in self.transitions.get(self.state, {}):
            new_state = self.transitions[self.state][event]
            self._exit_state(self.state)
            self.state = new_state
            self._enter_state(new_state)
            return True
        return False
    
    def _enter_state(self, state: ProcessingState):
        """Call handler when entering a state."""
        if state in self.handlers:
            result = self.handlers[state](self.context)
            # Handler can trigger next transition
            if result:
                self.trigger(result)
```

---

## Part 2: Decentralized Architecture

### 2.1 Core Philosophy

**The Core Knows Nothing About Plugins**

The main program only knows:
1. How to discover plugins
2. The interface they must implement
3. How to pass context between them

Plugins know:
1. Their specific job
2. How to register themselves
3. How to read/write from shared context

### 2.2 Directory Structure

```
LMAgent/
│
├── core/                           # The only REQUIRED folder
│   ├── __init__.py
│   ├── main.py                     # Entry point - thin orchestrator
│   ├── plugin_manager.py           # Discovers and loads plugins
│   ├── state_machine.py            # Generic state machine
│   ├── context.py                  # Shared execution context
│   ├── event_bus.py                # Pub/sub for decoupled communication
│   └── README.md                   # Core architecture docs
│
├── plugins/                        # Each plugin is self-contained
│   ├── __init__.py
│   │
│   ├── browser_engine/             # Plugin: Browser automation
│   │   ├── __init__.py
│   │   ├── browser.py              # Main browser interface
│   │   ├── chrome_adapter.py       # Chrome-specific implementation
│   │   ├── popup_strategies/       # Modular popup handlers
│   │   │   ├── __init__.py
│   │   │   ├── base.py             # Abstract base class
│   │   │   ├── cookie_consent.py
│   │   │   ├── newsletter.py
│   │   │   ├── paywall_detector.py
│   │   │   └── README.md           # How to add new popup handlers
│   │   ├── config.yaml             # Plugin configuration
│   │   ├── requirements.txt        # Plugin-specific deps
│   │   └── README.md               # Plugin documentation
│   │
│   ├── extractors/                 # Plugin: Content extraction
│   │   ├── __init__.py
│   │   ├── extractor_base.py
│   │   ├── trafilatura_extractor.py
│   │   ├── newspaper_extractor.py
│   │   ├── readability_extractor.py
│   │   ├── fallback_extractor.py
│   │   ├── config.yaml
│   │   ├── requirements.txt
│   │   └── README.md
│   │
│   ├── gmail_connector/            # Plugin: Gmail IMAP
│   │   ├── __init__.py
│   │   ├── imap_client.py
│   │   ├── credential_manager.py
│   │   ├── link_extractor.py
│   │   ├── config.yaml
│   │   ├── requirements.txt
│   │   └── README.md
│   │
│   ├── output_writers/             # Plugin: Output formats
│   │   ├── __init__.py
│   │   ├── writer_base.py
│   │   ├── text_writer.py
│   │   ├── json_writer.py
│   │   ├── markdown_writer.py
│   │   ├── config.yaml
│   │   ├── requirements.txt
│   │   └── README.md
│   │
│   └── link_processor/             # Plugin: Main link processing workflow
│       ├── __init__.py
│       ├── processor.py            # Orchestrates other plugins
│       ├── state_definitions.py    # Link-specific states
│       ├── workflow.yaml           # State machine definition
│       └── README.md
│
├── config/                         # System-wide configuration
│   ├── system.yaml                 # Core settings
│   ├── logging.yaml                # Log configuration
│   └── README.md
│
├── data/                           # Data storage (not code)
│   ├── downloaded_emails/
│   ├── processed_articles/
│   ├── gmail_hyperlinks.csv
│   └── processed_links.csv
│
├── debugging/                      # Logs
│   └── *.log
│
├── tests/                          # Test suite mirrors structure
│   ├── core/
│   ├── plugins/
│   └── README.md
│
├── docs/                           # Additional documentation
│   ├── architecture/
│   ├── tutorials/
│   └── README.md
│
├── scripts/                        # Utility scripts
│   ├── install_plugin.py
│   ├── validate_plugins.py
│   └── setup.py
│
├── planning md/                    # Planning documents
│   ├── 01 - Link Processor Plan.md
│   ├── 02 - Gmail Downloader Reference.md
│   └── 03 - Modular Architecture Design.md
│
├── requirements.txt                # Core dependencies only
├── requirements-dev.txt            # Development dependencies
└── README.md                       # Project overview
```

### 2.3 Plugin Registration System

Plugins self-register using entry points or a manifest:

```python
# plugins/browser_engine/__init__.py

from core.plugin_manager import register_plugin
from .browser import BrowserPlugin

PLUGIN_INFO = {
    "name": "browser_engine",
    "version": "1.0.0",
    "description": "Browser automation using Selenium",
    "author": "Your Name",
    "interfaces": ["browser", "popup_handler"],
    "config_file": "config.yaml",
    "dependencies": ["selenium", "webdriver-manager"],
    "priority": 100,  # Lower = loaded first
}

# Register when module is imported
register_plugin(PLUGIN_INFO, BrowserPlugin)
```

### 2.4 Event-Driven Communication

Instead of direct calls, use events:

```python
# core/event_bus.py

from typing import Callable, Any
from collections import defaultdict

class EventBus:
    """Simple pub/sub event bus for decoupled communication."""
    
    def __init__(self):
        self._subscribers: defaultdict[str, list[Callable]] = defaultdict(list)
    
    def subscribe(self, event_type: str, handler: Callable):
        """Subscribe to an event type."""
        self._subscribers[event_type].append(handler)
    
    def publish(self, event_type: str, data: Any = None):
        """Publish an event to all subscribers."""
        for handler in self._subscribers[event_type]:
            try:
                handler(data)
            except Exception as e:
                # Log but don't crash other handlers
                logger.error(f"Event handler failed for {event_type}: {e}")

# Usage:
event_bus = EventBus()

# In popup handler plugin
event_bus.subscribe("popup_detected", lambda data: print(f"Popup: {data}"))

# In browser plugin
event_bus.publish("popup_detected", {"type": "cookie", "url": current_url})
```

### 2.5 Context Sharing

All plugins share a context object:

```python
# core/context.py

from dataclasses import dataclass, field
from typing import Any, Optional
from pathlib import Path

@dataclass
class ProcessingContext:
    """Shared context passed between all plugins."""
    
    # Input
    url: str
    source_email: Optional[str] = None
    
    # State (plugins can add to this)
    browser_instance: Any = None
    raw_html: Optional[str] = None
    extracted_text: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    
    # Output
    output_path: Optional[Path] = None
    success: bool = False
    error: Optional[str] = None
    
    # Plugin storage (namespaced)
    _plugin_data: dict = field(default_factory=dict)
    
    def set(self, plugin_name: str, key: str, value: Any):
        """Store plugin-specific data."""
        if plugin_name not in self._plugin_data:
            self._plugin_data[plugin_name] = {}
        self._plugin_data[plugin_name][key] = value
    
    def get(self, plugin_name: str, key: str, default=None):
        """Retrieve plugin-specific data."""
        return self._plugin_data.get(plugin_name, {}).get(key, default)
```

---

## Part 3: State Machine for Link Processing

### 3.1 State Diagram

```
                    ┌─────────────┐
                    │    IDLE     │
                    └──────┬──────┘
                           │ start
                           ▼
              ┌────────────────────────┐
              │     INITIALIZING       │───error──►┌────────┐
              │  (load plugins, setup) │           │ FAILED │
              └───────────┬────────────┘           └───┬────┘
                          │ ready                    │
                          ▼                          │ cleanup
              ┌────────────────────────┐             │
              │      LOADING_URL       │◄────────────┘
              │   (browser navigation) │
              └───────────┬────────────┘
                          │ loaded / timeout
                          ▼
              ┌────────────────────────┐
              │   HANDLING_POPUPS      │
              │ (try strategies 1-by-1)│
              └───────────┬────────────┘
                          │ popups_cleared / no_popups
                          ▼
              ┌────────────────────────┐
              │  EXTRACTING_CONTENT    │───error──►┐
              │ (try extractors 1-by-1)│           │
              └───────────┬────────────┘           │
                          │ extracted              │
                          ▼                        │
              ┌────────────────────────┐           │
              │     SAVING_OUTPUT      │           │
              └───────────┬────────────┘           │
                          │ saved                  │
                          ▼                        │
                    ┌─────────┐                    │
                    │COMPLETED│────────────────────┘
                    └─────────┘
```

### 3.2 State Machine Implementation

```python
# plugins/link_processor/state_definitions.py

from enum import Enum, auto
from core.state_machine import StateMachine, StateContext

class LinkState(Enum):
    IDLE = auto()
    INITIALIZING = auto()
    LOADING_URL = auto()
    HANDLING_POPUPS = auto()
    EXTRACTING_CONTENT = auto()
    SAVING_OUTPUT = auto()
    COMPLETED = auto()
    FAILED = auto()
    CLEANUP = auto()

def create_link_processor_sm() -> StateMachine:
    """Create configured state machine for link processing."""
    sm = StateMachine(LinkState.IDLE)
    
    # Define valid transitions
    sm.add_transition(LinkState.IDLE, "start", LinkState.INITIALIZING)
    sm.add_transition(LinkState.INITIALIZING, "ready", LinkState.LOADING_URL)
    sm.add_transition(LinkState.INITIALIZING, "error", LinkState.FAILED)
    
    sm.add_transition(LinkState.LOADING_URL, "loaded", LinkState.HANDLING_POPUPS)
    sm.add_transition(LinkState.LOADING_URL, "timeout", LinkState.FAILED)
    
    sm.add_transition(LinkState.HANDLING_POPUPS, "popups_cleared", LinkState.EXTRACTING_CONTENT)
    sm.add_transition(LinkState.HANDLING_POPUPS, "no_popups", LinkState.EXTRACTING_CONTENT)
    
    sm.add_transition(LinkState.EXTRACTING_CONTENT, "extracted", LinkState.SAVING_OUTPUT)
    sm.add_transition(LinkState.EXTRACTING_CONTENT, "error", LinkState.FAILED)
    
    sm.add_transition(LinkState.SAVING_OUTPUT, "saved", LinkState.COMPLETED)
    sm.add_transition(LinkState.SAVING_OUTPUT, "error", LinkState.FAILED)
    
    sm.add_transition(LinkState.FAILED, "cleanup", LinkState.CLEANUP)
    sm.add_transition(LinkState.COMPLETED, "cleanup", LinkState.CLEANUP)
    
    return sm
```

### 3.3 Plugin State Handlers

Each plugin registers handlers for states it cares about:

```python
# plugins/browser_engine/browser.py

from core.plugin_manager import register_state_handler
from plugins.link_processor.state_definitions import LinkState
from core.context import ProcessingContext

def handle_loading_url(context: ProcessingContext) -> str:
    """State handler for LOADING_URL."""
    browser = context.browser_instance
    
    try:
        browser.get(context.url)
        # Wait for load
        WebDriverWait(browser, 30).until(
            EC.presence_of_element_located(("tag name", "body"))
        )
        return "loaded"
    except TimeoutException:
        return "timeout"

# Register this plugin's handler
register_state_handler(
    plugin="browser_engine",
    state=LinkState.LOADING_URL,
    handler=handle_loading_url,
    priority=100
)
```

---

## Part 4: CRITIQUE - Pros and Cons

### 4.1 Advantages

| Benefit | Explanation |
|---------|-------------|
| **Testability** | Each plugin is testable in isolation with mocked dependencies |
| **Extensibility** | New popup handlers? Just add a file in `popup_strategies/` |
| **Replaceability** | Want to use Playwright instead of Selenium? Swap the browser plugin |
| **Team scaling** | Different developers can work on different plugins without conflicts |
| **Documentation** | Each plugin's README documents that component thoroughly |
| **Debugging** | State machine makes it obvious where failures occur |
| **Reusability** | The browser plugin can be used by other tools you build |

### 4.2 Disadvantages

| Drawback | Mitigation |
|----------|------------|
| **Initial complexity** | Overkill for a simple script. Only worth it if system will grow. |
| **Indirection overhead** | Event bus is slower than direct calls (negligible for this use case). |
| **Learning curve** | New contributors must understand the plugin system. |
| **Configuration sprawl** | Multiple YAML/JSON files to manage. Use schema validation. |
| **Debugging complexity** | Harder to trace execution across event boundaries. Good logging mitigates this. |

### 4.3 When NOT to Use This Architecture

❌ **Don't use if:**
- This is a one-off script you'll never modify
- Only one person will ever maintain it
- Timeline is < 1 week
- No plans for new features

✅ **DO use if:**
- You plan to add more data sources (RSS, APIs, etc.)
- Multiple extraction strategies need A/B testing
- You want to reuse components in other projects
- Multiple people might contribute
- System will run for months/years

### 4.4 Middle Ground - Pragmatic Approach

**Recommendation:** Start with a "modular monolith" and extract plugins as needed.

```
Phase 1 (Now): Organized monolith
    - Keep everything in one codebase
    - Use clear module boundaries
    - Define interfaces (even if not enforced)
    - Document as if they were separate plugins

Phase 2 (After link processor works): Extract if needed
    - If you add a 3rd extraction method → Extract extractors/
    - If you add RSS support → Extract connectors/
    - If components need separate releases → Full plugin system
```

This gives you 80% of the benefits with 20% of the overhead.

---

## Part 5: Implementation Roadmap

### Option A: Full Decentralized (Future-proof)
1. Build `core/` infrastructure first
2. Port `gmail_downloader` to plugin
3. Build `link_processor` as workflow plugin
4. Add remaining components as plugins

**Time estimate:** 3-4 days for core + 2-3 days per plugin

### Option B: Modular Monolith (Recommended)
1. Create `core/` with state machine and context
2. Create organized modules with clear interfaces
3. Document each module with its own README
4. Keep imports direct (no plugin manager yet)

**Time estimate:** 1-2 days

### Option C: Current Approach (Minimal)
1. Build `link_processor.py` as a single file
2. Use simple functions and comments
3. No state machine, just sequential code

**Time estimate:** 4-6 hours

---

## Recommendation

**Go with Option B (Modular Monolith)** because:

1. Your system has clear boundaries (Gmail, Browser, Extraction, Output)
2. You want to process links differently based on source (news vs press releases)
3. You'll likely add more sources (RSS feeds, APIs)
4. The state machine makes error handling much cleaner
5. You can always extract to full plugins later if needed

**Directory structure for Option B:**

```
LMAgent/
├── core/
│   ├── __init__.py
│   ├── state_machine.py      # Generic state machine
│   ├── context.py            # ProcessingContext
│   └── logger.py             # Shared logging setup
│
├── modules/
│   ├── __init__.py
│   ├── gmail/
│   │   ├── __init__.py
│   │   ├── downloader.py     # Refactored gmail_downloader
│   │   ├── credentials.py    # Credential management
│   │   └── README.md
│   │
│   ├── browser/
│   │   ├── __init__.py
│   │   ├── driver.py         # Selenium wrapper
│   │   ├── popups/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── cookie_handler.py
│   │   │   └── newsletter_handler.py
│   │   └── README.md
│   │
│   ├── extractors/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── trafilatura_ext.py
│   │   ├── newspaper_ext.py
│   │   └── README.md
│   │
│   └── link_processor/
│       ├── __init__.py
│       ├── processor.py      # Main orchestrator
│       ├── states.py         # Link processing states
│       └── README.md
│
└── main.py                   # Entry point
```

This gives you clean separation, documented modules, and room to grow without premature complexity.
