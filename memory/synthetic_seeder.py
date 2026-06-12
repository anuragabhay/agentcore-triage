import os
import json

# We'll use try-except so it doesn't fail if chromadb isn't installed yet
try:
    import chromadb
except ImportError:
    print("Please wait for chromadb to finish installing before running this script.")
    exit(1)

# Realistic, terse "enterprise-style" messy tickets
SYNTHETIC_TICKETS = [
    {
        "ticket_id": "SYN-101",
        "query_text": "payment api timeout 502 checkout broken",
        "description": "Getting 502s from payment gateway since last deploy. See PR #405. Reverted but still broken.",
        "playbook_execution": ["verify_identity", "check_logs"],
        "metrics": [{"check_logs": {"logs": ["Timeout connecting to downstream provider"]}}],
        "final_state": "PROCESSED"
    },
    {
        "ticket_id": "SYN-102",
        "query_text": "db replication lag slow query dashboard stale",
        "description": "Replica lag spikes up to 400s. Users complaining about stale data on dashboard. Attached screenshots in Slack.",
        "playbook_execution": ["check_logs"],
        "metrics": [{"check_logs": {"logs": ["Long running query detected: SELECT * FROM transactions"]}}],
        "final_state": "PROCESSED"
    },
    {
        "ticket_id": "SYN-103",
        "query_text": "sku 404 not found catalog cache",
        "description": "SKU-99 is returning 404 on the storefront but exists in DB. Cache issue?",
        "playbook_execution": ["lookup_catalog_sku", "check_logs"],
        "metrics": [{"lookup_catalog_sku": {"sku_status": "ACTIVE", "tier": "Enterprise"}}],
        "final_state": "PROCESSED"
    },
    {
        "ticket_id": "SYN-104",
        "query_text": "user locked out password reset email failed",
        "description": "User cannot login. Password reset link says expired. Known issue with email service?",
        "playbook_execution": ["check_logs"],
        "metrics": [{"check_logs": {"logs": ["Email delivery failed: rate limit exceeded"]}}],
        "final_state": "PROCESSED"
    }
]

def seed_database():
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "chroma_db")
    print(f"Initializing ChromaDB at {db_path}...")
    client = chromadb.PersistentClient(path=db_path)
    
    # We use default embedding function (all-MiniLM-L6-v2)
    collection = client.get_or_create_collection(name="triage_episodes")
    
    print(f"Seeding {len(SYNTHETIC_TICKETS)} synthetic episodes into ChromaDB...")
    
    documents = []
    metadatas = []
    ids = []
    
    for t in SYNTHETIC_TICKETS:
        documents.append(t["query_text"])
        metadatas.append({
            "ticket_id": t["ticket_id"],
            "description": t["description"],
            "playbook_execution": json.dumps(t["playbook_execution"]),
            "metrics": json.dumps(t["metrics"]),
            "final_state": t["final_state"]
        })
        ids.append(t["ticket_id"])
        
    collection.upsert(
        documents=documents,
        metadatas=metadatas,
        ids=ids
    )
    
    print("Done! Knowledge Base seeded.")
    print(f"Total episodes in collection: {collection.count()}")

if __name__ == "__main__":
    seed_database()
