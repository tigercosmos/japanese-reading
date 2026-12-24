from unittest.mock import patch

import pytest

from scripts import mobile


def test_select_only_active_certificate_host(monkeypatch):
    state = {
        "BackendState": "Running",
        "Self": {"DNSName": "reader.example.ts.net."},
        "CertDomains": ["reader.example.ts.net"],
    }
    monkeypatch.setattr(mobile, "status", lambda *args: state)
    assert mobile.mobile_host() == "reader.example.ts.net"
    state["BackendState"] = "Stopped"
    assert not mobile.mobile_host()
    state["BackendState"] = "Running"
    state["CertDomains"] = ["other.example.ts.net"]
    assert not mobile.mobile_host()


def test_serve_keeps_other_services_and_uses_foreground(monkeypatch):
    monkeypatch.setattr(mobile, "mobile_host", lambda: "reader.example.ts.net")
    config = {"TCP": {"443": {"HTTPS": True}}}
    monkeypatch.setattr(mobile, "status", lambda *args: config)
    with (
        patch.object(mobile, "HTTPConnection") as connection,
        patch.object(mobile.subprocess, "call", return_value=0) as serve,
    ):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = '{"short_name":"日和文庫"}'
        with pytest.raises(SystemExit) as exit_info:
            mobile.main()
        assert exit_info.value.code == 0
        serve.assert_called_once_with(
            [mobile.CLI, "serve", "--https=8443", "http://127.0.0.1:8777"]
        )
        config["Foreground"] = {"abc": {"TCP": {"8443": {"HTTPS": True}}}}
        with pytest.raises(SystemExit, match="8443"):
            mobile.main()
        serve.assert_called_once()
