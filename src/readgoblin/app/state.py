"""
Application state machine and lifecycle definitions for ReadGoblin.

Manages playback transitions (IDLE, READY, PLAYING, PAUSED, etc.) to guarantee
deterministic behavior across the user interface and background workers.
"""

from __future__ import annotations

from enum import Enum


class AppState(Enum):
    """
    Enumeration of all valid lifecycle states in ReadGoblin.

    Purpose:
        Restricts UI and player states to prevent invalid transitions,
        such as playing when no document is loaded or pausing while stopped.

    Values:
        IDLE: No document loaded or app just initialized.
        LOADING: Document file is being read from disk.
        PROCESSING: Document text is being cleaned, unformatted, and parsed.
        READY: Document is loaded and ready for playback or translation.
        PLAYING: Audio synthesis and playback is currently active.
        PAUSED: Playback is suspended, maintaining current sentence position.
        STOPPED: Playback is terminated and position is reset to start.
        FINISHED: Playback reached the end of the document.
        ERROR: An unrecoverable failure occurred.
    """

    IDLE = "idle"
    LOADING = "loading"
    PROCESSING = "processing"
    READY = "ready"
    PLAYING = "playing"
    PAUSED = "paused"
    STOPPED = "stopped"
    FINISHED = "finished"
    ERROR = "error"


ALLOWED: dict[AppState, set[AppState]] = {
    AppState.IDLE: {AppState.LOADING, AppState.READY, AppState.ERROR},
    AppState.LOADING: {AppState.PROCESSING, AppState.IDLE, AppState.ERROR},
    AppState.PROCESSING: {AppState.READY, AppState.IDLE, AppState.ERROR},
    AppState.READY: {AppState.PLAYING, AppState.LOADING, AppState.IDLE, AppState.ERROR},
    AppState.PLAYING: {AppState.PAUSED, AppState.STOPPED, AppState.FINISHED, AppState.ERROR},
    AppState.PAUSED: {AppState.PLAYING, AppState.STOPPED, AppState.ERROR},
    AppState.STOPPED: {AppState.IDLE, AppState.LOADING, AppState.READY, AppState.ERROR},
    AppState.FINISHED: {AppState.READY, AppState.IDLE, AppState.PLAYING, AppState.STOPPED},
    AppState.ERROR: {AppState.IDLE, AppState.LOADING, AppState.READY},
}


class PlaybackStateMachine:
    """
    Finite state machine enforcing valid state transitions in the application.

    Purpose:
        Validates transition requests according to the ALLOWED graph and records
        error messages when transitions fail.

    Usage:
        sm = PlaybackStateMachine()
        if sm.transition(AppState.LOADING):
            ...
    """

    def __init__(self) -> None:
        """
        Initialize the state machine to the default IDLE state.

        Purpose:
            Prepares the state machine with no active document and clear status.

        Usage:
            machine = PlaybackStateMachine()
        """
        self.state = AppState.IDLE
        self.message: str | None = None

    def can_transition(self, target: AppState) -> bool:
        """
        Check if transitioning to the target state is permissible from the current state.

        Purpose:
            Allows conditional UI checks (e.g. enabling/disabling buttons) without mutating state.

        Usage:
            if machine.can_transition(AppState.PLAYING):
                btn_play.setEnabled(True)

        Args:
            target: The desired destination AppState.

        Returns:
            True if the transition is defined in ALLOWED, False otherwise.
        """
        return target in ALLOWED.get(self.state, set())

    def transition(self, target: AppState, message: str | None = None) -> bool:
        """
        Attempt to transition to the target state with an optional context message.

        Purpose:
            Safely advances the state machine if valid, updating error or status messages.

        Usage:
            success = machine.transition(AppState.READY)

        Args:
            target: The desired destination AppState.
            message: Optional status or diagnostic message to store.

        Returns:
            True if transition succeeded, False if disallowed.
        """
        if not self.can_transition(target):
            return False
        self.state = target
        self.message = message
        return True

    def force_error(self, message: str) -> None:
        """
        Forcefully transition the state machine to ERROR regardless of current state.

        Purpose:
            Ensures unhandled exceptions or background worker failures immediately place
            the application in an explicit ERROR state with a descriptive message.

        Usage:
            machine.force_error("Failed to initialize audio device.")

        Args:
            message: Diagnostic error explanation to present to the user or logger.
        """
        self.state = AppState.ERROR
        self.message = message
