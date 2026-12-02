"""
Sathya Assist - One-Command Knowledge Base Refresh Pipeline
Owner: Priya (Lead Data & Scrape Engineer)

Runs the full end-to-end refresh sequence:
1. scripts/download_official_docs.py  (fetch verified official HTML/PDFs)
2. scripts/clean_and_chunk.py         (clean, redact PII, chunk & update catalog)
3. src/pipeline/ingest.py             (rebuild ChromaDB vector store)
"""

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run_step(label: str, script_rel_path: str) -> None:
    script_path = PROJECT_ROOT / script_rel_path
    print(f"\n=== [{label}] Running {script_rel_path} ===")
    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT),
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Step '{label}' failed with exit code {result.returncode}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh Sathya Assist Knowledge Base end-to-end.")
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Skip downloading remote docs and run clean_and_chunk + ingest on local data/raw.",
    )
    args = parser.parse_args()

    if not args.skip_download:
        run_step("1/3 Download Official Docs", "scripts/download_official_docs.py")
    else:
        print("\n=== [1/3 Download Official Docs] Skipped (--skip-download) ===")

    run_step("2/3 Clean & Chunk", "scripts/clean_and_chunk.py")
    run_step("3/3 Vector Store Ingest", "src/pipeline/ingest.py")
    print("\n[OK] Knowledge base refresh complete.")


if __name__ == "__main__":
    main()
