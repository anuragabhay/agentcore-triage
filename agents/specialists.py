import json
from typing import Dict, Any, List

class WorkflowPlanner:
    """Specialist that resolves how a ticket should be handled using Knowledge Graph data."""
    def __init__(self, gateway_client):
        self.gateway = gateway_client

    def plan(self, ticket_type: str, summary: str) -> List[str]:
        # Semantic search or direct query to find the playbook graph
        print(f"[WorkflowPlanner] Querying playbook steps for type: {ticket_type}")
        steps = self.gateway.execute_tool(
            tool_name="query_neptune_workflow",
            params={"ticket_type": ticket_type, "keyword": summary}
        )
        return steps.get("playbook_steps", ["verify_identity", "check_logs"])

class ToolInvoker:
    """Specialist responsible for parsing execution stages and routing payloads via Gateway."""
    def __init__(self, gateway_client):
        self.gateway = gateway_client

    def execute_step(self, step_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        print(f"[ToolInvoker] Executing step: {step_name}")
        if step_name == "verify_identity":
            return self.gateway.execute_tool("lookup_catalog_sku", {"sku_id": context.get("sku_id", "UNKNOWN")})
        elif step_name == "check_logs":
            return self.gateway.execute_tool("query_splunk_logs", {"query": f"error AND {context.get('ticket_id')}"})
        return {"status": "skipped", "reason": "unknown_step"}
