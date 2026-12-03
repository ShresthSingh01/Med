from __future__ import annotations

import os
from pathlib import Path

from ml.data.splits import build_processed_dataset


_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    raw_dir = Path(os.getenv("RAW_DATA_DIR", str(_ROOT / "data" / "data" / "data")))
    processed_dir = Path(os.getenv("PROCESSED_DATA_DIR", str(_ROOT / "data" / "processed")))
    artifacts_dir = Path(os.getenv("ARTIFACTS_DIR", str(_ROOT / "artifacts")))

    audit, manifest = build_processed_dataset(raw_dir, processed_dir, artifacts_dir)
    print(f"Matched documents: {audit.matched_documents} (train={manifest.counts['train']}, dev={manifest.counts['dev']}, test={manifest.counts['test']})")
    print(f"Quarantined orphan .ann: {audit.orphan_ann_count}")
    print(f"Total entities (matched docs): {audit.total_entities} | discontinuous: {audit.discontinuous_entities}")
    print(f"Reconciled CRLF offsets: {audit.reconciled_crlf_entities} | unreconciled: {audit.unreconciled_offset_entities}")
    print(f"Overlap checks: {audit.overlap_checks}")


if __name__ == "__main__":
    main()
