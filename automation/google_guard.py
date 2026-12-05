#!/usr/bin/env python3
"""Claude Code PreToolUse hook for the Google connectors (matcher: mcp__.*Google.*).

Enforces the per-document permissions in external/documents.json:
  * reads of a document registered with access "none" are denied; other reads are allowed
  * writes to unregistered documents, or to documents without access "read-write", are denied
  * sheets: value writes and clears must fall inside the document's write_ranges; formulas, appends,
    structural edits (rows, tabs, formatting, copies) are denied
  * docs: with edit_mode "suggest" (the default), edits must be sent as suggestions
  * Drive changes (rename, move, share, trash) to registered documents are denied
  * creating or copying a file asks the user first
Prints a decision as JSON on stdout; prints nothing to allow.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import external_docs as X  # noqa: E402

READ_TOOLS = {
    "get_values", "get_spreadsheet", "read_doc", "read_file_content", "download_file_content",
    "get_file_metadata", "search_files", "list_recent_files", "list_file_revisions", "get_file_permissions",
    "list_shared_drives", "get_shared_drive_metadata", "query", "export",
}
SHEET_VALUE_WRITES = {"update_values", "batch_clear_values"}
ASK_TOOLS = {"create_file", "copy_file", "request_access"}


def decision(kind: str, reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind, "permissionDecisionReason": reason}}


def target_id(tool: str, data: dict) -> str | None:
    if tool == "copy_sheet_to_another_spreadsheet":
        return data.get("destinationSpreadsheetId")
    for key in ("spreadsheetId", "documentId", "fileId"):
        if data.get(key):
            return data[key]
    return None


def decide(payload: dict, root: Path) -> dict | None:
    name = payload.get("tool_name", "")
    if not name.startswith("mcp__") or "google" not in name.lower():
        return None
    tool = name.rsplit("__", 1)[-1]
    data = payload.get("tool_input") or {}
    try:
        docs = X.load_registry(root)
    except (json.JSONDecodeError, OSError) as exc:
        return decision("deny", f"external/documents.json is unreadable ({exc}); fix it before using Google documents.")
    file_id = target_id(tool, data)
    doc = next((d for d in docs if file_id and d.get("file_id") == file_id), None)
    label = f"{doc['id']} ({doc.get('title', '')})" if doc else f"document {file_id}"

    if tool in READ_TOOLS:
        if doc and doc.get("access") == "none":
            return decision("deny", f"{label} has access 'none' in external/documents.json.")
        return None
    if tool in ASK_TOOLS:
        return decision("ask", f"{tool} creates or requests a Google file outside the registered list. Allow it?")
    if not doc:
        return decision("deny", f"{label} is not in external/documents.json, so the project may not change it. "
                                "Ask the author to register it with access read-write.")
    if doc.get("access") != "read-write":
        return decision("deny", f"{label} is '{doc.get('access')}' in external/documents.json; the project may not change it.")

    if doc.get("kind") == "sheet":
        if tool in SHEET_VALUE_WRITES:
            ranges = [data.get("range")] if tool == "update_values" else list(data.get("ranges") or [])
            allowed = doc.get("write_ranges", [])
            bad = [r for r in ranges if not r or not X.range_allowed(r, allowed)]
            if bad or not ranges:
                return decision("deny", f"{label}: {', '.join(map(str, bad)) or 'no range'} is outside the writable cells "
                                        f"({', '.join(allowed) or 'none'}). Stats and formulas are never written; "
                                        "add the entry to the right field and let the sheet's formulas update.")
            for row in data.get("values") or []:
                for cell in row or []:
                    if isinstance(cell, str) and cell.startswith("="):
                        return decision("deny", f"{label}: writing formulas is not allowed.")
            return None
        return decision("deny", f"{label}: {tool} is not allowed. The project only writes values into the registered cells "
                                "(no formulas, appends, row/column/tab/format changes, or copies).")

    if doc.get("kind") == "doc":
        if tool == "update_doc":
            mode = ((data.get("writeControl") or {}).get("writeMode") or "EDIT").upper()
            if doc.get("edit_mode", "suggest") == "suggest" and mode != "SUGGEST":
                return decision("deny", f"{label}: edits must be suggestions. Resend with writeControl.writeMode = \"SUGGEST\".")
            return None
        return decision("deny", f"{label}: {tool} is not allowed on registered documents.")
    return decision("deny", f"{label}: unknown document kind.")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    # The registry lives next to this script, whatever folder the session was opened in.
    root = Path(__file__).resolve().parent.parent
    result = decide(payload, root)
    if result:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
