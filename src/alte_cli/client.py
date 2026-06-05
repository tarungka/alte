from pathlib import Path

import httpx

from alte_cli.config import load_config


class AlteClient:
    def __init__(self, config: dict | None = None):
        cfg = config or load_config()
        self._base = cfg["server_url"]
        self._headers = {"Authorization": f"Bearer {cfg['token']}"}

    def ingest_file(self, path: str, title: str | None = None) -> dict:
        p = Path(path)
        data = {"title": title} if title else {}
        with open(p, "rb") as f:
            resp = httpx.post(
                f"{self._base}/ingest/file",
                headers=self._headers,
                files={"file": (p.name, f)},
                data=data,
                timeout=60,
            )
        resp.raise_for_status()
        return resp.json()

    def list_sources(self) -> list[dict]:
        resp = httpx.get(f"{self._base}/sources", headers=self._headers, timeout=30)
        resp.raise_for_status()
        return resp.json()
