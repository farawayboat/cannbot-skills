"""Tests for scripts.fusion_ops.exec_backend."""
import json
import os
import sys
import unittest.mock
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))


# === base.py: ExecResult + ExecError ===

class TestExecResult:
    def test_ok_on_zero_returncode(self):
        from scripts.fusion_ops.exec_backend.base import ExecResult
        r = ExecResult(stdout="hello", stderr="", returncode=0)
        assert r.ok is True

    def test_not_ok_on_nonzero_returncode(self):
        from scripts.fusion_ops.exec_backend.base import ExecResult
        r = ExecResult(stdout="", stderr="error", returncode=1)
        assert r.ok is False

    def test_check_returns_self_on_success(self):
        from scripts.fusion_ops.exec_backend.base import ExecResult
        r = ExecResult(stdout="ok", stderr="", returncode=0)
        assert r.check() is r

    def test_check_raises_on_failure(self):
        from scripts.fusion_ops.exec_backend.base import ExecResult, ExecError
        r = ExecResult(stdout="", stderr="boom", returncode=2)
        with pytest.raises(ExecError) as exc_info:
            r.check()
        assert exc_info.value.result is r
        assert "boom" in str(exc_info.value)


# === config.py ===

class TestConfig:
    def test_load_from_file(self, tmp_path):
        from scripts.fusion_ops.exec_backend.config import load_config
        f = tmp_path / "remote-exec.json"
        f.write_text('{"backend":"remote","tunnel_url":"https://x.com","token":"tok"}')
        cfg = load_config(str(f))
        assert cfg["backend"] == "remote"
        assert cfg["tunnel_url"] == "https://x.com"

    def test_load_missing_returns_none(self):
        from scripts.fusion_ops.exec_backend.config import load_config
        cfg = load_config("/nonexistent/path.json")
        assert cfg is None

    def test_find_config_from_env(self, tmp_path, monkeypatch):
        from scripts.fusion_ops.exec_backend.config import find_config
        f = tmp_path / "remote-exec.json"
        f.write_text('{"backend":"local"}')
        monkeypatch.setenv("EXEC_BACKEND_CONFIG", str(f))
        assert find_config() == str(f)

    def test_resolve_ssh_credentials_from_server_block(self):
        from scripts.fusion_ops.exec_backend.config import resolve_ssh_credentials

        cfg = {
            "server": {
                "user": "qianzehong",
                "password": "qianzehong",
            }
        }

        assert resolve_ssh_credentials(cfg) == {
            "user": "qianzehong",
            "pass": "qianzehong",
        }

    def test_resolve_ssh_credentials_from_top_level_fields(self):
        from scripts.fusion_ops.exec_backend.config import resolve_ssh_credentials

        cfg = {"user": "qianzehong", "password": "qianzehong"}

        assert resolve_ssh_credentials(cfg) == {
            "user": "qianzehong",
            "pass": "qianzehong",
        }

    def test_resolve_ssh_credentials_prefers_explicit_ssh_block(self):
        from scripts.fusion_ops.exec_backend.config import resolve_ssh_credentials

        cfg = {
            "user": "wrong",
            "password": "wrong",
            "ssh": {"user": "qianzehong", "pass": "qianzehong"},
        }

        assert resolve_ssh_credentials(cfg) == {
            "user": "qianzehong",
            "pass": "qianzehong",
        }


# === local_backend.py ===

class TestLocalBackend:
    def test_compile_runs_command(self):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        b = LocalBackend(cann_path="")
        r = b.compile("echo compiled")
        assert r.ok
        assert "compiled" in r.stdout

    def test_execute_runs_command(self):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        b = LocalBackend(cann_path="")
        r = b.execute("echo hello")
        assert r.ok
        assert "hello" in r.stdout

    def test_verify_runs_command(self):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        b = LocalBackend(cann_path="")
        r = b.verify("echo ok")
        assert r.ok
        assert "ok" in r.stdout

    def test_compile_failure_returns_nonzero(self):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        b = LocalBackend(cann_path="")
        r = b.compile("exit 42")
        assert not r.ok
        assert r.returncode == 42

    def test_sync_copies_directory(self, tmp_path):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        src = tmp_path / "src"
        src.mkdir()
        (src / "a.txt").write_text("hello")
        dst = tmp_path / "dst"
        b = LocalBackend(cann_path="")
        b.sync(str(src), str(dst))
        assert (dst / "a.txt").read_text() == "hello"

    def test_sync_same_dir_is_noop(self, tmp_path):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        d = tmp_path / "dir"
        d.mkdir()
        (d / "f.txt").write_text("x")
        b = LocalBackend(cann_path="")
        b.sync(str(d), str(d))
        assert (d / "f.txt").read_text() == "x"

    def test_sync_file(self, tmp_path):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        src = tmp_path / "src.txt"
        src.write_text("data")
        dst = tmp_path / "sub" / "dst.txt"
        b = LocalBackend(cann_path="")
        b.sync_file(str(src), str(dst))
        assert dst.read_text() == "data"

    def test_fetch(self, tmp_path):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        src = tmp_path / "result.bin"
        src.write_bytes(b"\x01\x02")
        dst = tmp_path / "out" / "result.bin"
        b = LocalBackend(cann_path="")
        b.fetch(str(src), str(dst))
        assert dst.read_bytes() == b"\x01\x02"

    def test_timeout_returns_error(self):
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        b = LocalBackend(cann_path="")
        result = b.compile("sleep 10", timeout=1)
        assert result.returncode != 0
        assert "timeout" in result.stderr.lower()


