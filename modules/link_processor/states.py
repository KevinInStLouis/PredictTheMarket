"""
Link Processing State Machine

Defines states and transitions for the link processing workflow.
"""
from __future__ import annotations

from enum import Enum, auto
from typing import Optional

from core.state_machine import StateMachine, State, Transition
from core.context import ProcessingContext
from core.logger import get_logger

logger = get_logger(__name__)


class ProcessingState(Enum):
    """States for link processing workflow."""
    IDLE = auto()
    INITIALIZING = auto()
    LOADING_URL = auto()
    HANDLING_POPUPS = auto()
    CHECKING_PAYWALL = auto()
    EXTRACTING_CONTENT = auto()
    SAVING_OUTPUT = auto()
    COMPLETED = auto()
    FAILED = auto()
    CLEANUP = auto()


def create_state_machine(context: ProcessingContext) -> StateMachine:
    """
    Create configured state machine for link processing.
    
    Args:
        context: Processing context
    
    Returns:
        Configured StateMachine
    """
    sm = StateMachine(ProcessingState.IDLE, context)
    
    # Define all valid transitions
    transitions = [
        # Start
        Transition("start", ProcessingState.IDLE, ProcessingState.INITIALIZING),
        
        # Initialization success/failure
        Transition("ready", ProcessingState.INITIALIZING, ProcessingState.LOADING_URL),
        Transition("init_failed", ProcessingState.INITIALIZING, ProcessingState.FAILED),
        
        # Loading success/failure
        Transition("loaded", ProcessingState.LOADING_URL, ProcessingState.HANDLING_POPUPS),
        Transition("load_timeout", ProcessingState.LOADING_URL, ProcessingState.FAILED),
        Transition("load_error", ProcessingState.LOADING_URL, ProcessingState.FAILED),
        
        # Popups handled, check for paywall
        Transition("popups_done", ProcessingState.HANDLING_POPUPS, ProcessingState.CHECKING_PAYWALL),
        
        # Paywall check results
        Transition("paywall_found", ProcessingState.CHECKING_PAYWALL, ProcessingState.FAILED),
        Transition("no_paywall", ProcessingState.CHECKING_PAYWALL, ProcessingState.EXTRACTING_CONTENT),
        
        # Extraction success/failure
        Transition("extracted", ProcessingState.EXTRACTING_CONTENT, ProcessingState.SAVING_OUTPUT),
        Transition("extraction_failed", ProcessingState.EXTRACTING_CONTENT, ProcessingState.FAILED),
        
        # Saving success/failure
        Transition("saved", ProcessingState.SAVING_OUTPUT, ProcessingState.COMPLETED),
        Transition("save_failed", ProcessingState.SAVING_OUTPUT, ProcessingState.FAILED),
        
        # Cleanup from any terminal state
        Transition("cleanup", ProcessingState.COMPLETED, ProcessingState.CLEANUP),
        Transition("cleanup", ProcessingState.FAILED, ProcessingState.CLEANUP),
    ]
    
    for t in transitions:
        sm.add_transition(t)
    
    logger.debug("State machine created with all transitions")
    return sm
