# Agentic Ticket-Triage System

A production-grade **Manager-Specialist** agentic system that processes support tickets using Amazon Bedrock AgentCore Runtime, AgentCore Gateway (MCP), and isolated AWS Lambdas for I/O.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   AgentCore Runtime                      │
│  ┌──────────────────────────────────────────────────┐   │
│  │           OrchestratorManager (Manager)           │   │
│  │  ┌────────────────┐  ┌───────────────────────┐   │   │
│  │  │ WorkflowPlanner│  │    ToolInvoker         │   │   │
│  │  │  (Specialist)  │  │   (Specialist)         │   │   │
│  │  └────────────────┘  └───────────────────────┘   │   │
│  └──────────────────────────────────────────────────┘   │
│                         │                                │
│              AgentCore Gateway (MCP)                     │
│          semantic tool search + routing                  │
└─────────────┬──────────┬──────────┬──────────┬──────────┘
              │          │          │          │
         ┌────┴───┐ ┌───┴────┐ ┌──┴─────┐ ┌──┴──────┐
         │  Jira  │ │ Splunk │ │Neptune │ │ Catalog │
         │ Lambda │ │ Lambda │ │ Lambda │ │ Lambda  │
         └────────┘ └────────┘ └────────┘ └─────────┘
```

## Repository Layout

```
/agentcore-triage
│   .env.example              # Environment variable template
│   agent.py                  # FastAPI Runtime entrypoint (/invocations)
│   Dockerfile                # Containerizes the Runtime
│   main.py                   # Local CLI executor
│   main_interface.py         # Cloud caller via bedrock-agentcore SDK
│   requirements.txt          # Python dependencies
│   README.md                 # This file
│
├── agents/
│   │   __init__.py
│   │   orchestrator.py       # Manager Agent (lifecycle orchestrator)
│   └── specialists.py        # WorkflowPlanner + ToolInvoker
│
├── gateway/
│   │   __init__.py
│   │   mcp_gateway.py        # Mock MCP Gateway w/ semantic tool search
│   └── register_targets.py   # Maps MCP tools → Lambda ARNs
│
├── lambdas/
│   ├── jira_handler/handler.py
│   ├── splunk_handler/handler.py
│   ├── neptune_handler/handler.py
│   └── catalog_handler/handler.py
│
└── memory/
    │   __init__.py
    └── episode_builder.py    # Episodic memory (save/search past runs)
```

## Execution Modes

| Mode | Description |
|---|---|
| `classify_only` | Dry-run: fetches ticket, classifies type, returns immediately |
| `process_ticket` | Full pipeline: fetch → plan → execute steps → write-back → store episode |
| `process_all` | Batch: process all open tickets (future) |
| `query_episodes` | Search episodic memory for similar past runs (future) |

## Access Checklist

Before running, ensure you have:

- [ ] **AWS Profile** — configured via `aws configure` or env vars (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`)
- [ ] **AWS Region** — set `AWS_REGION` (default: `us-east-1`)
- [ ] **Jira Token** — `JIRA_PERSONAL_ACCESS_TOKEN` (PAT from your Jira instance)
- [ ] **AgentCore Gateway URL** — `AGENTCORE_GATEWAY_URL` (from Gateway deployment)
- [ ] **AgentCore Memory ID** — `BEDROCK_AGENTCORE_MEMORY_ID` (from Memory provisioning)
- [ ] **AgentCore Runtime ARN** — `AGENTCORE_RUNTIME_ARN` (for `main_interface.py` cloud calls)
- [ ] **DRY_RUN_MODE** — set to `True` for classification-only, `False` for full processing

## Quick Start

### 1. Clone & Setup

```bash
cd agentcore-triage
cp .env.example .env
# Edit .env with your real values (or keep mocks for local testing)
pip install -r requirements.txt
```

### 2. Local Verification

```bash
python main.py
```

Expected output:
- **Strategy 1** (`classify_only`): Fetches ticket, returns classification without writing back.
- **Strategy 2** (`process_ticket`): Full loop — plan, execute, comment, store episode.

### 3. Container Build & Test

```bash
# Build
docker build -t agentcore-triage-runtime .

# Run locally
docker run -p 8080:8080 --env-file .env agentcore-triage-runtime

# Test endpoint
curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"mode": "classify_only", "ticket_id": "JIRA-101"}'

curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"mode": "process_ticket", "ticket_id": "JIRA-777"}'
```

### 4. Register Tools with Gateway

```bash
# Dry-run (prints payloads)
python -m gateway.register_targets

# Live registration (once Gateway is deployed)
python -m gateway.register_targets --live
```

### 5. Deploy to AWS

1. **Deploy Lambdas** — zip each `lambdas/*/handler.py`, upload to AWS Lambda with basic execution roles.
2. **Register with Gateway** — run `register_targets.py --live` to bind tool names to Lambda ARNs.
3. **Push to ECR** — create a private ECR repo, tag and push your Docker image.
4. **Create AgentCore Runtime** — point it at your ECR image.
5. **Invoke from Cloud** — use `main_interface.py`:
   ```bash
   python main_interface.py --mode process_ticket --ticket-id JIRA-101
   ```

## Incremental Build Order

As specified, build and test in this order:

1. ✅ **Mock Gateway** — `mcp_gateway.py` with in-memory routing
2. ⬜ **Wire Jira Lambda** — connect `jira_handler` to real Jira API
3. ⬜ **Add Planner** — wire `neptune_handler` to real Neptune graph
4. ⬜ **Add Memory** — connect `episode_builder.py` to Bedrock AgentCore Memory
5. ⬜ **Add Splunk + Catalog** — wire remaining Lambdas
6. ⬜ **Full deployment** — ECR → Runtime → Gateway → end-to-end test

## Design Constraints

- **Runtime runs the agent**; Lambdas only do I/O (no LLM in Lambdas).
- **All external calls**: Runtime → Gateway → Lambda (not direct from laptop in prod).
- **Idempotent Jira writes**; dry-run mode for classification only.
- **Memory ≠ Playbook**: Memory = episodic history; Playbook = Neptune graph + Knowledge Base.
