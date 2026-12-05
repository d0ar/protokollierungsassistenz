import threading

import pytest

from conftest import wait_for
from model_holder import ModelHolder


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def setup():
    clock = Clock()
    events = []
    counter = {"n": 0}

    def loader():
        counter["n"] += 1
        events.append("load")
        return f"models-{counter['n']}"

    def unloader(models):
        events.append(f"unload {models}")

    return clock, events, lambda idle: ModelHolder(loader, unloader, idle, clock=clock)


def test_loads_on_first_use_and_reuses(setup):
    clock, events, make = setup
    holder = make(300)
    assert not holder.loaded
    loading = []
    with holder.use(on_load=lambda: loading.append(1)) as m:
        assert m == "models-1"
    with holder.use(on_load=lambda: loading.append(2)) as m:
        assert m == "models-1"
    assert events == ["load"] and loading == [1]


def test_frees_after_idle_time_and_reloads(setup):
    clock, events, make = setup
    holder = make(300)
    holder.load()
    clock.now += 299
    assert not holder.unload_if_idle()
    clock.now += 1
    assert holder.unload_if_idle()
    assert not holder.loaded and events == ["load", "unload models-1"]
    with holder.use() as m:
        assert m == "models-2"


def test_use_restarts_the_idle_timer(setup):
    clock, _, make = setup
    holder = make(300)
    holder.load()
    clock.now += 250
    with holder.use():
        pass
    clock.now += 250
    assert not holder.unload_if_idle()  # only 250 s since the last transcription


def test_never_freed_while_in_use(setup):
    clock, events, make = setup
    holder = make(300)
    with holder.use():
        clock.now += 10_000  # a long transcription
        assert not holder.unload_if_idle()
        holder.close()  # shutdown during a job leaves the models alone
    assert events == ["load"]


def test_zero_keeps_models_loaded(setup):
    clock, events, make = setup
    holder = make(0)
    holder.load()
    clock.now += 10**6
    assert not holder.unload_if_idle()
    holder.close()
    assert events == ["load", "unload models-1"]


def test_failed_load_is_retried(setup):
    clock, _, _ = setup
    attempts = []

    def loader():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("CUDA out of memory")
        return "ok"

    holder = ModelHolder(loader, lambda m: None, 300, clock=clock)
    with pytest.raises(RuntimeError):
        with holder.use():
            pass
    with holder.use() as m:
        assert m == "ok"


def test_background_thread_frees_models():
    freed = threading.Event()
    holder = ModelHolder(lambda: "m", lambda m: freed.set(), idle_seconds=1)
    holder.load()
    holder.start()
    try:
        assert wait_for(freed.is_set, timeout=5)
        assert not holder.loaded
    finally:
        holder.close()
