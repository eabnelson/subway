"""Zo's tools for one Agent. The session credential never enters a model prompt."""

import http.client
import json
from urllib.parse import parse_qs, urlsplit

from subway import __version__, config


class Refused(ValueError):
    """Zo turned the request down, so nothing happened."""


class ZoTools:
    def __init__(self, server):
        url = urlsplit(server["url"])
        if (
            server.get("type") != "http"
            or server["name"] != "zo"
            or url.scheme != "https"
            or url.netloc != "api.zo.computer"
            or url.path != "/zo-system-api/v1/mcp"
            or parse_qs(url.query)
            != {"workspace_id": [config.WORKSPACE], "catalog": ["scoped"]}
        ):
            raise ValueError()
        self.path = url.path + "?" + url.query
        self.headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "Authorization": next(
                h["value"]
                for h in server["headers"]
                if h["name"].lower() == "authorization"
            ),
        }

    def _post(self, method, params, seq, timeout=15):
        packet = dict(jsonrpc="2.0", method=method, params=params)
        if seq is not None:
            packet["id"] = seq
        conn = http.client.HTTPSConnection("api.zo.computer", timeout=timeout)
        try:
            conn.request("POST", self.path, json.dumps(packet), self.headers)
            res = conn.getresponse()
            if res.status not in (200, 202, 204):
                raise ValueError()
            sid = res.getheader("Mcp-Session-Id")
            if sid:
                self.headers["Mcp-Session-Id"] = sid
            if seq is None:
                return
            raw = res.read(6 * 1024 * 1024)
            if res.getheader("Content-Type", "").startswith("text/event-stream"):
                raw = next(
                    line[5:] for line in raw.splitlines() if line.startswith(b"data:")
                )
            reply = json.loads(raw)
            if reply.get("id") != seq:
                raise ValueError()
            error = reply.get("error")
            if error and error["code"] in (-32600, -32601, -32602):
                raise Refused(error["message"])
            return reply["result"]
        finally:
            conn.close()

    def run(self, command):
        if command not in ("/tools", "/models"):
            raise ValueError()
        info = self._post(
            "initialize",
            dict(
                protocolVersion="2025-06-18",
                capabilities={},
                clientInfo=dict(name="Subway", version=__version__),
            ),
            1,
        )
        self.headers["MCP-Protocol-Version"] = info["protocolVersion"]
        self._post("notifications/initialized", {}, None)
        if command == "/tools":
            catalog = self._post("tools/list", {}, 2)
            names = [item["name"] for item in catalog["tools"]]
            return (
                "Zo tools visible to this Agent (first page)\n" + ", ".join(names)
                if names
                else "No Zo tools visible to this Agent."
            )
        reply = self._post(
            "tools/call",
            dict(
                name="zo--model--list", arguments={"input": {"workspace_id": config.WORKSPACE}}
            ),
            3,
        )
        if reply.get("isError"):
            return "This Agent needs Zo model list access."
        data = reply.get("structuredContent") or json.loads(reply["content"][0]["text"])
        return "Zo models\n" + "\n".join(
            model["id"] for model in data["result"]["models"]
        )
