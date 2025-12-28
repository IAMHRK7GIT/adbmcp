from mcp.server.fastmcp import FastMCP
import httpx
import os
from dotenv import load_dotenv
from typing import Dict, Any

# ------------------------------------------------------------------
# Load environment variables
# ------------------------------------------------------------------

load_dotenv()

# ------------------------------------------------------------------
# MCP Server
# ------------------------------------------------------------------

mcp = FastMCP(
    name="aep-ingestion-diagnostics-mcp"
)

# ------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------

AEP_BASE_URL = os.getenv("AEP_BASE_URL", "https://platform.adobe.io")

HEADERS = {
    "Accept": "application/json",
    "Authorization": f"Bearer {os.getenv('AEP_ACCESS_TOKEN')}",
    "x-api-key": os.getenv("AEP_API_KEY"),
    "x-gw-ims-org-id": os.getenv("AEP_IMS_ORG_ID"),
    "x-sandbox-name": os.getenv("AEP_SANDBOX"),
    "User-Agent": "AEP-Ingestion-Diagnostics-MCP/1.0"
}

TIMEOUT = 30

# ------------------------------------------------------------------
# Tool 1: Get failed files for a batch
# ------------------------------------------------------------------

@mcp.tool()
def get_failed_batch_files(batch_id: str) -> Dict[str, Any]:
    """
    Fetch the list of failed files for a given Adobe AEP ingestion batch ID.
    """

    url = f"{AEP_BASE_URL}/data/foundation/export/batches/{batch_id}/failed"

    try:
        with httpx.Client(headers=HEADERS, timeout=TIMEOUT) as client:
            response = client.get(url)
            response.raise_for_status()

            payload = response.json()

            failed_files = [
                {
                    "file_name": item.get("name"),
                    "file_size_bytes": item.get("length"),
                    "download_url": item.get("_links", {})
                                       .get("self", {})
                                       .get("href")
                }
                for item in payload.get("data", [])
            ]

            return {
                "batch_id": batch_id,
                "failed_file_count": len(failed_files),
                "failed_files": failed_files
            }

    except httpx.HTTPStatusError as e:
        return {
            "error": "AEP API returned an error",
            "status_code": e.response.status_code,
            "response": e.response.text
        }

    except Exception as e:
        return {
            "error": "Unexpected error while fetching failed batch files",
            "details": str(e)
        }

# ------------------------------------------------------------------
# Tool 2: Download failed events (NDJSON)
# ------------------------------------------------------------------

@mcp.tool()
def get_failed_events(
    batch_id: str,
    file_path: str
) -> Dict[str, Any]:
    """
    Download and return failed event records for a given batch and file path.
    """

    url = (
        f"{AEP_BASE_URL}/data/foundation/export/batches/"
        f"{batch_id}/failed"
    )

    params = {
        "path": file_path
    }

    try:
        with httpx.Client(headers=HEADERS, timeout=TIMEOUT) as client:
            response = client.get(url, params=params)
            response.raise_for_status()

            # NDJSON → one JSON object per line
            events = []
            for line in response.text.splitlines():
                if line.strip():
                    try:
                        events.append(httpx.loads(line))
                    except Exception:
                        events.append({"raw_line": line})

            return {
                "batch_id": batch_id,
                "file_path": file_path,
                "failed_event_count": len(events),
                "failed_events": events
            }

    except httpx.HTTPStatusError as e:
        return {
            "error": "AEP API returned an error",
            "status_code": e.response.status_code,
            "response": e.response.text
        }

    except Exception as e:
        return {
            "error": "Unexpected error while fetching failed events",
            "details": str(e)
        }

# ------------------------------------------------------------------
# Run MCP server
# ------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
