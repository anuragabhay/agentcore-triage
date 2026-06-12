import json
from typing import Dict, Any
from agents.specialists import WorkflowPlanner, ToolInvoker

class OrchestratorManager:
    """The Manager Agent orchestrating the entire ticket processing lifecycle."""
    def __init__(self, gateway_client, memory_client):
        self.planner = WorkflowPlanner(gateway_client)
        self.invoker = ToolInvoker(gateway_client)
        self.memory = memory_client

    def run(self, mode: str, ticket_id: str) -> Dict[str, Any]:
        print(f"\n[Orchestrator] Starting triage run. Mode: {mode}, Ticket: {ticket_id}")
        
        # 1. Fetch Ticket Data via Gateway -> Lambda
        ticket_data = self.planner.gateway.execute_tool("jira_action", {"action": "get_ticket", "ticket_id": ticket_id})
        summary = ticket_data.get("summary", "")
        ticket_type = ticket_data.get("type", "Generic")

        if mode == "classify_only":
            return {"ticket_id": ticket_id, "classification": ticket_type, "status": "Dry run completed."}

        # 2. Check Episodic Memory for identical historical context
        past_episodes = self.memory.search_episodes(ticket_id, query_text=summary)
        print(f"[Orchestrator] Found {len(past_episodes)} matching historical context episodes.")

        if mode == "query_episodes":
            return {"ticket_id": ticket_id, "past_episodes": past_episodes, "status": "Search completed."}

        # 3. Formulate Action Playbook
        playbook = self.planner.plan(ticket_type, summary)
        print(f"[Orchestrator] Execution Plan Matrix: {playbook}")

        # 4. Process Steps Sequentially (I/O execution loop)
        findings = []
        context = {"ticket_id": ticket_id, "sku_id": ticket_data.get("sku_id", "SKU-99")}
        
        for step in playbook:
            result = self.invoker.execute_step(step, context)
            findings.append({step: result})

        # 5. Idempotent Write-back step
        comment_payload = f"Triage complete. Findings: {json.dumps(findings)}"
        self.planner.gateway.execute_tool(
            "jira_action", 
            {"action": "add_comment", "ticket_id": ticket_id, "payload": comment_payload}
        )

        # 6. Build and store Episode block
        description = ticket_data.get("description", "")
        self.memory.save_episode(ticket_id, summary, description, playbook, findings, outcome="RESOLVED")

        return {"ticket_id": ticket_id, "status": "PROCESSED", "steps_taken": playbook}
