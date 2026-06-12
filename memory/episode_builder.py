import os
import json
from typing import List, Dict, Any

class BedrockEpisodeMemory:
    """Manages long-term episodic memory using ChromaDB for vector similarity search."""
    def __init__(self, memory_id: str):
        self.memory_id = memory_id
        
        # Initialize ChromaDB persistent client
        db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "chroma_db")
        try:
            import chromadb
            self.client = chromadb.PersistentClient(path=db_path)
            self.collection = self.client.get_or_create_collection(name="triage_episodes")
            self.enabled = True
        except ImportError:
            print("[Memory Engine] Warning: chromadb not installed. Memory will be disabled.")
            self.enabled = False

    def search_episodes(self, ticket_id: str, query_text: str) -> List[Dict[str, Any]]:
        """Search for past episodes with similar query_text."""
        if not self.enabled or not query_text:
            return []
            
        try:
            results = self.collection.query(
                query_texts=[query_text],
                n_results=3  # Get top 3 most similar
            )
            
            episodes = []
            if results and results.get("metadatas") and len(results["metadatas"]) > 0:
                # results["metadatas"] is a list of lists of dicts
                for meta in results["metadatas"][0]:
                    if not meta:
                        continue
                    # Exclude the exact same ticket if we are querying it
                    if meta.get("ticket_id") == ticket_id:
                        continue
                        
                    episodes.append({
                        "ticket_id": meta.get("ticket_id"),
                        "description": meta.get("description"),
                        "playbook_execution": json.loads(meta.get("playbook_execution", "[]")),
                        "metrics": json.loads(meta.get("metrics", "[]")),
                        "final_state": meta.get("final_state")
                    })
            return episodes
        except Exception as e:
            print(f"[Memory Engine] Search error: {e}")
            return []

    def save_episode(self, ticket_id: str, query_text: str, description: str, steps: List[str], outcomes: List[Dict[str, Any]], outcome: str):
        """Save a new episode to the vector database."""
        if not self.enabled:
            return
            
        try:
            self.collection.upsert(
                documents=[query_text],
                metadatas=[{
                    "ticket_id": ticket_id,
                    "description": str(description)[:500],  # truncate if too long
                    "playbook_execution": json.dumps(steps),
                    "metrics": json.dumps(outcomes),
                    "final_state": outcome
                }],
                ids=[ticket_id]
            )
            print(f"[Memory Engine] Episode committed securely to vector DB for ID: {ticket_id}")
        except Exception as e:
            print(f"[Memory Engine] Save error: {e}")
