import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from supabase import create_client
from app.core.config import get_settings
from app.services.embeddings import embed_document

POLICIES_DIR = ROOT_DIR / "sample_data" / "policies"


def parse_policy_file(file_path: Path) -> list[dict]:
    # utf-8-sig safely strips any Windows PowerShell UTF-8 BOM
    raw_text = file_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    raw_chunks = [chunk.strip() for chunk in raw_text.split("\n---\n") if chunk.strip()]

    parsed_chunks = []
    for raw_chunk in raw_chunks:
        lines = raw_chunk.splitlines()
        metadata = {}
        body_lines = []

        for line in lines:
            if line.startswith("OPERATOR:"):
                metadata["operator_name"] = line.split(":", 1)[1].strip()
            elif line.startswith("MODE:"):
                metadata["mode"] = line.split(":", 1)[1].strip().lower()
            elif line.startswith("CATEGORY:"):
                metadata["policy_category"] = line.split(":", 1)[1].strip().lower()
            else:
                body_lines.append(line)

        content = "\n".join(body_lines).strip()
        if not all(k in metadata for k in ("operator_name", "mode", "policy_category")) or not content:
            raise ValueError(f"Malformed policy chunk in {file_path.name}")

        parsed_chunks.append({
            "operator_name": metadata["operator_name"],
            "mode": metadata["mode"],
            "policy_category": metadata["policy_category"],
            "content": content,
        })

    return parsed_chunks


def seed_policies() -> None:
    settings = get_settings()
    sb = create_client(settings.supabase_url, settings.supabase_service_role_key)

    policy_files = sorted(POLICIES_DIR.glob("*.txt"))
    if not policy_files:
        raise FileNotFoundError(f"No .txt policy files found in {POLICIES_DIR}")

    all_chunks = []
    for path in policy_files:
        all_chunks.extend(parse_policy_file(path))

    print(f"Found {len(all_chunks)} policy chunks across {len(policy_files)} files.")

    # Idempotent reset: remove existing rows before inserting updated chunks
    sb.table("policy_chunks").delete().neq("id", "00000000-0000-0000-0000-000000000000").execute()

    rows_to_insert = []
    for idx, chunk in enumerate(all_chunks, start=1):
        embedding_input = f"{chunk['operator_name']} ({chunk['mode']} - {chunk['policy_category']}): {chunk['content']}"
        vector = embed_document(embedding_input)
        assert len(vector) == 768, f"Expected 768 dims, got {len(vector)}"

        rows_to_insert.append({
            "operator_name": chunk["operator_name"],
            "mode": chunk["mode"],
            "policy_category": chunk["policy_category"],
            "content": chunk["content"],
            "embedding": vector,
        })
        print(f" [{idx}/{len(all_chunks)}] Embedded: {chunk['operator_name']} | {chunk['policy_category']}")

    sb.table("policy_chunks").insert(rows_to_insert).execute()
    print(f"SUCCESS: Indexed {len(rows_to_insert)} grounded policy chunks into Supabase pgvector.")


if __name__ == "__main__":
    seed_policies()
