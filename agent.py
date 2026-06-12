import os
import json
from fastapi import FastAPI, Request, Response
from agents.orchestrator import OrchestratorManager
from gateway.mcp_gateway import AgentCoreGateway
from memory.episode_builder import BedrockEpisodeMemory

app = FastAPI()

# Singletons initialization mirroring enterprise runtime boot strap
gateway_client = AgentCoreGateway()
memory_client = BedrockEpisodeMemory(memory_id=os.getenv("BEDROCK_AGENTCORE_MEMORY_ID", "default_id"))
manager = OrchestratorManager(gateway_client, memory_client)

@app.post("/invocations")
async def invoke_agent(request: Request):
    """Core AWS custom agent container endpoint pattern."""
    body = await request.json()
    
    # Extract contextual payloads
    mode = body.get("mode", "classify_only")
    ticket_id = body.get("ticket_id", "UNKNOWN-00")
    
    result = manager.run(mode=mode, ticket_id=ticket_id)
    return Response(content=json.dumps(result), media_type="application/json")

@app.get("/ping")
async def health_check():
    return {"status": "healthy"}
