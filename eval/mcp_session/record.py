"""Record a real MCP session against the gateway (stdio) and save it to eval/reports/mcp_session.json.

The session is what the J4 journey describes: an AI client plans a trip, asks for a repair after a disruption,
and is REFUSED when it calls apply_repair without a human approval token. Nothing here is scripted output: every
reply below is what the gateway returned. The solver must be running (scripts\\dev.ps1).

  uv run --package surely-eval python eval\\mcp_session\\record.py        (or scripts\\record-mcp.ps1)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "gateway" / "bin" / "gateway.exe"
OUT = ROOT / "eval" / "reports" / "mcp_session.json"
REQUEST = "Paris, Rome and Barcelona for 9 nights, 2 adults, budget 5 lakh rupees, flexible by 2 days, love museums"
SHORT = 600  # characters of each reply kept in the transcript


class Client:
    """A minimal MCP client over the gateway's stdio transport (newline-delimited JSON-RPC)."""

    def __init__(self) -> None:
        env = {**os.environ, "LLM_PROVIDER": "mock"}
        self.proc = subprocess.Popen([str(GATEWAY), "-mcp-stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env, cwd=GATEWAY.parent)
        self.next_id = 0

    def _send(self, message: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict) -> dict:
        assert self.proc.stdout is not None
        self.next_id += 1
        self._send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("the gateway closed the MCP connection")
            reply = json.loads(line)
            if reply.get("id") == self.next_id:
                return reply

    def notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method})

    def call(self, tool: str, arguments: dict) -> tuple[bool, str]:
        reply = self.request("tools/call", {"name": tool, "arguments": arguments})
        if "error" in reply:
            return True, reply["error"].get("message", "")
        result = reply["result"]
        text = "".join(c.get("text", "") for c in result.get("content", []))
        return bool(result.get("isError")), text

    def close(self) -> None:
        self.proc.terminate()


def clip(text: str) -> str:
    return text if len(text) <= SHORT else text[:SHORT] + " ..."


def main() -> int:
    if not GATEWAY.exists():
        print(f"build the gateway first: {GATEWAY} is missing (scripts\\dev.ps1 builds it)", file=sys.stderr)
        return 1
    client, steps = Client(), []
    try:
        client.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                      "clientInfo": {"name": "surely-recorder", "version": "0.1"}})
        client.notify("notifications/initialized")
        tools = [t["name"] for t in client.request("tools/list", {})["result"]["tools"]]
        steps.append({"tool": "tools/list", "arguments": {}, "is_error": False, "reply": ", ".join(tools)})

        err, text = client.call("plan_trip", {"request": REQUEST})
        plan = json.loads(text)
        option = next(o for o in plan["options"] if o["label"] == "cheapest")
        summary = [f'{o["label"]}: INR {o["total_cost"]:,}, {o["checks_passed"]}/{o["checks_total"]} checks passed' for o in plan["options"]]
        steps.append({"tool": "plan_trip", "arguments": {"request": REQUEST}, "is_error": err, "reply": "; ".join(summary)})

        paris = next(s for s in option["itinerary"]["stays"] if s["city"] == "PAR")
        disruption = {"kind": "city_closed", "city": "PAR", "start": paris["check_in"],
                      "end": (date.fromisoformat(paris["check_out"]) - timedelta(days=1)).isoformat()}
        args = {"booking_id": option["booking_id"], "disruption": disruption}
        err, text = client.call("propose_repair", args)
        repair = json.loads(text)
        proof = repair["proposal"]["proof"]["checks"]
        note = (f'status {repair["status"]}, proposal {repair["proposal_id"]}, {len(repair["proposal"]["kept"])} items kept, '
                f'{len(repair["proposal"]["changed"])} changed, {sum(c["passed"] for c in proof)}/{len(proof)} checks passed')
        steps.append({"tool": "propose_repair", "arguments": args, "is_error": err, "reply": note})

        args = {"proposal_id": repair["proposal_id"], "approval_token": "", "idempotency_key": "recording"}
        err, text = client.call("apply_repair", args)
        steps.append({"tool": "apply_repair", "arguments": {"proposal_id": repair["proposal_id"], "approval_token": ""},
                      "is_error": err, "reply": clip(text)})
        refused = err and "approval" in text.lower()
    finally:
        client.close()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"recorded": True, "transport": "MCP over stdio", "synthetic": True, "request": REQUEST,
                               "apply_repair_refused_without_token": refused, "steps": steps}, indent=1), encoding="utf-8")
    print(f"recorded {len(steps)} steps; apply_repair refused without a token: {refused}\nwrote {OUT}")
    return 0 if refused else 2


if __name__ == "__main__":
    raise SystemExit(main())