# === remote_backend.py ===

class TestRemoteBackend:
    def test_compile_posts_to_exec(self):
        from unittest.mock import patch, MagicMock
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        backend = RemoteBackend(
            tunnel_url="https://test.tunnel",
            token="tok",
            container="ctr",
            cann_path="/opt/cann",
        )
        mock_resp = {"stdout": "built", "stderr": "", "returncode": 0}
        with unittest.mock.patch.object(backend, "_post", return_value=mock_resp) as m:
            result = backend.compile("make -j")
            m.assert_called_once()
            payload = m.call_args[0][1]
            # compile wraps the command with source CANN env directly
            assert "make" in payload["cmd"]
            assert result.stdout == "built"
            assert result.ok

    def test_execute_uses_docker(self):
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend
        backend = RemoteBackend(
            tunnel_url="http://fake", token="t",
            container="c", cann_path="/cann",
        )
        mock_resp = {"stdout": "ran", "stderr": "", "returncode": 0}
        with unittest.mock.patch.object(backend, "_post", return_value=mock_resp) as m:
            result = backend.execute("./build/op")
            calls = m.call_args_list
            # last call should be the execute with docker=True
            payload = calls[-1][0][1]
            assert payload["docker"] is True
            assert result.stdout == "ran"

    def test_compile_includes_ssh_credentials_when_configured(self):
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        backend = RemoteBackend(
            tunnel_url="http://fake",
            token="t",
            container="c",
            cann_path="/cann",
            ssh={"user": "qianzehong", "pass": "qianzehong"},
        )
        mock_resp = {"stdout": "built", "stderr": "", "returncode": 0}
        with unittest.mock.patch.object(backend, "_post", return_value=mock_resp) as m:
            backend.compile("whoami")
            payload = m.call_args[0][1]
            assert payload["ssh"] == {
                "user": "qianzehong",
                "pass": "qianzehong",
            }

    def test_compile_omits_ssh_credentials_when_not_configured(self):
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        backend = RemoteBackend(
            tunnel_url="http://fake",
            token="t",
            container="c",
            cann_path="/cann",
        )
        mock_resp = {"stdout": "built", "stderr": "", "returncode": 0}
        with unittest.mock.patch.object(backend, "_post", return_value=mock_resp) as m:
            backend.compile("whoami")
            payload = m.call_args[0][1]
            assert "ssh" not in payload

    def test_health_check(self):
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend
        backend = RemoteBackend(
            tunnel_url="http://fake", token="t",
            container="c", cann_path="/cann",
        )
        with unittest.mock.patch.object(backend, "_get", return_value={"status": "ok"}):
            assert backend.health_check() is True
        with unittest.mock.patch.object(backend, "_get", side_effect=Exception("down")):
            assert backend.health_check() is False

    def test_post_streams_json_via_stdin_instead_of_argv(self):
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        backend = RemoteBackend(
            tunnel_url="http://fake", token="t",
            container="c", cann_path="/cann",
        )
        payload = {"remote_path": "/tmp/file", "content_base64": "A" * 100000}

        completed = unittest.mock.Mock()
        completed.returncode = 0
        completed.stdout = '{"status": "ok"}'
        completed.stderr = ""

        with unittest.mock.patch("subprocess.run", return_value=completed) as run_mock:
            result = backend._post("/upload", payload, timeout=12)

        args = run_mock.call_args.args[0]
        kwargs = run_mock.call_args.kwargs
        assert "--data-binary" in args
        assert "@-" in args
        assert "-d" not in args
        assert kwargs["input"] == json.dumps(payload)
        assert kwargs["text"] is True
        assert result == {"status": "ok"}


# === __init__.py: create_backend ===

