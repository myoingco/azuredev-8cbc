
# run_agent.py
# Requires:
#   pip install --pre azure-ai-projects>=2.0.0b1
#   pip install azure-identity
#
# Usage examples:
#   python run_agent.py --sector "NHS" --report-type "Expense" --document-uri "https://<blob-sas-or-file-uri>"
#   python run_agent.py --ping   (simple connectivity check)

import argparse
import json
import os
from typing import Any, Dict, Optional

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient


# ────────────────────────────────────────────────────────────────────────────────
# Configuration
# You can hardcode your endpoint here, or read from env (recommended)
#   export AIPROJECT_ENDPOINT="https://<your-resource>.services.ai.azure.com/api/projects/<project-name>"
#   export AIPROJECT_AGENT_NAME="FISComplianceAgent"
# ────────────────────────────────────────────────────────────────────────────────
AIPROJECT_ENDPOINT = os.getenv(
    "AIPROJECT_ENDPOINT",
    "https://d3aisconsriskuks02-resource.services.ai.azure.com/api/projects/d3aisconsriskuks02",
)
AGENT_NAME = os.getenv("AIPROJECT_AGENT_NAME", "FISComplianceAgent")


def build_inputs(sector: str, report_type: str, document_uri: str) -> Dict[str, Any]:
    """
    Structured inputs expected by your agent/tools.
    Keep key names aligned with what your agent expects in Foundry/Projects.
    """
    return {
        "sector": sector,
        "reportType": report_type,
        "documentUri": document_uri,
        # Optional hint mirroring guided-ui/app.py
        "retrievalHint": f"Sector: {sector}. Focus on {report_type} requirements/checklist.",
    }


def run_with_projects_api(
    endpoint: str,
    agent_name: str,
    sector: str,
    report_type: str,
    document_uri: str,
) -> str:
    """
    Calls your existing Azure AI Projects agent using the OpenAI-compatible client.
    Sends structured inputs via the first user message and via 'extra_body'.
    """
    # Create project client
    project_client = AIProjectClient(
        endpoint=endpoint,
        credential=DefaultAzureCredential(),
    )

    # Resolve the agent reference
    agent = project_client.agents.get(agent_name=agent_name)
    print(f"[projects] Retrieved agent: {agent.name}")

    # Build structured inputs payload
    inputs = build_inputs(sector, report_type, document_uri)

    # Use the OpenAI-compatible client from the project
    openai_client = project_client.get_openai_client()

    # You have two ways to pass inputs:
    # 1) As JSON in the first user message (safe, model-visible)
    # 2) In extra_body (provider/feature specific). We keep both to be explicit.
    user_content = (
        "Run a compliance assessment with the following parameters:\n"
        + json.dumps(inputs, indent=2)
    )

    # If the API supports attachments on messages, include it here. Otherwise,
    # most tenants accept passing the document URI in the inputs and the agent/tools fetch it.
    response = openai_client.responses.create(
        input=[{"role": "user", "content": user_content}],
        extra_body={
            "agent": {"name": agent.name, "type": "agent_reference"},
            # Some builds allow tool-specific inputs here; the first user message above is the
            # most compatible way to deliver structured inputs to the agent.
            "inputs": inputs,
            # If your Projects build supports explicit "attachments", uncomment and adapt:
            # "attachments": [{"uri": document_uri, "mimeType": "application/pdf"}],
        },
    )

    output_text = getattr(response, "output_text", "") or ""
    return output_text


def main():
    parser = argparse.ArgumentParser(description="Run FISComplianceAgent with structured inputs")
    parser.add_argument("--sector", type=str, help="NHS | Non-Healthcare")
    parser.add_argument("--report-type", type=str, help="Report type matching the selected sector")
    parser.add_argument("--document-uri", type=str, help="SAS URL, HTTPS URL, or file URI")
    parser.add_argument("--ping", action="store_true", help="Connectivity check only")

    args = parser.parse_args()

    if args.ping:
        # Simple ‘Hello’ run to confirm connectivity
        project_client = AIProjectClient(
            endpoint=AIPROJECT_ENDPOINT,
            credential=DefaultAzureCredential(),
        )
        agent = project_client.agents.get(agent_name=AGENT_NAME)
        print(f"[projects] Connected. Agent found: {agent.name}")
        openai_client = project_client.get_openai_client()
        resp = openai_client.responses.create(
            input=[{"role": "user", "content": "Tell me what you can help with."}],
            extra_body={"agent": {"name": agent.name, "type": "agent_reference"}},
        )
        print(resp.output_text)
        return

    # Guard against missing args
    missing = [k for k, v in {
        "sector": args.sector, "report_type": args.report_type, "document_uri": args.document_uri
    }.items() if not v]
    if missing:
        raise SystemExit(f"Missing required args: {', '.join(missing)}")

    text = run_with_projects_api(
        endpoint=AIPROJECT_ENDPOINT,
        agent_name=AGENT_NAME,
        sector=args.sector,
        report_type=args.report_type,
        document_uri=args.document_uri,
    )
    print("\n=== Agent Response ===\n")
    print(text)


if __name__ == "__main__":
    main()
