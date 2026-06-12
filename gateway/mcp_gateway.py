"""
AgentCore Gateway — MCP Server Registry with Semantic Tool Search.

Supports three routing modes (per tool):
  1. MOCK    — DRY_RUN_MODE=True: all tools return fake data
  2. LAMBDA  — DRY_RUN_MODE=False + Lambda ARN configured: invoke via boto3
  3. LOCAL   — DRY_RUN_MODE=False + no ARN: call handler function directly

As Lambdas are deployed, add their ARNs to .env and the Gateway
automatically upgrades from local → remote invocation.
"""

import os
import json
from typing import Dict, Any, List


class AgentCoreGateway:
    """Simulates Model Context Protocol (MCP) Server Registry with Semantic Search capabilities."""

    def __init__(self):
        self.dry_run = os.getenv("DRY_RUN_MODE", "True").lower() in ("true", "1", "yes")

        # Tool → Lambda ARN mapping (read from env, fall back to placeholder)
        self.registry = {
            "jira_action": os.getenv(
                "LAMBDA_ARN_JIRA",
                "arn:aws:lambda:us-east-1:123456789012:function:jira-handler"
            ),
            "query_splunk_logs": os.getenv(
                "LAMBDA_ARN_SPLUNK",
                "arn:aws:lambda:us-east-1:123456789012:function:splunk-handler"
            ),
            "query_neptune_workflow": os.getenv(
                "LAMBDA_ARN_NEPTUNE",
                "arn:aws:lambda:us-east-1:123456789012:function:neptune-handler"
            ),
            "lookup_catalog_sku": os.getenv(
                "LAMBDA_ARN_CATALOG",
                "arn:aws:lambda:us-east-1:123456789012:function:catalog-handler"
            ),
        }

        # Local handler fallbacks (for tools not yet deployed)
        self._local_handlers: Dict[str, Any] = {}
        self._load_local_handlers()

        # boto3 Lambda client (lazy-loaded)
        self._lambda_client = None

        mode_label = "MOCK (dry-run)" if self.dry_run else "LIVE"
        print(f"  [Gateway] Initialized in {mode_label} mode")
        if not self.dry_run:
            for tool, arn in self.registry.items():
                is_real = "123456789012" not in arn
                route = f"-> Lambda ({arn.split(':')[-1]})" if is_real else "-> local handler"
                print(f"    {tool}: {route}")

    def _load_local_handlers(self):
        """Register local handler functions as fallbacks."""
        try:
            from lambdas.jira_handler.handler import lambda_handler as jira_handler
            self._local_handlers["jira_action"] = jira_handler
        except ImportError:
            pass
        # Future: add more as they are wired
        # from lambdas.splunk_handler.handler import lambda_handler as splunk_handler
        # self._local_handlers["query_splunk_logs"] = splunk_handler

    def _get_lambda_client(self):
        """Lazy-load boto3 Lambda client."""
        if self._lambda_client is None:
            import boto3
            region = os.getenv("AWS_REGION", "us-east-1")
            self._lambda_client = boto3.client("lambda", region_name=region)
        return self._lambda_client

    def _is_real_arn(self, tool_name: str) -> bool:
        """Check if the ARN is a real deployed Lambda (not the placeholder)."""
        arn = self.registry.get(tool_name, "")
        return arn and "123456789012" not in arn

    def _invoke_lambda(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Invoke a deployed Lambda function via boto3."""
        client = self._get_lambda_client()
        arn = self.registry[tool_name]

        print(f"  [Gateway Route] -> LAMBDA invoke {arn.split(':')[-1]} with params: {params}")

        response = client.invoke(
            FunctionName=arn,
            InvocationType="RequestResponse",
            Payload=json.dumps(params).encode("utf-8"),
        )

        # Read and parse response
        response_payload = response["Payload"].read().decode("utf-8")
        result = json.loads(response_payload)

        # Check for Lambda-level errors
        if "FunctionError" in response:
            print(f"  [Gateway Route] !! Lambda error: {result}")
            return {"status": "500", "error": f"Lambda error: {result}"}

        return result

    # ──────────────────────────────────────────────
    # Semantic Tool Search
    # ──────────────────────────────────────────────

    def semantic_tool_search(self, intent_description: str) -> List[str]:
        """Discovers tools by evaluating user matching intents."""
        normalized = intent_description.lower()
        if "log" in normalized or "error" in normalized or "splunk" in normalized:
            return ["query_splunk_logs"]
        if "ticket" in normalized or "jira" in normalized or "issue" in normalized:
            return ["jira_action"]
        if "playbook" in normalized or "workflow" in normalized or "graph" in normalized:
            return ["query_neptune_workflow"]
        if "product" in normalized or "sku" in normalized or "catalog" in normalized:
            return ["lookup_catalog_sku"]
        return list(self.registry.keys())

    # ──────────────────────────────────────────────
    # Tool Execution (main dispatch)
    # ──────────────────────────────────────────────

    def execute_tool(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Dispatches tool calls with this priority:
          1. DRY_RUN_MODE=True         → mock response
          2. Real Lambda ARN exists     → boto3 invoke (remote)
          3. Local handler registered   → call function directly
          4. None of the above          → mock response
        """
        # Mode 1: Mock
        if self.dry_run:
            print(f"  [Gateway Route] -> MOCK {tool_name} with params: {params}")
            return self._mock_response(tool_name, params)

        # Mode 2: Remote Lambda
        if self._is_real_arn(tool_name):
            return self._invoke_lambda(tool_name, params)

        # Mode 3: Local handler
        if tool_name in self._local_handlers:
            print(f"  [Gateway Route] -> LOCAL call to {tool_name} with params: {params}")
            return self._local_handlers[tool_name](params, None)

        # Mode 4: Fallback mock
        print(f"  [Gateway Route] -> MOCK (no handler) {tool_name} with params: {params}")
        return self._mock_response(tool_name, params)

    # ──────────────────────────────────────────────
    # Mock Responses
    # ──────────────────────────────────────────────

    def _mock_response(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Return mock data for tools that aren't wired yet."""
        if tool_name == "jira_action":
            if params.get("action") == "get_ticket":
                return {
                    "ticket_id": params.get("ticket_id"),
                    "summary": "Payment API failures",
                    "type": "Urgent_Bug",
                    "priority": "High",
                    "status": "Open",
                    "description": "Mock description",
                    "labels": ["mock"],
                    "url": "https://mock.atlassian.net/browse/MOCK-1",
                    "sku_id": "SKU-404",
                }
            return {"status": "success", "action": params.get("action")}

        elif tool_name == "query_neptune_workflow":
            return {"playbook_steps": ["verify_identity", "check_logs"]}

        elif tool_name == "query_splunk_logs":
            return {"logs": ["500 Internal Server Error at /checkout"]}

        elif tool_name == "lookup_catalog_sku":
            return {"sku_status": "ACTIVE", "tier": "Enterprise"}

        return {}
