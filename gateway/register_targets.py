"""
register_targets.py — Registers Lambda functions as MCP tool targets with the AgentCore Gateway.

Usage:
    python -m gateway.register_targets

This script maps each tool name to its Lambda ARN (or HTTP endpoint) in the
AgentCore Gateway so the agent can discover and invoke them via MCP.

In production this would call the AgentCore Gateway Admin API.
For local development it prints the registration payloads for verification.
"""

import os
import json

try:
    import boto3
except ImportError:
    boto3 = None


# ──────────────────────────────────────────────
# Tool → Lambda mapping (update ARNs after deploy)
# ──────────────────────────────────────────────
TOOL_TARGETS = [
    {
        "tool_name": "jira_action",
        "description": "Read tickets, add comments, and transition status in Jira.",
        "lambda_arn": "arn:aws:lambda:us-east-1:123456789012:function:jira-handler",
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["get_ticket", "add_comment", "transition_status"]},
                "ticket_id": {"type": "string"},
                "payload": {"type": "string"},
            },
            "required": ["action", "ticket_id"],
        },
    },
    {
        "tool_name": "query_splunk_logs",
        "description": "Run saved searches or ad-hoc queries against Splunk log indexes.",
        "lambda_arn": "arn:aws:lambda:us-east-1:123456789012:function:splunk-handler",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "time_range": {"type": "string", "default": "-1h"},
            },
            "required": ["query"],
        },
    },
    {
        "tool_name": "query_neptune_workflow",
        "description": "Query the Neptune knowledge graph for playbook / workflow steps by ticket type.",
        "lambda_arn": "arn:aws:lambda:us-east-1:123456789012:function:neptune-handler",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_type": {"type": "string"},
                "keyword": {"type": "string"},
            },
            "required": ["ticket_type"],
        },
    },
    {
        "tool_name": "lookup_catalog_sku",
        "description": "Look up product or offer details by SKU ID from the catalog API.",
        "lambda_arn": "arn:aws:lambda:us-east-1:123456789012:function:catalog-handler",
        "input_schema": {
            "type": "object",
            "properties": {
                "sku_id": {"type": "string"},
            },
            "required": ["sku_id"],
        },
    },
]


def register_with_gateway(gateway_url: str | None = None, dry_run: bool = True):
    """
    Register each tool target with the AgentCore Gateway.

    In production, this POSTs to the Gateway's admin registration endpoint.
    In dry-run mode (default), it simply prints the payloads.
    """
    gateway_url = gateway_url or os.getenv("AGENTCORE_GATEWAY_URL", "http://localhost:8000")

    print(f"[register_targets] Gateway URL: {gateway_url}")
    print(f"[register_targets] Dry-run: {dry_run}")
    print(f"[register_targets] Registering {len(TOOL_TARGETS)} tool targets...\n")

    for target in TOOL_TARGETS:
        registration_payload = {
            "toolName": target["tool_name"],
            "description": target["description"],
            "targetArn": target["lambda_arn"],
            "inputSchema": target["input_schema"],
            "authType": "IAM_SIGV4",
        }

        if dry_run:
            print(f"  [DRY-RUN] Would register: {target['tool_name']}")
            print(f"            ARN: {target['lambda_arn']}")
            print(f"            Payload: {json.dumps(registration_payload, indent=6)}\n")
        else:
            # Production: POST to Gateway admin API
            # Example using requests (add to requirements.txt if needed):
            #   import requests
            #   resp = requests.post(
            #       f"{gateway_url}/admin/tools/register",
            #       json=registration_payload,
            #       headers={"Authorization": f"Bearer {os.getenv('GATEWAY_ADMIN_TOKEN', '')}"}
            #   )
            #   print(f"  Registered {target['tool_name']}: {resp.status_code}")
            print(f"  [LIVE] Registration for {target['tool_name']} — not yet implemented.")

    print("[register_targets] Done.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Register Lambda tools with AgentCore Gateway")
    parser.add_argument("--live", action="store_true", help="Actually register (default is dry-run)")
    args = parser.parse_args()

    register_with_gateway(dry_run=not args.live)
