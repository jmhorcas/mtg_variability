"""Shared fixtures for Phase 3 tests."""

from pathlib import Path

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader

TEMPLATE = Path(__file__).parents[2] / "uvl_models" / "templates" / "mtg_card.uvl"


@pytest.fixture
def template():
    return UVLReader(str(TEMPLATE)).transform()
