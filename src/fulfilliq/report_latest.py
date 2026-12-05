"""Print path and scorecard for the latest offline evaluation report."""

from __future__ import annotations

from pathlib import Path

from fulfilliq.config import load_config


def main() -> None:
    cfg = load_config()
    root = Path(cfg["_root"])
    latest = root / "eval" / "reports" / "LATEST"
    if not latest.exists():
        raise SystemExit("No evaluation reports yet. Run: make eval-offline")
    rel = latest.read_text(encoding="utf-8").strip()
    report_dir = root / rel
    print(f"LATEST_REPORT={report_dir}")
    scorecard = report_dir / "scorecard.md"
    if scorecard.exists():
        print(scorecard.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
