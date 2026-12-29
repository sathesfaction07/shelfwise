"""Runs Shelfwise as an Amazon Bedrock AgentCore agent.

Try it on this computer (free, no AWS account):
  pip install -e ".[agentcore]"
  python agentcore/runtime.py
  curl http://localhost:8080/invocations -H "Content-Type: application/json" \\
    -d '{"product": "yoga mat"}'
"""
from bedrock_agentcore.runtime import BedrockAgentCoreApp

from product_intelligence.pipeline import BadSearchError, Search, collect

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload: dict) -> dict:
    try:
        search = Search.read(payload)
    except BadSearchError as exc:
        return {"error": str(exc), "complete": False}
    return collect(search)


if __name__ == "__main__":
    app.run()
