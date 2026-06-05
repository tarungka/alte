import os
import tomllib
from pathlib import Path


def _config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    return Path(base) / "alte" / "config.toml"


def load_config() -> dict:
    server = os.environ.get("ALTE_SERVER_URL")
    token = os.environ.get("ALTE_TOKEN")
    path = _config_path()
    if path.exists():
        data = tomllib.loads(path.read_text())
        server = server or data.get("server_url")
        token = token or data.get("token")
    if not server or not token:
        raise RuntimeError(
            "Missing config: set ALTE_SERVER_URL and ALTE_TOKEN, "
            f"or create {path} with server_url and token."
        )
    return {"server_url": server.rstrip("/"), "token": token}
