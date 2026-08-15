# Core Infrastructure

The `core/` package provides foundational infrastructure that all modules depend on.

## Philosophy

The core knows **nothing** about specific business logic (Gmail, Browser, etc.).
It only provides:

1. **StateMachine** - Generic finite state machine for complex workflows
2. **ProcessingContext** - Shared data container for cross-module communication
3. **Logger** - Centralized logging configuration

## Components

### StateMachine

Manages complex multi-step workflows with defined states and transitions.

```python
from core.state_machine import StateMachine, State, Transition
from enum import Enum, auto

class MyState(Enum):
    IDLE = auto()
    WORKING = auto()
    DONE = auto()

sm = StateMachine(MyState.IDLE)
sm.add_transition(Transition("start", MyState.IDLE, MyState.WORKING))
sm.add_transition(Transition("finish", MyState.WORKING, MyState.DONE))

sm.trigger("start")  # IDLE -> WORKING
sm.trigger("finish")  # WORKING -> DONE
```

### ProcessingContext

Shared data container passed between all processing stages.

```python
from core.context import ProcessingContext

ctx = ProcessingContext(url="https://example.com")

# Browser module sets HTML
ctx.raw_html = browser.get_page_source()

# Extractor module reads HTML, sets text
ctx.extracted_text = trafilatura.extract(ctx.raw_html)

# Writer module saves text
ctx.output_path = writer.save(ctx.extracted_text)
```

### Logger

Consistent logging across all modules.

```python
from core.logger import get_logger

logger = get_logger(__name__)  # Each module gets its own log file
logger.info("Something happened")
logger.debug("Details: %s", data)
```

## Design Principles

1. **No circular dependencies** - Core never imports from modules
2. **Dependency injection** - Context is passed, not global
3. **Fail gracefully** - Core components handle errors without crashing
4. **Self-documenting** - State machines make workflow visible
