from pathlib import Path

import pytest

from cradlecut import Registry

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def reg():
    return Registry.default(plugins=False)
