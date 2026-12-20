from pathlib import Path

import pytest

from afe_budget import ChainSpec

EXAMPLE_PATH = Path(__file__).resolve().parents[1] / "examples" / "rtd-frontend.json"


@pytest.fixture
def rtd_spec() -> ChainSpec:
    return ChainSpec.model_validate_json(EXAMPLE_PATH.read_text(encoding="utf-8"))
