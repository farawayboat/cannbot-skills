"""Tests for the SSH transport library."""

import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

MODULE_PATH = REPO_ROOT / "skills" / "ascendc-remote-exec" / "scripts" / "remote_lib.py"


def _load_remote_lib():
    spec = spec_from_file_location("remote_lib", MODULE_PATH)
    module = module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_load_remote_config_reads_ssh_shape(tmp_path):
    remote_lib = _load_remote_lib()
    cfg_path = tmp_path / "remote-exec.json"
    cfg_path.write_text(
        '{"ssh_target":"ascend950","project_base":"/home/chendunyang",'
        '"cann_path":"/opt/cann","default_container":"ctr",'
        '"timeouts":{"probe":15,"sync":120}}',
        encoding="utf-8",
    )

    cfg = remote_lib.load_remote_config(cfg_path)

    assert cfg.ssh_target == "ascend950"
    assert cfg.project_base == "/home/chendunyang"
    assert cfg.cann_path == "/opt/cann"
    assert cfg.default_container == "ctr"
    assert cfg.timeouts == {"probe": 15, "sync": 120}


def test_host_compile_wraps_with_cann_env(monkeypatch):
    remote_lib = _load_remote_lib()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="ctr",
            timeouts={"build": 10},
        )
    )

    result = transport.host_compile("cd /tmp/job && bash build.sh -j4", timeout=10)

    assert result.command == calls[0]
    assert result.stdout == "ok"
    assert result.returncode == 0
    assert calls[0][0:2] == ["ssh", "ascend950"]
    assert calls[0][2].startswith("bash --noprofile --norc -lc ")
    assert "source /opt/cann/set_env.sh" in calls[0][2]
    assert "cd /tmp/job && bash build.sh -j4" in calls[0][2]


def test_docker_exec_wraps_docker_container(monkeypatch):
    remote_lib = _load_remote_lib()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ran", stderr="")

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="chendunyang",
            timeouts={"run": 10},
        )
    )

    result = transport.docker_exec("pwd", timeout=10)

    assert result.command == calls[0]
    assert result.stdout == "ran"
    assert calls[0][0:2] == ["ssh", "ascend950"]
    assert "docker exec chendunyang bash -lc" in calls[0][2]
    assert "source /opt/cann/set_env.sh" in calls[0][2]


def test_rsync_push_uses_delete_and_excludes(monkeypatch, tmp_path):
    remote_lib = _load_remote_lib()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="synced", stderr="")

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="ctr",
            timeouts={"sync": 10},
        )
    )

    local_dir = tmp_path / "src"
    local_dir.mkdir()
    (local_dir / "main.cpp").write_text("int main() { return 0; }", encoding="utf-8")

    result = transport.rsync_push(local_dir, "/home/chendunyang/job", excludes={"build", "output"})

    assert result.command == calls[0]
    assert calls[0][0:3] == ["rsync", "-az", "--delete"]
    assert "--exclude=build" in calls[0]
    assert "--exclude=output" in calls[0]
    assert calls[0][-2:] == [f"{local_dir}/", "ascend950:/home/chendunyang/job/"]


def test_scp_pull_creates_parent_and_builds_command(monkeypatch, tmp_path):
    remote_lib = _load_remote_lib()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="pulled", stderr="")

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="ctr",
            timeouts={"collect": 10},
        )
    )

    local_path = tmp_path / "downloads" / "result.bin"
    result = transport.scp_pull("/remote/result.bin", local_path)

    assert result.command == calls[0]
    assert local_path.parent.exists()
    assert calls[0] == ["scp", "ascend950:/remote/result.bin", str(local_path)]


def test_scp_push_builds_command(monkeypatch, tmp_path):
    remote_lib = _load_remote_lib()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="pushed", stderr="")

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="ctr",
            timeouts={"collect": 10},
        )
    )

    local_path = tmp_path / "report.json"
    local_path.write_text("{}", encoding="utf-8")
    result = transport.scp_push(local_path, "/remote/report.json")

    assert result.command == calls[0]
    assert calls[0] == ["scp", str(local_path), "ascend950:/remote/report.json"]


def test_timeout_returns_124(monkeypatch):
    remote_lib = _load_remote_lib()

    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="ctr",
            timeouts={"probe": 3},
        )
    )

    result = transport.host_exec("true", timeout=3)

    assert result.command == ["ssh", "ascend950", "bash --noprofile --norc -lc true"]
    assert result.returncode == 124
    assert result.timed_out is True
    assert "timed out" in result.stderr.lower()


def test_host_exec_uses_clean_noninteractive_bash(monkeypatch):
    remote_lib = _load_remote_lib()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(remote_lib.subprocess, "run", fake_run)
    transport = remote_lib.SshTransport(
        remote_lib.RemoteConfig(
            ssh_target="ascend950",
            project_base="/home/chendunyang",
            cann_path="/opt/cann",
            default_container="ctr",
            timeouts={"probe": 3},
        )
    )

    result = transport.host_exec("find /tmp/job/output -type f", timeout=3)

    assert result.command == calls[0]
    assert calls[0] == [
        "ssh",
        "ascend950",
        "bash --noprofile --norc -lc 'find /tmp/job/output -type f'",
    ]
