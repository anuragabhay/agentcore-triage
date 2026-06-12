"""
Cloud caller — invokes the deployed AgentCore Runtime via the bedrock-agentcore SDK.

Usage:
    python main_interface.py --mode process_ticket --ticket-id JIRA-101

Requires:
    - AWS credentials configured (profile or env vars)
    - AGENTCORE_RUNTIME_ARN set in .env or environment
"""

import os
import json
import argparse

try:
    import boto3
except ImportError:
    boto3 = None
    print("[WARNING] boto3 not installed. Install via: pip install boto3")


def invoke_agent_runtime(mode: str = "classify_only", ticket_id: str = "JIRA-101") -> dict:
    """
    Calls the deployed AgentCore Runtime container's /invocations endpoint
    through the bedrock-agentcore:InvokeAgentRuntime API.
    """
    region = os.getenv("AWS_REGION", "us-east-1")
    runtime_arn = os.getenv("AGENTCORE_RUNTIME_ARN", "")

    if not runtime_arn:
        print("[ERROR] AGENTCORE_RUNTIME_ARN is not set. "
              "Deploy your container to ECR + AgentCore Runtime first, then set the ARN.")
        return {"error": "AGENTCORE_RUNTIME_ARN not configured"}

    if boto3 is None:
        return {"error": "boto3 is not installed"}

    # Create the bedrock-agentcore client
    # NOTE: The actual service name may differ; update once the SDK is GA.
    client = boto3.client("bedrock-agentcore", region_name=region)

    payload = json.dumps({
        "mode": mode,
        "ticket_id": ticket_id,
    })

    print(f"[main_interface] Invoking AgentCore Runtime")
    print(f"  ARN:       {runtime_arn}")
    print(f"  Mode:      {mode}")
    print(f"  Ticket ID: {ticket_id}")

    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=runtime_arn,
            contentType="application/json",
            accept="application/json",
            body=payload.encode("utf-8"),
        )
        result_body = json.loads(response["body"].read().decode("utf-8"))
        print(f"[main_interface] Response: {json.dumps(result_body, indent=2)}")
        return result_body

    except client.exceptions.ClientError as e:
        print(f"[main_interface] AWS ClientError: {e}")
        return {"error": str(e)}
    except Exception as e:
        print(f"[main_interface] Unexpected error: {e}")
        return {"error": str(e)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Invoke deployed AgentCore Runtime")
    parser.add_argument("--mode", default="classify_only",
                        choices=["classify_only", "process_ticket", "process_all", "query_episodes"],
                        help="Agent execution mode")
    parser.add_argument("--ticket-id", default="JIRA-101",
                        help="Jira ticket ID to process")
    args = parser.parse_args()

    invoke_agent_runtime(mode=args.mode, ticket_id=args.ticket_id)
