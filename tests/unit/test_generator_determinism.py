from pathlib import Path

from fulfilliq.ingestion.generator import generate_synthetic_data


def test_generator_deterministic(tmp_path: Path) -> None:
    a = generate_synthetic_data(20261204, tmp_path / "a")
    b = generate_synthetic_data(20261204, tmp_path / "b")
    assert a.content_hashes == b.content_hashes
