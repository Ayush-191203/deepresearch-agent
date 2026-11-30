import os
import tempfile

import pytest

os.environ.setdefault("LLM_API_KEY", "test-key")
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="dra-test-")

from app.llm import set_llm  # noqa: E402
from app.tools.web import set_tools  # noqa: E402

from .fakes import FakeLLM, FakeTools  # noqa: E402


@pytest.fixture
def fake_llm():
    llm = FakeLLM()
    set_llm(llm)
    yield llm
    set_llm(None)


@pytest.fixture
def fake_tools():
    t = FakeTools()
    set_tools(t)
    yield t
    set_tools(None)
