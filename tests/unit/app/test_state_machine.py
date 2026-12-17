from readgoblin.app.state import AppState, PlaybackStateMachine


def test_valid_transition_idle_to_loading():
    sm = PlaybackStateMachine()
    assert sm.state == AppState.IDLE
    assert sm.transition(AppState.LOADING) is True
    assert sm.state == AppState.LOADING


def test_invalid_transition_rejected():
    sm = PlaybackStateMachine()
    assert sm.transition(AppState.PLAYING) is False
    assert sm.state == AppState.IDLE


def test_full_lifecycle():
    sm = PlaybackStateMachine()
    assert sm.transition(AppState.LOADING)
    assert sm.transition(AppState.PROCESSING)
    assert sm.transition(AppState.READY)
    assert sm.transition(AppState.PLAYING)
    assert sm.transition(AppState.PAUSED)
    assert sm.transition(AppState.PLAYING)
    assert sm.transition(AppState.STOPPED)
    assert sm.state == AppState.STOPPED


def test_rapid_start_pause_resume_stop_preserves_logic():
    sm = PlaybackStateMachine()
    sm.transition(AppState.LOADING)
    sm.transition(AppState.PROCESSING)
    sm.transition(AppState.READY)
    sm.transition(AppState.PLAYING)
    sm.transition(AppState.PAUSED)
    assert sm.state == AppState.PAUSED
    sm.transition(AppState.PLAYING)
    assert sm.state == AppState.PLAYING
    sm.transition(AppState.PAUSED)
    sm.transition(AppState.STOPPED)
    assert sm.state == AppState.STOPPED
    assert sm.transition(AppState.PLAYING) is False


def test_error_forces_state():
    sm = PlaybackStateMachine()
    sm.transition(AppState.LOADING)
    sm.force_error("boom")
    assert sm.state == AppState.ERROR
    assert sm.message == "boom"


def test_error_recovery_to_ready_and_playing():
    """AppState.ERROR must be able to transition to AppState.READY and proceed to AppState.PLAYING."""
    sm = PlaybackStateMachine()
    sm.transition(AppState.LOADING)
    sm.force_error("temporary error")
    assert sm.state == AppState.ERROR

    # Recover to READY
    assert sm.transition(AppState.READY) is True
    assert sm.state == AppState.READY

    # Proceed to PLAYING
    assert sm.transition(AppState.PLAYING) is True
    assert sm.state == AppState.PLAYING


def test_coordinator_start_recovers_from_error_when_document_loaded():
    """Coordinator.start() must automatically recover from AppState.ERROR when a document is present."""
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument

    coord = Coordinator()
    doc = Document(path="test.txt", name="test.txt", format=DocumentFormat.TXT, size_bytes=10)
    coord.extracted = ExtractedDocument(
        document=doc,
        original_text="Hello test",
        cleaned_text="Hello test",
        selected_language="en",
    )
    coord.state.force_error("mock playback glitch")
    assert coord.state.state == AppState.ERROR

    # start() should transition ERROR -> READY -> PLAYING
    coord.start()
    assert coord.state.state == AppState.PLAYING

