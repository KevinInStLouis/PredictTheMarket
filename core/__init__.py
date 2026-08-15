"""
Core Infrastructure for LMAgent

This package contains the foundational infrastructure that all modules depend on:
- StateMachine: Generic finite state machine implementation
- ProcessingContext: Shared data container passed between processing stages
- Logger: Centralized logging configuration

The core knows NOTHING about specific implementations (Gmail, Browser, etc.)
It only provides the framework for them to plug into.
"""

from .state_machine import StateMachine, State, Transition
from .context import ProcessingContext
from .logger import setup_logger, get_logger

__all__ = [
    'StateMachine',
    'State', 
    'Transition',
    'ProcessingContext',
    'setup_logger',
    'get_logger',
]
