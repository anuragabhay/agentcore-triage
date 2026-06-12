"""
Jira Cloud REST API Handler (API v3)

Supports:
  - get_ticket:        GET  /rest/api/3/issue/{ticket_id}
  - add_comment:       POST /rest/api/3/issue/{ticket_id}/comment  (idempotent)
  - transition_status: POST /rest/api/3/issue/{ticket_id}/transitions

Auth: Basic Auth using email + API token (Jira Cloud standard).
      Reads from env vars or AWS Secrets Manager (Lambda deploy).
"""

import os
import json
import base64
import logging

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

try:
    import requests
except ImportError:
    requests = None
    logger.warning("requests library not available — falling back to mock mode")

# ──────────────────────────────────────────────
# Credential loading
# ──────────────────────────────────────────────

_cached_creds = None


def _get_credentials() -> dict:
    """
    Load Jira credentials from environment or Secrets Manager.
    Returns dict with keys: base_url, email, api_token
    """
    global _cached_creds
    if _cached_creds:
        return _cached_creds

    # Try env vars first (local dev)
    base_url = os.getenv("JIRA_BASE_URL", "")
    email = os.getenv("JIRA_EMAIL", "")
    api_token = os.getenv("JIRA_API_TOKEN", "")

    # If env vars are empty, try Secrets Manager (Lambda deploy)
    if not all([base_url, email, api_token]):
        try:
            import boto3
            secret_name = os.getenv("JIRA_SECRET_NAME", "agentcore-triage/jira")
            region = os.getenv("AWS_REGION", "us-east-1")
            client = boto3.client("secretsmanager", region_name=region)
            response = client.get_secret_value(SecretId=secret_name)
            secret = json.loads(response["SecretString"])
            base_url = secret.get("JIRA_BASE_URL", base_url)
            email = secret.get("JIRA_EMAIL", email)
            api_token = secret.get("JIRA_API_TOKEN", api_token)
            logger.info("Loaded Jira credentials from Secrets Manager")
        except Exception as e:
            logger.warning(f"Could not load from Secrets Manager: {e}")

    _cached_creds = {
        "base_url": base_url.rstrip("/"),
        "email": email,
        "api_token": api_token,
    }
    return _cached_creds


def _build_auth_header(creds: dict) -> dict:
    """Build Basic Auth header for Jira Cloud (email:api_token)."""
    token = base64.b64encode(f"{creds['email']}:{creds['api_token']}".encode()).decode()
    return {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _is_configured(creds: dict) -> bool:
    return all([creds.get("base_url"), creds.get("email"), creds.get("api_token")])


# ──────────────────────────────────────────────
# Actions
# ──────────────────────────────────────────────

IDEMPOTENCY_MARKER = "[AgentCore Triage]"


def _get_ticket(creds: dict, ticket_id: str) -> dict:
    """Fetch a Jira issue by ID. Returns normalized ticket data."""
    url = f"{creds['base_url']}/rest/api/3/issue/{ticket_id}"
    headers = _build_auth_header(creds)

    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    fields = data.get("fields", {})

    # Extract plain-text summary
    summary = fields.get("summary", "")

    # Extract issue type name
    issue_type = fields.get("issuetype", {}).get("name", "Generic")

    # Extract priority
    priority = fields.get("priority", {}).get("name", "Medium")

    # Extract status
    status = fields.get("status", {}).get("name", "Unknown")

    # Extract description (ADF → plain text, first paragraph)
    description_adf = fields.get("description") or {}
    description_text = ""
    if isinstance(description_adf, dict):
        for block in description_adf.get("content", []):
            for inline in block.get("content", []):
                if inline.get("type") == "text":
                    description_text += inline.get("text", "")
            description_text += "\n"
    description_text = description_text.strip()

    # Extract labels
    labels = fields.get("labels", [])

    return {
        "ticket_id": data.get("key", ticket_id),
        "summary": summary,
        "type": issue_type,
        "priority": priority,
        "status": status,
        "description": description_text[:500],  # truncate for context window
        "labels": labels,
        "url": f"{creds['base_url']}/browse/{data.get('key', ticket_id)}",
    }


def _add_comment(creds: dict, ticket_id: str, payload: str) -> dict:
    """
    Add a comment to a Jira issue. Idempotent — checks for existing
    comment with the EXACT SAME content before posting to prevent duplicates.
    Different findings = new comment. Same findings = skip.
    """
    headers = _build_auth_header(creds)
    full_comment_text = f"{IDEMPOTENCY_MARKER} {payload}"

    # 1. Check for existing comment with identical content (idempotency)
    comments_url = f"{creds['base_url']}/rest/api/3/issue/{ticket_id}/comment"
    resp = requests.get(comments_url, headers=headers, timeout=15)
    resp.raise_for_status()
    existing_comments = resp.json().get("comments", [])

    for comment in existing_comments:
        body = comment.get("body", {})
        # Extract all text from ADF tree and join it
        comment_text = ""
        for block in body.get("content", []):
            for inline in block.get("content", []):
                if inline.get("type") == "text":
                    comment_text += inline.get("text", "")
        # Compare full content, not just the marker
        if comment_text.strip() == full_comment_text.strip():
            logger.info(f"Idempotent skip: identical triage comment already exists on {ticket_id}")
            return {
                "status": "200",
                "message": "Comment already exists (idempotent skip)",
                "comment_id": comment.get("id"),
            }

    # 2. Post new comment in Atlassian Document Format (ADF)
    comment_body = {
        "body": {
            "version": 1,
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": full_comment_text}
                    ],
                }
            ],
        }
    }

    resp = requests.post(comments_url, headers=headers, json=comment_body, timeout=15)
    resp.raise_for_status()
    result = resp.json()

    return {
        "status": "201",
        "message": "Comment added successfully",
        "comment_id": result.get("id"),
    }


