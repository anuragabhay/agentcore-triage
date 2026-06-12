# Agentic Ticket-Triage System

A production-grade **Manager-Specialist** agentic system that processes support tickets using Amazon Bedrock AgentCore Runtime, AgentCore Gateway (MCP), and isolated AWS Lambdas for I/O.

## Architecture

```
                        RUNTIME (local / ECR)                        AWS CLOUD
                    ┌──────────────────────────┐            ┌──────────────────────┐
                    │  OrchestratorManager      │            │                      │
                    │  ├─ WorkflowPlanner       │            │  Lambda: Jira     ✅ │──> Jira Cloud
                    │  └─ ToolInvoker           │   boto3    │  Lambda: Splunk   ⬜ │──> Splunk
                    │                           │──invoke──> │  Lambda: Neptune  ⬜ │──> Graph DB
                    │  AgentCoreGateway (MCP)    │            │  Lambda: Catalog  ⬜ │──> Product API
                    │  ├─ semantic tool search   │            │                      │
                    │  └─ 3-tier routing         │            │  Secrets Manager  ✅ │
                    │                           │            │  IAM Role         ✅ │
                    │  EpisodicMemory            │            │  AgentCore Memory ⬜ │
                    └──────────────────────────┘            └──────────────────────┘
```

## Repository Layout

```
/agentcore-triage
│   .env.example              # Environment variable template
│   .env                      # Local credentials (git-ignored)
│   .gitignore                # Keeps secrets + build artifacts out of git
│   agent.py                  # FastAPI Runtime entrypoint (/invocations)
│   Dockerfile                # Containerizes the Runtime
│   main.py                   # Local CLI executor (with argparse + dotenv)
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
│   │   mcp_gateway.py        # MCP Gateway — 3-tier routing (mock/lambda/local)
│   └── register_targets.py   # Maps MCP tools -> Lambda ARNs (with schemas)
│
├── lambdas/
│   ├── jira_handler/
│   │   ├── handler.py        # Real Jira Cloud REST API v3 handler
│   │   ├── package/          # Bundled deps for Lambda zip (git-ignored)
│   │   └── jira-lambda.zip   # Deployment package (git-ignored)
│   ├── splunk_handler/handler.py    # Mock — log queries
│   ├── neptune_handler/handler.py   # Mock — graph playbook lookup
│   └── catalog_handler/handler.py   # Mock — product SKU details
│
└── memory/
    │   __init__.py
    └── episode_builder.py    # Episodic memory (in-memory mock)
```

## Execution Modes

| Mode | Description |
|---|---|
| `classify_only` | Dry-run: fetches ticket, classifies type, returns immediately |
| `process_ticket` | Full pipeline: fetch -> plan -> execute steps -> write-back -> store episode |
| `process_all` | Batch: process all open tickets (future) |
| `query_episodes` | Search episodic memory for similar past runs (future) |

## Gateway Routing

The Gateway supports 3 tiers, selected automatically per tool:

| Priority | Condition | Behavior |
|---|---|---|
| 1. Mock | `DRY_RUN_MODE=True` | Returns fake data (safe, no API calls) |
| 2. Lambda | `DRY_RUN_MODE=False` + real ARN in env | Invokes deployed Lambda via `boto3` |
| 3. Local | `DRY_RUN_MODE=False` + no ARN | Calls handler function directly |

## Quick Start

### 1. Clone & Setup

```bash
git clone https://github.com/anuragabhay/agentcore-triage.git
cd agentcore-triage
cp .env.example .env
# Edit .env with your values
pip install -r requirements.txt
```

### 2. AWS Setup

```bash
aws configure  # Access Key, Secret Key, region: us-east-1
```

### 3. Run Locally

```bash
# Mock mode (safe, no external calls)
python main.py --mode classify_only --ticket-id KAN-1

# Live mode (calls real Jira via deployed Lambda)
# Set DRY_RUN_MODE=False in .env first
python main.py --mode classify_only --ticket-id KAN-4
python main.py --mode process_ticket --ticket-id KAN-4
```

### 4. Container Build & Test

```bash
docker build -t agentcore-triage-runtime .
docker run -p 8080:8080 --env-file .env agentcore-triage-runtime

curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"mode": "classify_only", "ticket_id": "KAN-4"}'
```

## Access Checklist

- [x] **AWS CLI** — configured via `aws configure` (us-east-1)
- [x] **AWS IAM User** — `agentcore-cli` with Lambda invoke permissions
- [x] **AWS IAM Role** — `agentcore-triage-lambda-role` (Lambda + Secrets Manager)
- [x] **AWS Secrets Manager** — `agentcore-triage/jira` (Jira creds)
- [x] **AWS Lambda** — `agentcore-triage-jira` (deployed, tested)
- [x] **Jira API Token** — created at id.atlassian.com
- [x] **Jira Base URL** — `https://anuragabhay11.atlassian.net`
- [ ] **AgentCore Gateway URL** — future (AWS managed service)
- [ ] **AgentCore Memory ID** — future (Bedrock AgentCore Memory)
- [ ] **AgentCore Runtime ARN** — future (ECR deployment)

## Build Progress

### Phase 1: Foundation ✅
- [x] Base repo with all modules
- [x] Mock Gateway with semantic tool search
- [x] Mock Lambdas (Jira, Splunk, Neptune, Catalog)
- [x] Orchestrator with Manager-Specialist pattern
- [x] Episodic memory stub
- [x] Dockerfile + FastAPI entrypoint

### Phase 2a: Real Jira Integration ✅
- [x] Jira Cloud REST API v3 handler (get_ticket, add_comment, transition_status)
- [x] Idempotent comment writes (full content comparison)
- [x] Deployed to AWS Lambda with Secrets Manager
- [x] Gateway routes Jira calls to Lambda via boto3
- [x] Tested: classify_only + process_ticket + idempotency

### Phase 2b: Playbook Engine ⬜
- [ ] Define playbooks as YAML/JSON (or Neptune graph)
- [ ] Deploy Neptune Lambda (or static playbook Lambda)
- [ ] Wire Gateway to route playbook queries

### Phase 2c-d: More Lambdas ⬜
- [ ] Splunk/log search Lambda
- [ ] Catalog/product API Lambda

### Phase 3: Episodic Memory ⬜
- [ ] Connect to Bedrock AgentCore Memory
- [ ] Store episodes after each run
- [ ] Search similar past tickets

### Phase 4: Container Deployment ⬜
- [ ] Push Runtime to ECR
- [ ] Deploy as AgentCore Runtime
- [ ] Test via main_interface.py

### Phase 5: LLM Orchestration ⬜
- [ ] Integrate Claude on Bedrock as reasoning engine
- [ ] Replace deterministic orchestrator with LLM-driven planning
- [ ] Strands Agents or LangChain integration

### Phase 6: Production Gateway ⬜
- [ ] Migrate from local Gateway class to AWS AgentCore Gateway
- [ ] Register all tools with managed MCP service

## Design Constraints

- **Runtime runs the agent**; Lambdas only do I/O (no LLM in Lambdas).
- **All external calls**: Runtime -> Gateway -> Lambda (not direct in production).
- **Idempotent Jira writes**; dry-run mode for classification only.
- **Memory != Playbook**: Memory = episodic history; Playbook = Neptune graph + Knowledge Base.
- **Credentials**: Never in .env for production; use Secrets Manager + IAM roles.
