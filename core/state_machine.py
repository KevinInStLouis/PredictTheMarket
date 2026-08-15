"""
Generic Finite State Machine Implementation

Provides a reusable state machine that can be configured for any workflow.
Used by the link processor to manage the complex multi-stage extraction process.
"""
from __future__ import annotations

from enum import Enum, auto
from typing import Callable, Dict, List, Optional, Any, Set
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


class State(Enum):
    """Base state enum - subclass this for specific workflows."""
    pass


@dataclass
class Transition:
    """Represents a state transition."""
    event: str
    from_state: State
    to_state: State
    guard: Optional[Callable[[Any], bool]] = None
    """Optional guard function - transition only occurs if guard(context) returns True."""


@dataclass
class StateConfig:
    """Configuration for a state including entry/exit handlers."""
    on_enter: Optional[Callable[[Any], Optional[str]]] = None
    """Handler called when entering state. Can return event to auto-trigger."""
    
    on_exit: Optional[Callable[[Any], None]] = None
    """Handler called when exiting state."""
    
    allowed_events: Set[str] = field(default_factory=set)
    """Events that are valid from this state."""


class StateMachine:
    """
    Generic finite state machine.
    
    Usage:
        # 1. Define states
        class MyState(State):
            IDLE = auto()
            WORKING = auto()
            DONE = auto()
        
        # 2. Create machine
        sm = StateMachine(MyState.IDLE)
        
        # 3. Define transitions
        sm.add_transition(Transition("start", MyState.IDLE, MyState.WORKING))
        sm.add_transition(Transition("finish", MyState.WORKING, MyState.DONE))
        
        # 4. Add handlers
        sm.on_enter(MyState.WORKING, lambda ctx: print("Starting work..."))
        
        # 5. Run
        sm.trigger("start", context)
    """
    
    def __init__(self, initial_state: State, context: Optional[Any] = None):
        """
        Initialize state machine.
        
        Args:
            initial_state: Starting state
            context: Shared context object passed to all handlers
        """
        self.current_state = initial_state
        self.context = context
        
        # Transitions indexed by (from_state, event)
        self._transitions: Dict[tuple[State, str], Transition] = {}
        
        # State configurations
        self._state_configs: Dict[State, StateConfig] = {}
        
        # Transition history for debugging
        self._history: List[tuple[State, str, State]] = []
        
        logger.debug(f"StateMachine initialized in state: {initial_state.name}")
    
    def add_transition(self, transition: Transition) -> None:
        """
        Add a valid state transition.
        
        Args:
            transition: Transition definition
        """
        key = (transition.from_state, transition.event)
        self._transitions[key] = transition
        
        # Track allowed events for this state
        if transition.from_state not in self._state_configs:
            self._state_configs[transition.from_state] = StateConfig()
        self._state_configs[transition.from_state].allowed_events.add(transition.event)
        
        logger.debug(f"Added transition: {transition.from_state.name} --{transition.event}--> {transition.to_state.name}")
    
    def on_enter(self, state: State, handler: Callable[[Any], Optional[str]]) -> None:
        """
        Register handler called when entering a state.
        
        Args:
            state: State to attach handler to
            handler: Function(context) that can return event to auto-trigger
        """
        if state not in self._state_configs:
            self._state_configs[state] = StateConfig()
        self._state_configs[state].on_enter = handler
        logger.debug(f"Registered on_enter handler for {state.name}")
    
    def on_exit(self, state: State, handler: Callable[[Any], None]) -> None:
        """
        Register handler called when exiting a state.
        
        Args:
            state: State to attach handler to
            handler: Function(context) called on exit
        """
        if state not in self._state_configs:
            self._state_configs[state] = StateConfig()
        self._state_configs[state].on_exit = handler
        logger.debug(f"Registered on_exit handler for {state.name}")
    
    def can_trigger(self, event: str) -> bool:
        """
        Check if an event can be triggered from current state.
        
        Args:
            event: Event name
        
        Returns:
            True if transition exists and guard passes
        """
        key = (self.current_state, event)
        if key not in self._transitions:
            return False
        
        transition = self._transitions[key]
        if transition.guard:
            return transition.guard(self.context)
        
        return True
    
    def trigger(self, event: str) -> bool:
        """
        Trigger a state transition.
        
        Args:
            event: Event name
        
        Returns:
            True if transition occurred, False if invalid
        """
        if not self.can_trigger(event):
            logger.warning(f"Cannot trigger '{event}' from state {self.current_state.name}")
            return False
        
        transition = self._transitions[(self.current_state, event)]
        from_state = self.current_state
        to_state = transition.to_state
        
        # Execute exit handler for current state
        if from_state in self._state_configs:
            exit_handler = self._state_configs[from_state].on_exit
            if exit_handler:
                logger.debug(f"Executing on_exit for {from_state.name}")
                try:
                    exit_handler(self.context)
                except Exception as e:
                    logger.error(f"on_exit handler failed for {from_state.name}: {e}")
        
        # Perform transition
        self.current_state = to_state
        self._history.append((from_state, event, to_state))
        
        logger.info(f"Transition: {from_state.name} --{event}--> {to_state.name}")
        
        # Execute enter handler for new state
        if to_state in self._state_configs:
            enter_handler = self._state_configs[to_state].on_enter
            if enter_handler:
                logger.debug(f"Executing on_enter for {to_state.name}")
                try:
                    next_event = enter_handler(self.context)
                    # Handler can auto-trigger next event
                    if next_event:
                        logger.debug(f"Auto-triggering: {next_event}")
                        return self.trigger(next_event)
                except Exception as e:
                    logger.error(f"on_enter handler failed for {to_state.name}: {e}")
                    raise
        
        return True
    
    def run_to_completion(self) -> None:
        """
        Keep processing auto-triggered events until stable.
        Useful when handlers return events that chain together.
        """
        max_iterations = 100  # Prevent infinite loops
        iterations = 0
        
        while iterations < max_iterations:
            # Check if current state has an auto-trigger
            config = self._state_configs.get(self.current_state)
            if config and config.on_enter:
                # on_enter returns next event or None
                try:
                    next_event = config.on_enter(self.context)
                    if next_event and self.can_trigger(next_event):
                        self.trigger(next_event)
                        iterations += 1
                        continue
                except Exception:
                    break
            break
        
        if iterations >= max_iterations:
            logger.error("State machine hit max iterations - possible infinite loop")
    
    def get_history(self) -> List[tuple[State, str, State]]:
        """Get list of all transitions that occurred."""
        return self._history.copy()
    
    def is_in_state(self, state: State) -> bool:
        """Check if machine is in given state."""
        return self.current_state == state
    
    def get_allowed_events(self) -> Set[str]:
        """Get set of events that can be triggered from current state."""
        config = self._state_configs.get(self.current_state)
        return config.allowed_events if config else set()
