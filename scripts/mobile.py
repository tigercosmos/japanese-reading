"""Share only the production reader with Tailscale Serve while this command runs."""

if __name__ == "__main__":
    from .budget import guard

    guard()

import json
import shutil
import subprocess
from http.client import HTTPConnection, HTTPException

CLI = (
    shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
)
PORT = "8443"


def status(*args):
    return (
        json.loads(
            subprocess.check_output(
                [CLI, *args], timeout=4, stderr=subprocess.DEVNULL, text=True
            )
        )
        or {}
    )


def mobile_host():
    try:
        info = status("status", "--json", "--peers=false")
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    host = (info.get("Self") or {}).get("DNSName", "").rstrip(".")
    if info.get("BackendState") == "Running" and host in (
        info.get("CertDomains") or []
    ):
        return host
    return ""


def occupied(config):
    return (
        PORT in (config.get("TCP") or {})
        or any(
            key.endswith(":" + PORT)
            for field in ("Web", "AllowFunnel")
            for key in config.get(field) or {}
        )
        or any(occupied(item) for item in (config.get("Foreground") or {}).values())
    )


def main():
    host = mobile_host()
    if not host:
        raise SystemExit("請先確認這台 Mac 的 Tailscale 已連線並啟用 HTTPS。")
    config = status("serve", "status", "--json")
    if occupied(config):
        raise SystemExit("Tailscale 的 8443 已有服務，未變更設定。")
    server = HTTPConnection("127.0.0.1", 8777, timeout=4)
    try:
        server.request(
            "GET", "/manifest.webmanifest", headers={"Host": f"{host}:{PORT}"}
        )
        response = server.getresponse()
        if (
            response.status != 200
            or json.loads(response.read(4096)).get("short_name") != "日和文庫"
        ):
            raise ValueError
    except (OSError, HTTPException, ValueError):
        raise SystemExit("請先在另一個終端機啟動或重啟 make run。") from None
    finally:
        server.close()
    print(f"手機網址 https://{host}:{PORT}/ ・按 Ctrl+C 結束分享", flush=True)
    raise SystemExit(
        subprocess.call([CLI, "serve", f"--https={PORT}", "http://127.0.0.1:8777"])
    )


if __name__ == "__main__":
    main()
