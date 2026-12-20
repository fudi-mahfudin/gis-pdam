"""Acceptance: `just fetch-data` verifies the published checksum; the published checksum is
the one the generator produces (determinism)."""

import hashlib
from pathlib import Path

import pytest

from pdam_generator.areas import KARAWACI
from pdam_generator.fetch_data import ChecksumMismatchError, download


def test_a_download_matching_the_published_checksum_is_saved(tmp_path: Path) -> None:
    published = tmp_path / "published.gpkg"
    published.write_bytes(b"dataset")
    out = tmp_path / "out" / "karawaci.gpkg"
    download(published.as_uri(), hashlib.sha256(b"dataset").hexdigest(), out)
    assert out.read_bytes() == b"dataset"


def test_a_download_with_another_checksum_is_refused_and_not_saved(tmp_path: Path) -> None:
    published = tmp_path / "published.gpkg"
    published.write_bytes(b"tampered")
    out = tmp_path / "karawaci.gpkg"
    with pytest.raises(ChecksumMismatchError):
        download(published.as_uri(), hashlib.sha256(b"dataset").hexdigest(), out)
    assert not out.exists()


def test_karawaci_with_the_default_seed_is_the_published_dataset(karawaci_gpkg: Path) -> None:
    if not KARAWACI.dataset_sha256:
        pytest.skip("the Karawaci GeoPackage is not published yet (areas.py)")
    assert hashlib.sha256(karawaci_gpkg.read_bytes()).hexdigest() == KARAWACI.dataset_sha256
