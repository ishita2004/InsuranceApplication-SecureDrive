"""Index (or publish) the adjuster copilot's approved documents from the repository root.

    python scripts/ingest_knowledge.py knowledge/                 # index the local folder
    python scripts/ingest_knowledge.py --publish knowledge/       # upload approved docs to the Blob container
    python scripts/ingest_knowledge.py --from-blob                # index from the Blob container

Same options as `python -m claim_service.rag.ingest`; reads `.env.local` like scripts/run_local.py and defaults the
index to data/local/knowledge.db (the file run_local.py uses).
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("shared", "services/claim-service"):
    sys.path.insert(0, str(ROOT / sub))

env_file = ROOT / ".env.local"
if env_file.is_file():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
os.environ.setdefault("KNOWLEDGE_DATABASE_URL", f"sqlite:///{(ROOT / 'data' / 'local' / 'knowledge.db').as_posix()}")
(ROOT / "data" / "local").mkdir(parents=True, exist_ok=True)

from claim_service.rag.ingest import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
