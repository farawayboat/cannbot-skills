"""Tests for the shared remote runner CLI."""

from __future__ import annotations

import dataclasses
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from types import SimpleNamespace
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

MODULE_PATH = REPO_ROOT / "skills" / "ascendc-remote-exec" / "scripts" / "remote_ops.py"


def _load_remote_ops():
    spec = spec_from_file_location("remote_ops", MODULE_PATH)
    module = module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeTransport:
    def __init__(self, *, project_base: str = "/remote/project", default_container: str = "ctr"):
        self.calls = []
        self.config = SimpleNamespace(
            project_base=project_base,
            cann_path="/opt/cann",
            default_container=default_container,
            timeouts={
                "probe": 15,
                "sync": 120,
                "build": 600,
                "run": 600,
                "verify": 120,
                "collect": 120,
            },
        )
        self.remote_files: dict[str, str] = {}
        self.find_fail = False
        self.report_write_fail = False

    def host_exec(self, cmd, *, timeout):
        self.calls.append(("host", cmd, timeout))
        if "python3 - <<'PY'" in cmd and self.report_write_fail:
            return self._result(returncode=23, stderr="remote report write failed\n")
        if "find " in cmd and self.find_fail:
            return self._result(returncode=1, stderr="find failed\n")
        if "find " in cmd:
            lines = sorted(
                path.removeprefix("/remote/project/demo/fragment-demo_op/output/").replace("\\", "/")
                for path in self.remote_files
                if path.startswith("/remote/project/demo/fragment-demo_op/output/")
            )
            return self._result(stdout="\n".join(lines) + ("\n" if lines else ""))
        if "whoami" in cmd:
            return self._result(stdout="tester\nremote-host\n/remote/project\n")
        if "test -w" in cmd or "mkdir -p" in cmd or "python3 - <<'PY'" in cmd:
            return self._result(stdout="ok\n")
        return self._result(stdout="host-ok\n")

    host_compile = host_exec

    def docker_exec(self, cmd, *, timeout, container=None):
        self.calls.append(("docker", cmd, timeout, container))
        return self._result(stdout="docker-ok\n")

    def rsync_push(self, local_dir, remote_dir, *, excludes, timeout=None):
        self.calls.append(("rsync", str(local_dir), remote_dir, tuple(sorted(excludes)), timeout))
        return self._result(command=["rsync"], stdout="synced\n")

    def scp_pull(self, remote_path, local_path, *, timeout=None):
        self.calls.append(("scp", remote_path, str(local_path), timeout))
        local_path = Path(local_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text(self.remote_files.get(remote_path, ""), encoding="utf-8")
        return self._result(command=["scp"])

    def scp_push(self, local_path, remote_path, *, timeout=None):
        self.calls.append(("scp_push", str(local_path), remote_path, timeout))
        if self.report_write_fail:
            return self._result(command=["scp"], returncode=23, stderr="remote report write failed\n")
        self.remote_files[remote_path] = Path(local_path).read_text(encoding="utf-8")
        return self._result(command=["scp"], stdout="pushed\n")

    @staticmethod
    def _result(*, command=None, stdout="", stderr="", returncode=0, timed_out=False):
        return SimpleNamespace(
            command=command or ["ssh"],
            stdout=stdout,
            stderr=stderr,
            returncode=returncode,
            timed_out=timed_out,
        )


def _make_target(remote_ops, tmp_path: Path):
    local_root = tmp_path / "demo_op"
    local_root.mkdir()
    return remote_ops.TargetSpec(
        profile="demo",
        kind="fragment",
        name="demo_op",
        local_root=local_root,
        remote_root="/remote/project/demo/fragment-demo_op",
        binary_name="demo_op",
        sync_excludes=frozenset({"build", "output"}),
        output_dir="output",
        report_name="remote_run_report.json",
        gen_stage=remote_ops.StageSpec(
            name="gen",
            executor="host",
            command="python3 scripts/gen.py --case {case}",
            timeout_s=10,
        ),
        build_clean_stage=remote_ops.StageSpec(
            name="build_clean",
            executor="host",
            command="bash build.sh --clean",
            timeout_s=10,
        ),
        build_stage=remote_ops.StageSpec(
            name="build",
            executor="host",
            command="bash build.sh -j4",
            timeout_s=10,
        ),
        run_stage=remote_ops.StageSpec(
            name="run",
            executor="docker",
            command="./build/demo_op",
            timeout_s=10,
        ),
        verify_stage=remote_ops.StageSpec(
            name="verify",
            executor="docker",
            command="python3 scripts/verify.py",
            timeout_s=10,
        ),
    )


def test_prepare_runs_remote_mkdir_and_rsync(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)

    remote_ops.RemoteRunner(transport).prepare(target)

    assert transport.calls[0][0] == "host"
    assert "mkdir -p /remote/project/demo/fragment-demo_op" in transport.calls[0][1]
    assert transport.calls[1][0] == "rsync"
    assert transport.calls[1][1] == str(target.local_root)
    assert transport.calls[1][2] == target.remote_root


def test_run_writes_report_and_uses_stage_executors(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)

    report = remote_ops.RemoteRunner(transport).run(
        target,
        case="smoke_4096",
        env_items={"ASCEND_GLOBAL_LOG_LEVEL": "3"},
        skip_verify=False,
        run_cmd=None,
        verify_cmd=None,
        run_timeout_s=99,
    )

    assert report["status"] == "passed"
    assert report["runner_mode"] == "ssh-rsync-host-docker"
    assert [stage["name"] for stage in report["stages"]] == [
        "gen",
        "build_clean",
        "build",
        "run",
        "verify",
        "normalize_output_perms",
    ]
    run_stage = next(stage for stage in report["stages"] if stage["name"] == "run")
    assert run_stage["executor"] == "docker"
    assert run_stage["command"].startswith("cd /remote/project/demo/fragment-demo_op && ")
    assert "ASCEND_GLOBAL_LOG_LEVEL=3" in run_stage["command"]
    assert run_stage["started_at"]
    assert run_stage["finished_at"]
    local_report = json.loads(target.local_report_path.read_text(encoding="utf-8"))
    assert local_report["selected_case"] == "smoke_4096"
    assert transport.calls[-1][0] == "scp_push"
    assert any(call[0] == "docker" and call[2] == 99 for call in transport.calls)


def test_run_uses_large_report_safe_remote_write_path(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)

    report = remote_ops.RemoteRunner(transport).run(
        target,
        case="smoke_4096",
        env_items={"BIG_LOG": "X" * 200000},
        skip_verify=False,
        run_cmd="python3 - <<'PY'\nprint('x' * 200000)\nPY",
        verify_cmd=None,
        run_timeout_s=99,
    )

    assert report["status"] == "passed"
    host_commands = [call[1] for call in transport.calls if call[0] == "host"]
    assert any(cmd == "mkdir -p /remote/project/demo/fragment-demo_op/output" for cmd in host_commands)
    scp_push_calls = [call for call in transport.calls if call[0] == "scp_push"]
    assert scp_push_calls
    assert scp_push_calls[-1][2] == target.remote_report_path


def test_collect_pulls_report_and_output_files(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)
    transport.remote_files[target.remote_report_path] = json.dumps(
        {
            "profile": target.profile,
            "target": f"{target.kind}/{target.name}",
            "selected_case": "smoke_4096",
            "remote_root": target.remote_root,
            "runner_mode": "ssh-rsync-host-docker",
            "status": "passed",
            "failure_kind": None,
            "failed_stage": None,
            "stages": [],
        }
    )
    transport.remote_files[f"{target.remote_output_root}/result.bin"] = "binary"

    report = remote_ops.RemoteRunner(transport).collect(target)

    assert report["status"] == "passed"
    assert target.local_report_path.is_file()
    assert (target.local_output_root / "result.bin").read_text(encoding="utf-8") == "binary"
    assert ("scp", target.remote_report_path, str(target.local_report_path), 120) in transport.calls
    assert ("scp", f"{target.remote_output_root}/result.bin", str(target.local_output_root / "result.bin"), 120) in transport.calls


def test_collect_handles_nested_output_paths(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)
    transport.remote_files[target.remote_report_path] = json.dumps(
        {
            "profile": target.profile,
            "target": f"{target.kind}/{target.name}",
            "selected_case": "smoke_4096",
            "remote_root": target.remote_root,
            "runner_mode": "ssh-rsync-host-docker",
            "status": "passed",
            "failure_kind": None,
            "failed_stage": None,
            "stages": [],
        }
    )
    nested_remote = f"{target.remote_output_root}/nested/inner/result.bin"
    transport.remote_files[nested_remote] = "nested-binary"

    report = remote_ops.RemoteRunner(transport).collect(target)

    assert report["status"] == "passed"
    assert (target.local_output_root / "nested" / "inner" / "result.bin").read_text(encoding="utf-8") == "nested-binary"
    assert ("scp", nested_remote, str(target.local_output_root / "nested" / "inner" / "result.bin"), 120) in transport.calls


def test_run_supports_optional_stages_and_run_override(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = dataclasses.replace(
        _make_target(remote_ops, tmp_path),
        gen_stage=None,
        verify_stage=None,
    )

    report = remote_ops.RemoteRunner(transport).run(
        target,
        case=None,
        env_items={},
        skip_verify=True,
        run_cmd="python3 scripts/custom_run.py",
        verify_cmd="python3 scripts/custom_verify.py",
        run_timeout_s=33,
    )

    assert report["status"] == "passed"
    assert [stage["name"] for stage in report["stages"]] == [
        "build_clean",
        "build",
        "run",
        "normalize_output_perms",
    ]
    run_stage = next(stage for stage in report["stages"] if stage["name"] == "run")
    assert run_stage["command"].endswith("python3 scripts/custom_run.py")
    assert any(call[0] == "docker" and call[2] == 33 for call in transport.calls)


def test_probe_checks_host_and_docker(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport(project_base="/remote/project")
    runner = remote_ops.RemoteRunner(transport)

    result = runner.probe()

    assert result["status"] == "ok"
    assert transport.calls[0][0] == "host"
    assert "whoami" in transport.calls[0][1]
    assert "test -w /remote/project" in transport.calls[0][1]
    assert transport.calls[1] == ("docker", "pwd", 15, None)


def test_exec_subcommand_dispatches_without_target_resolution(monkeypatch):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()

    def fail_resolve(*_args, **_kwargs):
        raise AssertionError("exec should not resolve a target")

    monkeypatch.setattr(remote_ops, "build_transport", lambda *_args, **_kwargs: transport)
    monkeypatch.setattr(remote_ops, "resolve_target", fail_resolve)

    exit_code = remote_ops.main(
        [
            "--profile",
            "hc_pre",
            "exec",
            "--executor",
            "docker",
            "--cmd",
            "pwd",
        ]
    )

    assert exit_code == 0
    assert transport.calls == [("docker", "pwd", 600, None)]


def test_run_fails_when_remote_report_write_fails(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    transport.report_write_fail = True
    target = _make_target(remote_ops, tmp_path)

    with pytest.raises(remote_ops.RemoteOpsError, match="remote report write failed"):
        remote_ops.RemoteRunner(transport).run(
            target,
            case="smoke_4096",
            env_items={},
            skip_verify=False,
            run_cmd=None,
            verify_cmd=None,
            run_timeout_s=None,
        )

    report = json.loads(target.local_report_path.read_text(encoding="utf-8"))
    assert report["status"] == "failed"
    assert report["failure_kind"] == "transport"
    assert report["failed_stage"] == "report_write"
    assert report["report_write_error"]["returncode"] == 23


def test_normalize_output_perms_updates_directories_and_files(tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)

    report = remote_ops.RemoteRunner(transport).run(
        target,
        case="smoke_4096",
        env_items={},
        skip_verify=False,
        run_cmd=None,
        verify_cmd=None,
        run_timeout_s=None,
    )

    assert report["status"] == "passed"
    normalize_stage = next(stage for stage in report["stages"] if stage["name"] == "normalize_output_perms")
    assert "find output -type d -exec chmod a+rx {} +" in normalize_stage["command"]
    assert "find output -type f -exec chmod a+r {} +" in normalize_stage["command"]


def test_cycle_runs_prepare_run_and_collect(monkeypatch, tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)
    transport.remote_files[target.remote_report_path] = json.dumps(
        {
            "profile": target.profile,
            "target": f"{target.kind}/{target.name}",
            "selected_case": "smoke_4096",
            "remote_root": target.remote_root,
            "runner_mode": "ssh-rsync-host-docker",
            "status": "passed",
            "failure_kind": None,
            "failed_stage": None,
            "stages": [],
        }
    )

    monkeypatch.setattr(remote_ops, "build_transport", lambda *_args, **_kwargs: transport)
    monkeypatch.setattr(remote_ops, "resolve_target", lambda *_args, **_kwargs: target)

    exit_code = remote_ops.main(
        [
            "--profile",
            "hc_pre",
            "cycle",
            "fragment",
            "demo_op",
            "--case",
            "smoke_4096",
            "--fetch-outputs",
        ]
    )

    assert exit_code == 0
    kinds = [call[0] for call in transport.calls]
    assert kinds[:2] == ["host", "rsync"]
    assert "docker" in kinds
    assert "scp" in kinds


def test_main_supports_target_before_subcommand(monkeypatch, tmp_path):
    remote_ops = _load_remote_ops()
    transport = FakeTransport()
    target = _make_target(remote_ops, tmp_path)

    monkeypatch.setattr(remote_ops, "build_transport", lambda *_args, **_kwargs: transport)
    monkeypatch.setattr(remote_ops, "resolve_target", lambda *_args, **_kwargs: target)

    exit_code = remote_ops.main(
        [
            "--profile",
            "hc_pre",
            "fragment",
            "demo_op",
            "prepare",
        ]
    )

    assert exit_code == 0
    assert any(call[0] == "rsync" for call in transport.calls)


def test_parse_env_item_rejects_invalid_format():
    remote_ops = _load_remote_ops()

    with pytest.raises(SystemExit):
        remote_ops.build_parser().parse_args(
            ["--profile", "hc_pre", "run", "fragment", "demo_op", "--env", "MISSING_VALUE"]
        )


def test_direct_invoke_dir_profile_builds_target_spec_from_explicit_project_root(tmp_path):
    remote_ops = _load_remote_ops()
    project_root = tmp_path / "direct_probe_case_a"
    scripts_dir = project_root / "scripts"
    scripts_dir.mkdir(parents=True)
    (project_root / "build.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    (scripts_dir / "gen_data.py").write_text("print('gen')\n", encoding="utf-8")
    (scripts_dir / "verify_result.py").write_text("print('verify')\n", encoding="utf-8")

    target = remote_ops.resolve_target(
        "direct_invoke_dir",
        "main",
        project_root.name,
        FakeTransport(),
        project_root=project_root,
    )

    assert target.profile == "direct_invoke_dir"
    assert target.kind == "main"
    assert target.name == project_root.name
    assert target.local_root == project_root
    assert target.binary_name == project_root.name
    assert target.run_stage.command == f"./build/{project_root.name}"
    assert target.gen_stage is not None
    assert target.gen_stage.command == "python3 scripts/gen_data.py"
    assert target.verify_stage is not None
    assert target.verify_stage.command == "python3 scripts/verify_result.py"


def test_direct_invoke_dir_profile_resolves_from_cwd(monkeypatch, tmp_path):
    remote_ops = _load_remote_ops()
    project_root = tmp_path / "direct_probe_case_b"
    scripts_dir = project_root / "scripts"
    scripts_dir.mkdir(parents=True)
    (project_root / "build.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    (scripts_dir / "gen_data.py").write_text("print('gen')\n", encoding="utf-8")

    monkeypatch.chdir(project_root)
    target = remote_ops.resolve_target(
        "direct_invoke_dir",
        "main",
        project_root.name,
        FakeTransport(),
    )

    assert target.local_root == project_root
    assert target.verify_stage is None
    assert target.gen_stage is not None
    assert target.remote_root.endswith(f"/direct-invoke-dir/{project_root.name}")


def test_resolve_target_supports_fragment_direct_invoke_profile(tmp_path):
    remote_ops = _load_remote_ops()
    generator = (
        REPO_ROOT
        / "skills"
        / "ascendc-fragment-direct-invoke"
        / "scripts"
        / "generate_fragment_scaffold.py"
    )
    subprocess.run(
        [
            sys.executable,
            str(generator),
            "--output-root",
            str(tmp_path),
            "--op-name",
            "demo_op",
            "--fragment-name",
            "compute_demo",
            "--fragment-kind",
            "existing-fragment",
            "--kernel-style",
            "split-main-kernel",
            "--inputs",
            "x:float32:ND",
            "--outputs",
            "y:float32:ND",
            "--smoke-case",
            json.dumps(
                {
                    "case_id": "smoke",
                    "shape": {"bs": 8},
                    "seed": 13,
                    "dtype": "float32",
                    "layout": "ND",
                    "tolerances": {"rtol": 1e-5, "atol": 1e-6},
                }
            ),
            "--target-case",
            json.dumps(
                {
                    "case_id": "target",
                    "shape": {"bs": 3079},
                    "seed": 43,
                    "dtype": "float32",
                    "layout": "ND",
                    "tolerances": {"rtol": 5e-3, "atol": 5e-4},
                }
            ),
        ],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=True,
    )
    transport = FakeTransport(project_base="/remote/project")

    target = remote_ops.resolve_target(
        "fragment_direct_invoke",
        "fragment",
        "compute_demo",
        transport,
        project_root=tmp_path,
    )

    assert target.profile == "fragment_direct_invoke"
    assert target.local_root == tmp_path / "compute_demo"
    assert target.remote_root == "/remote/project/remote_ops/fragment-direct-invoke/compute_demo"
    assert target.gen_stage is not None
    assert target.gen_stage.command == "python3 scripts/gen_data.py --case {case}"


def test_prepare_accepts_explicit_project_root_for_fragment_direct_invoke(monkeypatch, tmp_path):
    remote_ops = _load_remote_ops()
    generator = (
        REPO_ROOT
        / "skills"
        / "ascendc-fragment-direct-invoke"
        / "scripts"
        / "generate_fragment_scaffold.py"
    )
    subprocess.run(
        [
            sys.executable,
            str(generator),
            "--output-root",
            str(tmp_path),
            "--op-name",
            "demo_op",
            "--fragment-name",
            "compute_demo",
            "--fragment-kind",
            "existing-fragment",
            "--kernel-style",
            "split-main-kernel",
            "--inputs",
            "x:float32:ND",
            "--outputs",
            "y:float32:ND",
            "--smoke-case",
            json.dumps(
                {
                    "case_id": "smoke",
                    "shape": {"bs": 8},
                    "seed": 13,
                    "dtype": "float32",
                    "layout": "ND",
                    "tolerances": {"rtol": 1e-5, "atol": 1e-6},
                }
            ),
            "--target-case",
            json.dumps(
                {
                    "case_id": "target",
                    "shape": {"bs": 3079},
                    "seed": 43,
                    "dtype": "float32",
                    "layout": "ND",
                    "tolerances": {"rtol": 5e-3, "atol": 5e-4},
                }
            ),
        ],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=True,
    )

    transport = FakeTransport(project_base="/remote/project")
    monkeypatch.setattr(remote_ops, "build_transport", lambda *_args, **_kwargs: transport)

    exit_code = remote_ops.main(
        [
            "--profile",
            "fragment_direct_invoke",
            "--project-root",
            str(tmp_path),
            "prepare",
            "fragment",
            "compute_demo",
        ]
    )

    assert exit_code == 0
    assert any(
        call[0] == "rsync" and call[1] == str(tmp_path / "compute_demo")
        for call in transport.calls
    )