class TestCreateBackend:
    def test_create_backend_uses_remote_when_health_ok(self):
        from scripts.fusion_ops.exec_backend import create_backend
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        cfg = {
            "backend": "remote",
            "tunnel_url": "https://test.tunnel",
            "token": "tok",
            "container": "ctr",
            "cann_path": "/opt/cann",
        }
        with unittest.mock.patch(
            "scripts.fusion_ops.exec_backend.load_config",
            return_value=cfg,
        ), unittest.mock.patch.object(
            RemoteBackend, "health_check", return_value=True
        ):
            backend = create_backend()
            assert isinstance(backend, RemoteBackend)

    def test_create_backend_passes_ssh_credentials_to_remote_backend(self):
        from scripts.fusion_ops.exec_backend import create_backend
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        cfg = {
            "backend": "remote",
            "tunnel_url": "https://test.tunnel",
            "token": "tok",
            "container": "ctr",
            "cann_path": "/opt/cann",
            "server": {
                "user": "qianzehong",
                "password": "qianzehong",
            },
        }
        with unittest.mock.patch(
            "scripts.fusion_ops.exec_backend.load_config",
            return_value=cfg,
        ), unittest.mock.patch.object(
            RemoteBackend, "health_check", return_value=True
        ):
            backend = create_backend()
            assert isinstance(backend, RemoteBackend)
            assert backend.ssh == {
                "user": "qianzehong",
                "pass": "qianzehong",
            }

    def test_create_backend_falls_back_to_local_when_remote_unhealthy(self):
        from scripts.fusion_ops.exec_backend import create_backend
        from scripts.fusion_ops.exec_backend.local_backend import LocalBackend
        from scripts.fusion_ops.exec_backend.remote_backend import RemoteBackend

        cfg = {
            "backend": "remote",
            "tunnel_url": "https://test.tunnel",
            "token": "tok",
            "container": "ctr",
            "cann_path": "/opt/cann",
        }
        with unittest.mock.patch(
            "scripts.fusion_ops.exec_backend.load_config",
            return_value=cfg,
        ), unittest.mock.patch.object(
            RemoteBackend, "health_check", return_value=False
        ):
            backend = create_backend()
            assert isinstance(backend, LocalBackend)
            assert backend.cann_path == "/opt/cann"

    def test_create_backend_uses_ssh_backend_for_ssh_only_config(self):
        from scripts.fusion_ops.exec_backend import create_backend
        from scripts.fusion_ops.exec_backend.ssh_backend import SSHBackend

        cfg = {
            "ssh_target": "ascend950",
            "project_base": "/home/chendunyang",
            "cann_path": "/home/zhulei/ascend-toolkit/latest",
            "default_container": "chendunyang",
            "timeouts": {
                "probe": 15,
                "sync": 120,
            },
        }
        with unittest.mock.patch(
            "scripts.fusion_ops.exec_backend.load_config",
            return_value=cfg,
        ):
            backend = create_backend()
            assert isinstance(backend, SSHBackend)
            assert backend.ssh_target == "ascend950"
            assert backend.container == "chendunyang"

    def test_ssh_backend_compile_execute_and_fetch(self, tmp_path):
        from scripts.fusion_ops.exec_backend.ssh_backend import SSHBackend

        backend = SSHBackend(
            ssh_target="ascend950",
            cann_path="/home/zhulei/ascend-toolkit/latest",
            project_base="/home/chendunyang",
            container="chendunyang",
        )
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return unittest.mock.Mock(stdout="ok", stderr="", returncode=0)

        with unittest.mock.patch(
            "scripts.fusion_ops.exec_backend.ssh_backend.subprocess.run",
            side_effect=fake_run,
        ):
            compile_result = backend.compile("make -j", timeout=11)
            execute_result = backend.execute("./build/op", timeout=12)
            verify_result = backend.verify("python3 verify.py", timeout=13)
            backend.sync(str(tmp_path), "/remote/work")
            backend.sync_file(str(tmp_path / "a.txt"), "/remote/work/a.txt")
            backend.fetch("/remote/work/out.bin", str(tmp_path / "out.bin"))

        assert compile_result.returncode == 0
        assert execute_result.returncode == 0
        assert verify_result.returncode == 0
        assert calls[0][0][0:2] == ["ssh", "ascend950"]
        assert "source /home/zhulei/ascend-toolkit/latest/set_env.sh" in calls[0][0][2]
        assert "docker exec chendunyang bash -lc" in calls[1][0][2]
        assert calls[3][0][0:6] == [
            "rsync",
            "-az",
            "--delete",
            "--exclude=build",
            "--exclude=__pycache__",
            "--exclude=.git",
        ]
        assert calls[4][0] == ["scp", str(tmp_path / "a.txt"), "ascend950:/remote/work/a.txt"]
        assert calls[5][0] == ["scp", "ascend950:/remote/work/out.bin", str(tmp_path / "out.bin")]

    def test_ssh_backend_transfer_failures_raise(self, tmp_path):
        from scripts.fusion_ops.exec_backend.base import ExecError
        from scripts.fusion_ops.exec_backend.ssh_backend import SSHBackend

        backend = SSHBackend(
            ssh_target="ascend950",
            cann_path="/home/zhulei/ascend-toolkit/latest",
            project_base="/home/chendunyang",
            container="chendunyang",
        )

        def fake_run(cmd, **kwargs):
            return unittest.mock.Mock(
                stdout="",
                stderr="transfer failed",
                returncode=1,
            )

        with unittest.mock.patch(
            "scripts.fusion_ops.exec_backend.ssh_backend.subprocess.run",
            side_effect=fake_run,
        ):
            with pytest.raises(ExecError):
                backend.sync(str(tmp_path), "/remote/work")
            with pytest.raises(ExecError):
                backend.sync_file(str(tmp_path / "a.txt"), "/remote/work/a.txt")
            with pytest.raises(ExecError):
                backend.fetch("/remote/work/out.bin", str(tmp_path / "out.bin"))
