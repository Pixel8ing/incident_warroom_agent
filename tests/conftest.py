"""Shared pytest fixtures for the incident war room agent test suite."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core.incident import IncidentManager
from core.storage import IncidentStorage, PostMortemStorage


@pytest.fixture
def tmp_data_dir(tmp_path: Path) -> Path:
    """Provide an isolated temp directory for file-backed storage tests."""
    data_dir = tmp_path / "incidents"
    yield data_dir
    shutil.rmtree(data_dir, ignore_errors=True)


@pytest.fixture
def storage(tmp_data_dir: Path) -> IncidentStorage:
    """An IncidentStorage instance backed by an isolated temp directory."""
    return IncidentStorage(data_dir=tmp_data_dir)


@pytest.fixture
def postmortem_storage(tmp_path: Path) -> PostMortemStorage:
    """A PostMortemStorage instance backed by an isolated temp directory."""
    return PostMortemStorage(output_dir=tmp_path / "postmortems")


@pytest.fixture
def incident_manager(storage: IncidentStorage) -> IncidentManager:
    """An IncidentManager wired to isolated test storage."""
    return IncidentManager(storage)
