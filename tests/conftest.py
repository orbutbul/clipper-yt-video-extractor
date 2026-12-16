import pytest

import server


@pytest.fixture(autouse=True)
def reset_clipper_state():
    with server.lock:
        server.busy = False
        server.jobs.clear()
    yield
    with server.lock:
        server.busy = False
        server.jobs.clear()
