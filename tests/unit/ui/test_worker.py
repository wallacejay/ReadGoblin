from readgoblin.speech.base import Voice
from readgoblin.ui.workers import SpeakWorker


class FakeEngine:
    def __init__(self):
        self.spoken: list[str] = []
        self.speeds: list[float] = []

    def set_speed(self, speed: float) -> None:
        self.speeds.append(speed)

    def start(self, text: str, voice: Voice, speed: float) -> None:
        self.spoken.append(text)

    def stop(self) -> None:
        pass


def test_worker_speaks_all_chunks_synchronously():
    v = Voice(id="x", name="x", language="en", engine="fake")
    w = SpeakWorker(lambda: FakeEngine(), v, ["a", "b", "c"], 0, 1.0)
    w.run()
    assert w.engine is not None
    assert w.engine.spoken == ["a", "b", "c"]
    assert w.index == 3


def test_worker_resumes_from_position():
    v = Voice(id="x", name="x", language="en", engine="fake")
    w = SpeakWorker(lambda: FakeEngine(), v, ["a", "b", "c"], 1, 1.0)
    w.run()
    assert w.engine.spoken == ["b", "c"]


def test_worker_factory_failure_reports():
    v = Voice(id="x", name="x", language="en", engine="fake")
    errors: list[str] = []

    def bad_factory():
        raise RuntimeError("no engine")

    w = SpeakWorker(bad_factory, v, ["a"], 0, 1.0)
    w.failed.connect(errors.append)
    w.run()
    assert errors and "no engine" in errors[0]


def test_worker_engine_failure_reports():
    v = Voice(id="x", name="x", language="en", engine="fake")
    errors: list[str] = []

    class Boom(FakeEngine):
        def start(self, text, voice, speed):
            raise RuntimeError("synth boom")

    w = SpeakWorker(Boom, v, ["a"], 0, 1.0)
    w.failed.connect(errors.append)
    w.run()
    # failed is now emitted twice: once with the engine error detail, once with the summary
    assert any("synth boom" in e or "Could not speak any" in e for e in errors)


def test_worker_skips_bad_chunk_and_continues():
    v = Voice(id="x", name="x", language="en", engine="fake")
    done: list[int] = []
    skipped: list[list] = []
    finished: list[bool] = []

    class Flaky(FakeEngine):
        def start(self, text, voice, speed):
            if "bad" in text:
                raise RuntimeError("boom")
            self.spoken.append(text)

    w = SpeakWorker(Flaky, v, ["good one here.", "bad chunk here.", "good two here."], 0, 1.0)
    w.chunk_done.connect(done.append)
    w.skipped.connect(skipped.append)
    w.finished_all.connect(lambda: finished.append(True))
    w.run()
    assert done == [0, 1, 2]
    assert skipped == [[1]]
    assert finished == [True]
    assert w.engine.spoken == ["good one here.", "good two here."]


def test_worker_stops_between_sentences():
    import time

    v = Voice(id="x", name="x", language="en", engine="fake")

    class Slow(FakeEngine):
        def start(self, text, voice, speed):
            time.sleep(0.3)
            self.spoken.append(text)

    w = SpeakWorker(Slow, v, ["one two three. " * 40], 0, 1.0)
    import threading

    t = threading.Thread(target=w.run)
    t.start()
    time.sleep(0.5)
    t0 = time.time()
    w.request_stop()
    t.join(timeout=10)
    elapsed = time.time() - t0
    assert not t.is_alive()
    assert elapsed < 5.0
    assert len(w.engine.spoken) < 40


def test_worker_polymorphic_cancellation_aliases():
    """Verify that all worker classes expose both request_stop and cancel polymorphically."""
    from readgoblin.ui.workers import ExtractWorker, TranslateWorker, ExportAudioWorker

    v = Voice(id="x", name="x", language="en", engine="fake")
    speak_w = SpeakWorker(lambda: FakeEngine(), v, ["a"], 0, 1.0)
    assert hasattr(speak_w, "request_stop")
    assert hasattr(speak_w, "cancel")
    speak_w.cancel()
    assert speak_w._stop is True

    extract_w = ExtractWorker("fake.pdf")
    assert hasattr(extract_w, "request_stop")
    assert hasattr(extract_w, "cancel")
    extract_w.request_stop()
    assert extract_w.is_cancelled() is True

    translate_w = TranslateWorker("Hello")
    assert hasattr(translate_w, "request_stop")
    assert hasattr(translate_w, "cancel")
    translate_w.request_stop()
    assert translate_w._cancelled is True

    export_w = ExportAudioWorker(lambda: FakeEngine(), v, ["chunk"], "out.mp3", 1.0, 1.0)
    assert hasattr(export_w, "request_stop")
    assert hasattr(export_w, "cancel")
    export_w.cancel()
    assert export_w._stop is True