def _transition_status(creds: dict, ticket_id: str, target_status: str) -> dict:
    """
    Transition a Jira issue to a new status.
    First fetches available transitions, then applies the matching one.
    """
    headers = _build_auth_header(creds)
    transitions_url = f"{creds['base_url']}/rest/api/3/issue/{ticket_id}/transitions"

    # 1. Get available transitions
    resp = requests.get(transitions_url, headers=headers, timeout=15)
    resp.raise_for_status()
    transitions = resp.json().get("transitions", [])

    # 2. Find matching transition (case-insensitive)
    target_lower = target_status.lower()
    matched = None
    for t in transitions:
        if t.get("name", "").lower() == target_lower:
            matched = t
            break

    if not matched:
        available = [t.get("name") for t in transitions]
        return {
            "status": "404",
            "error": f"Transition '{target_status}' not found. Available: {available}",
        }

    # 3. Execute transition
    resp = requests.post(
        transitions_url,
        headers=headers,
        json={"transition": {"id": matched["id"]}},
        timeout=15,
    )
    resp.raise_for_status()

    return {
        "status": "200",
        "message": f"Transitioned {ticket_id} to '{matched['name']}'",
        "transition_id": matched["id"],
    }


# ──────────────────────────────────────────────
# Mock fallback (when creds not configured)
# ──────────────────────────────────────────────

def _mock_handler(action: str, ticket_id: str, **kwargs) -> dict:
    """Return mock data when real Jira creds aren't available."""
    logger.info(f"[MOCK] Jira {action} for {ticket_id}")
    if action == "get_ticket":
        return {
            "ticket_id": ticket_id,
            "summary": "Database connectivity dropping context",
            "type": "Infrastructure_Error",
            "priority": "High",
            "status": "Open",
            "description": "Mock ticket description",
            "labels": ["mock"],
            "url": f"https://mock.atlassian.net/browse/{ticket_id}",
        }
    elif action == "add_comment":
        return {"status": "201", "message": "Mock comment added."}
    elif action == "transition_status":
        return {"status": "200", "message": "Mock transition done."}
    return {"status": "400", "error": "Invalid action"}


# ──────────────────────────────────────────────
# Lambda entrypoint
# ──────────────────────────────────────────────

def lambda_handler(event, context=None):
    """
    Stateless entrypoint for Jira operations.

    Event schema:
        action:        "get_ticket" | "add_comment" | "transition_status"
        ticket_id:     str (e.g. "KAN-1")
        payload:       str (comment text, for add_comment)
        target_status: str (for transition_status)
    """
    action = event.get("action")
    ticket_id = event.get("ticket_id")

    if not action or not ticket_id:
        return {"status": "400", "error": "Missing required fields: action, ticket_id"}

    # Load credentials
    creds = _get_credentials()

    # Fall back to mock if not configured
    if not _is_configured(creds) or requests is None:
        return _mock_handler(action, ticket_id, **event)

    try:
        if action == "get_ticket":
            return _get_ticket(creds, ticket_id)
        elif action == "add_comment":
            payload = event.get("payload", "No details provided.")
            return _add_comment(creds, ticket_id, payload)
        elif action == "transition_status":
            target_status = event.get("target_status", "Done")
            return _transition_status(creds, ticket_id, target_status)
        else:
            return {"status": "400", "error": f"Unknown action: {action}"}

    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if e.response else 500
        body = ""
        try:
            body = e.response.text[:300]
        except Exception:
            pass
        logger.error(f"Jira API error ({status_code}): {body}")
        return {"status": str(status_code), "error": f"Jira API error: {body}"}

    except Exception as e:
        logger.error(f"Unexpected error in jira_handler: {e}")
        return {"status": "500", "error": str(e)}
