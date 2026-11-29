"""Проверки параметров командной строки."""

from unittest.mock import Mock

import pytest

from mcp_oktmo_reference_check import __version__, server
from mcp_oktmo_reference_check.config import ENV_PREFIX

LOG_ENV = f"{ENV_PREFIX}_LOG_LEVEL"


class TestHelp:
    @pytest.mark.parametrize("flag", ["--help", "-h"])
    def test_help(self, flag, capsys, monkeypatch):
        run = Mock()
        monkeypatch.setattr(server.mcp, "run", run)
        with pytest.raises(SystemExit) as exit_info:
            server.main([flag])
        assert exit_info.value.code == 0
        assert "--transport" in capsys.readouterr().out
        run.assert_not_called()


class TestVersion:
    @pytest.mark.parametrize("flag", ["--version", "-V"])
    def test_version(self, flag, capsys, monkeypatch):
        run = Mock()
        monkeypatch.setattr(server.mcp, "run", run)
        with pytest.raises(SystemExit) as exit_info:
            server.main([flag])
        assert exit_info.value.code == 0
        assert capsys.readouterr().out.strip() == f"atomno-mcp-oktmo-reference-check {__version__}"
        run.assert_not_called()


class TestTransportValidation:
    def test_invalid_transport(self, capsys):
        with pytest.raises(SystemExit) as exit_info:
            server.main(["--transport", "websocket"])
        assert exit_info.value.code == 2
        assert "invalid choice" in capsys.readouterr().err

    @pytest.mark.parametrize("transport", ["stdio", "http", "sse", "streamable-http"])
    def test_supported_transport(self, transport, monkeypatch):
        run = Mock()
        monkeypatch.setattr(server.mcp, "run", run)
        monkeypatch.delenv(LOG_ENV, raising=False)
        assert server.main(["-t", transport, "--host", "localhost", "--port", "9000"]) == 0
        kwargs = {}
        if transport != "stdio":
            kwargs = {
                "host": "localhost",
                "port": 9000,
                "host_origin_protection": True,
                "allowed_hosts": [],
                "allowed_origins": [],
            }
        run.assert_called_once_with(transport=transport, **kwargs)

    @pytest.mark.parametrize("args", [["--host", "0.0.0.0"], ["--port", "65536"]])
    def test_invalid_network_binding(self, args, monkeypatch):
        run = Mock()
        monkeypatch.setattr(server.mcp, "run", run)
        monkeypatch.delenv(LOG_ENV, raising=False)
        with pytest.raises(SystemExit) as exit_info:
            server.main(["--transport", "http", *args])
        assert exit_info.value.code == 2
        run.assert_not_called()


class TestLogLevelValidation:
    def test_env_case_normalization(self, monkeypatch):
        monkeypatch.setenv(LOG_ENV, " info ")
        assert server._resolve_log_level(None) == "INFO"

    def test_cli_wins(self, monkeypatch):
        monkeypatch.setenv(LOG_ENV, "invalid")
        assert server._resolve_log_level("DEBUG") == "DEBUG"


class TestParserDefaults:
    def test_defaults(self):
        args = server._build_arg_parser().parse_args([])
        assert args.transport == "stdio"
        assert args.host == "127.0.0.1"
        assert args.port == 8000


class TestInvalidEnvBailsOutCleanly:
    def test_invalid_env(self, monkeypatch, capsys):
        monkeypatch.setenv(LOG_ENV, "invalid-log-level")
        with pytest.raises(SystemExit) as exit_info:
            server.main([])
        assert exit_info.value.code == 2
        stderr = capsys.readouterr().err
        assert LOG_ENV in stderr
        assert "invalid-log-level" not in stderr
