#!/usr/bin/env python3
"""Shared SSH remote runner CLI."""

from __future__ import annotations

import argparse
import dataclasses
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from remote_lib import SshTransport, load_remote_config
from profiles import StageSpec, TargetSpec, get_profile_builder


COMMANDS = {"probe", "prepare", "run", "collect", "cycle", "exec"}
TARGET_KINDS = {"main", "fragment"}
RUNNER_MODE = "ssh-rsync-host-docker"
PROFILE_PROJECT_ROOTS = {
    "hc_pre": Path(__file__).resolve().parents[3] / "output" / "hc_pre",
}


class RemoteOpsError(RuntimeError):
    """Raised when a remote operation cannot complete."""


class RemoteReportWriteError(RemoteOpsError):
    """Raised when the local report cannot be mirrored to the remote target."""

    def __init__(self, result) -> None:
        self.result = result
        message = result.stderr or result.stdout or "remote report write failed"
        super().__init__(message.strip() or "remote report write failed")


def _find_default_config() -> Path:
    candidate = SCRIPT_DIR.parent / "remote-exec.json"
    if candidate.is_file():
        return candidate
    raise FileNotFoundError("could not locate skills/ascendc-remote-exec/remote-exec.json")


def parse_env_item(value: str) -> tuple[str, str]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("env items must use KEY=VALUE")
    key, env_value = value.split("=", 1)
    if not key:
        raise argparse.ArgumentTypeError("env key cannot be empty")
    if not (key[0].isalpha() or key[0] == "_") or not all(ch.isalnum() or ch == "_" for ch in key[1:]):
        raise argparse.ArgumentTypeError(f"invalid env key: {key}")
    return key, env_value


def build_transport(config_path: str | None = None) -> SshTransport:
    return SshTransport(load_remote_config(config_path or _find_default_config()))


def _resolve_profile_project_root(profile: str, project_root: str | Path | None = None) -> Path:
    if project_root is not None:
        return Path(project_root)
    if profile in {"fragment_direct_invoke", "direct_invoke_dir"}:
        return Path.cwd()
    try:
        return PROFILE_PROJECT_ROOTS[profile]
    except KeyError as exc:
        raise RemoteOpsError(f"no project root mapping for profile: {profile}") from exc


def resolve_target(
    profile: str,
    kind: str,
    name: str,
    transport: SshTransport,
    *,
    project_root: str | Path | None = None,
    remote_suffix: str | None = None,
) -> TargetSpec:
    project_root = _resolve_profile_project_root(profile, project_root)
    builder = get_profile_builder(profile)
    target = builder(
        project_root,
        kind=kind,
        name=name,
        remote_base=f"{transport.config.project_base.rstrip('/')}/remote_ops",
    )
    if remote_suffix:
        target = dataclasses.replace(target, remote_root=f"{target.remote_root}-{remote_suffix}")
    return target


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _quote_remote(value: str) -> str:
    return shlex.quote(value)


def _append_output_files(report: dict, output_root: Path) -> dict:
    if output_root.is_dir():
        report["output_files"] = sorted(
            str(path.relative_to(output_root)).replace("\\", "/")
            for path in output_root.rglob("*")
            if path.is_file() and path.name != "remote_run_report.json"
        )
    else:
        report["output_files"] = []
    return report


def _normalize_argv(argv: list[str]) -> list[str]:
    options_with_value = {
        "--config",
        "--profile",
        "--project-root",
        "--case",
        "--run-cmd",
        "--verify-cmd",
        "--env",
        "--run-timeout-s",
        "--remote-suffix",
        "--executor",
        "--timeout-s",
        "--cmd",
    }
    positionals: list[tuple[int, str]] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--":
            break
        if token in options_with_value:
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        positionals.append((index, token))
        index += 1
    if len(positionals) >= 3 and positionals[0][1] in TARGET_KINDS and positionals[2][1] in COMMANDS:
        reordered = list(argv)
        command_index, command_name = positionals[2]
        del reordered[command_index]
        reordered.insert(positionals[0][0], command_name)
        return reordered
    return argv


def _stage_failure_kind(stage_name: str) -> str:
    if stage_name == "gen":
        return "prepare"
    if stage_name.startswith("build"):
        return "build"
    if stage_name in {"run", "verify", "normalize_output_perms"}:
        return "runtime"
    return "transport"


class RemoteRunner:
    def __init__(self, transport: SshTransport):
        self.transport = transport

    def probe(self) -> dict:
        timeout = self.transport.config.timeouts.get("probe", 15)
        host = self.transport.host_exec(
            (
                "whoami && hostname && pwd && "
                f"test -w {_quote_remote(self.transport.config.project_base)} && "
                f"test -f {_quote_remote(f'{self.transport.config.cann_path}/set_env.sh')}"
            ),
            timeout=timeout,
        )
        if host.returncode != 0:
            raise RemoteOpsError(host.stderr or host.stdout or "host probe failed")
        docker = self.transport.docker_exec("pwd", timeout=timeout, container=None)
        if docker.returncode != 0:
            raise RemoteOpsError(docker.stderr or docker.stdout or "docker probe failed")
        return {
            "status": "ok",
            "runner_mode": RUNNER_MODE,
            "host_stdout": host.stdout,
            "docker_stdout": docker.stdout,
        }

    def prepare(self, target: TargetSpec) -> None:
        timeout = self.transport.config.timeouts.get("probe", 15)
        mkdir_result = self.transport.host_exec(
            f"mkdir -p {_quote_remote(target.remote_root)}",
            timeout=timeout,
        )
        if mkdir_result.returncode != 0:
            raise RemoteOpsError(mkdir_result.stderr or mkdir_result.stdout or "remote mkdir failed")
        sync_result = self.transport.rsync_push(
            target.local_root,
            target.remote_root,
            excludes=set(target.sync_excludes),
            timeout=self.transport.config.timeouts.get("sync", 120),
        )
        if sync_result.returncode != 0:
            raise RemoteOpsError(sync_result.stderr or sync_result.stdout or "rsync failed")

    def run(
        self,
        target: TargetSpec,
        *,
        case: str | None,
        env_items: dict[str, str],
        skip_verify: bool,
        run_cmd: str | None,
        verify_cmd: str | None,
        run_timeout_s: int | None,
    ) -> dict:
        report = self._new_report(target, case)
        try:
            self._write_report(target, report)

            stage_specs: list[StageSpec] = []
            if target.gen_stage is not None:
                stage_specs.append(target.gen_stage)
            stage_specs.extend([target.build_clean_stage, target.build_stage, target.run_stage])
            if target.verify_stage is not None and not skip_verify:
                stage_specs.append(target.verify_stage)
            stage_specs.append(
                StageSpec(
                    name="normalize_output_perms",
                    executor=target.run_stage.executor,
                    command=(
                        "mkdir -p output && "
                        "find output -type d -exec chmod a+rx {} + && "
                        "find output -type f -exec chmod a+r {} +"
                    ),
                    timeout_s=self.transport.config.timeouts.get("collect", 120),
                )
            )

            for stage in stage_specs:
                if stage.command is None:
                    continue
                command = self._render_stage_command(
                    target,
                    stage,
                    case=case,
                    env_items=env_items,
                    run_cmd=run_cmd,
                    verify_cmd=verify_cmd,
                )
                timeout = run_timeout_s if stage.name == "run" and run_timeout_s is not None else stage.timeout_s
                result = self._execute_stage(stage, command, timeout=timeout)
                report["stages"].append(
                    {
                        "name": stage.name,
                        "executor": stage.executor,
                        "command": command,
                        "returncode": int(result.returncode),
                        "timed_out": bool(getattr(result, "timed_out", False) or int(result.returncode) == 124),
                        "stdout": result.stdout,
                        "stderr": result.stderr,
                        "started_at": result.started_at,
                        "finished_at": result.finished_at,
                    }
                )
                if result.returncode != 0:
                    report["status"] = "failed"
                    report["failure_kind"] = _stage_failure_kind(stage.name)
                    report["failed_stage"] = stage.name
                    self._write_report(target, report)
                    return report
                self._write_report(target, report)

            report["status"] = "passed"
            self._write_report(target, report)
            return report
        except RemoteReportWriteError as exc:
            self._record_report_write_failure(target, report, exc.result)
            raise

    def collect(self, target: TargetSpec, *, fetch_outputs: bool = True) -> dict:
        timeout = self.transport.config.timeouts.get("collect", 120)
        report_result = self.transport.scp_pull(target.remote_report_path, target.local_report_path, timeout=timeout)
        if report_result.returncode != 0:
            raise RemoteOpsError(report_result.stderr or report_result.stdout or "report pull failed")
        report = json.loads(target.local_report_path.read_text(encoding="utf-8"))
        if fetch_outputs:
            find_result = self.transport.host_exec(
                f"find {_quote_remote(target.remote_output_root)} -type f",
                timeout=timeout,
            )
            if find_result.returncode != 0:
                raise RemoteOpsError(find_result.stderr or find_result.stdout or "remote output listing failed")
            remote_paths = [line.strip() for line in find_result.stdout.splitlines() if line.strip()]
            for remote_path in remote_paths:
                relative_path = remote_path
                if not remote_path.startswith("/"):
                    remote_path = f"{target.remote_output_root.rstrip('/')}/{remote_path.lstrip('./')}"
                else:
                    relative_path = remote_path.removeprefix(f"{target.remote_output_root.rstrip('/')}/")
                if Path(remote_path).name == target.report_name:
                    continue
                local_path = target.local_output_root / relative_path
                pull_result = self.transport.scp_pull(remote_path, local_path, timeout=timeout)
                if pull_result.returncode != 0:
                    raise RemoteOpsError(pull_result.stderr or pull_result.stdout or f"failed to pull {remote_path}")
        _append_output_files(report, target.local_output_root)
        target.local_report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        return report

    def exec(self, command: str, *, executor: str, timeout_s: int | None = None) -> dict:
        timeout = timeout_s or self.transport.config.timeouts.get("run", 600)
        if executor == "docker":
            result = self.transport.docker_exec(command, timeout=timeout, container=None)
        else:
            result = self.transport.host_exec(command, timeout=timeout)
        return {
            "command": command,
            "executor": executor,
            "returncode": int(result.returncode),
            "timed_out": bool(getattr(result, "timed_out", False) or int(result.returncode) == 124),
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    def _new_report(self, target: TargetSpec, case: str | None) -> dict:
        return {
            "profile": target.profile,
            "target": f"{target.kind}/{target.name}",
            "selected_case": case,
            "remote_root": target.remote_root,
            "runner_mode": RUNNER_MODE,
            "status": "running",
            "failure_kind": None,
            "failed_stage": None,
            "stages": [],
        }

    def _write_report(self, target: TargetSpec, report: dict) -> None:
        self._write_local_report(target, report)
        self._push_remote_report(target)

    def _write_local_report(self, target: TargetSpec, report: dict) -> str:
        target.local_output_root.mkdir(parents=True, exist_ok=True)
        _append_output_files(report, target.local_output_root)
        payload = json.dumps(report, indent=2, sort_keys=True)
        target.local_report_path.write_text(payload, encoding="utf-8")
        return payload

    def _push_remote_report(self, target: TargetSpec) -> None:
        timeout = self.transport.config.timeouts.get("collect", 120)
        mkdir_result = self.transport.host_exec(
            f"mkdir -p {_quote_remote(target.remote_output_root)}",
            timeout=timeout,
        )
        if mkdir_result.returncode != 0:
            raise RemoteReportWriteError(mkdir_result)
        push_result = self.transport.scp_push(
            target.local_report_path,
            target.remote_report_path,
            timeout=timeout,
        )
        if push_result.returncode != 0:
            raise RemoteReportWriteError(push_result)

    def _record_report_write_failure(self, target: TargetSpec, report: dict, result) -> None:
        report["status"] = "failed"
        report["failure_kind"] = "transport"
        report["failed_stage"] = "report_write"
        report["report_write_error"] = {
            "returncode": int(result.returncode),
            "timed_out": bool(getattr(result, "timed_out", False) or int(result.returncode) == 124),
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
        self._write_local_report(target, report)

    def _render_stage_command(
        self,
        target: TargetSpec,
        stage: StageSpec,
        *,
        case: str | None,
        env_items: dict[str, str],
        run_cmd: str | None,
        verify_cmd: str | None,
    ) -> str:
        base_command = stage.command
        if stage.name == "run" and run_cmd:
            base_command = run_cmd
        elif stage.name == "verify" and verify_cmd:
            base_command = verify_cmd
        if base_command is None:
            raise RemoteOpsError(f"stage {stage.name} has no command")
        rendered = base_command.replace("{case}", case or "")
        exports = [
            f"export {key}={shlex.quote(value)}"
            for key, value in sorted(env_items.items())
        ]
        parts = [f"cd {_quote_remote(target.remote_root)}"]
        parts.extend(exports)
        parts.append(rendered)
        return " && ".join(parts)

    def _execute_stage(self, stage: StageSpec, command: str, *, timeout: int):
        started_at = _timestamp()
        if stage.executor == "docker":
            result = self.transport.docker_exec(command, timeout=timeout, container=None)
        elif stage.executor == "host":
            if stage.name.startswith("build"):
                result = self.transport.host_compile(command, timeout=timeout)
            else:
                result = self.transport.host_exec(command, timeout=timeout)
        else:
            raise RemoteOpsError(f"unsupported stage executor: {stage.executor}")
        setattr(result, "started_at", started_at)
        setattr(result, "finished_at", _timestamp())
        return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Shared SSH remote runner")
    parser.add_argument("--config", default=None)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--project-root", default=None)
    subparsers = parser.add_subparsers(dest="command", required=True)

    probe_parser = subparsers.add_parser("probe")
    probe_parser.set_defaults(needs_target=False)

    for name in ("prepare", "run", "collect", "cycle"):
        command_parser = subparsers.add_parser(name)
        command_parser.add_argument("kind", choices=sorted(TARGET_KINDS))
        command_parser.add_argument("name")
        command_parser.add_argument("--remote-suffix", default=None)
        if name in {"run", "cycle"}:
            command_parser.add_argument("--case", default=None)
            command_parser.add_argument("--run-cmd", default=None)
            command_parser.add_argument("--verify-cmd", default=None)
            command_parser.add_argument("--skip-verify", action="store_true")
            command_parser.add_argument("--env", action="append", default=[], type=parse_env_item)
            command_parser.add_argument("--run-timeout-s", type=int, default=None)
            command_parser.add_argument("--fetch-outputs", action="store_true")
        elif name == "collect":
            command_parser.add_argument("--fetch-outputs", action="store_true", default=True)

    exec_parser = subparsers.add_parser("exec")
    exec_parser.add_argument("--executor", choices=("host", "docker"), default="host")
    exec_parser.add_argument("--timeout-s", type=int, default=None)
    exec_parser.add_argument("--cmd", dest="command_text", default=None)
    exec_parser.add_argument("exec_command", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(_normalize_argv(list(argv or sys.argv[1:])))
    try:
        transport = build_transport(args.config)
        runner = RemoteRunner(transport)
        if args.command == "probe":
            print(json.dumps(runner.probe(), indent=2, sort_keys=True))
            return 0
        if args.command == "exec":
            command = args.command_text or " ".join(args.exec_command).strip()
            if not command:
                raise RemoteOpsError("exec requires a command")
            result = runner.exec(command, executor=args.executor, timeout_s=args.timeout_s)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["returncode"] == 0 else 1

        target = resolve_target(
            args.profile,
            args.kind,
            args.name,
            transport,
            project_root=args.project_root,
            remote_suffix=getattr(args, "remote_suffix", None),
        )

        if args.command == "prepare":
            runner.prepare(target)
            return 0
        if args.command == "collect":
            print(json.dumps(runner.collect(target, fetch_outputs=args.fetch_outputs), indent=2, sort_keys=True))
            return 0

        env_items = dict(getattr(args, "env", []))
        report = None
        if args.command == "run":
            report = runner.run(
                target,
                case=args.case,
                env_items=env_items,
                skip_verify=args.skip_verify,
                run_cmd=args.run_cmd,
                verify_cmd=args.verify_cmd,
                run_timeout_s=args.run_timeout_s,
            )
            if args.fetch_outputs:
                runner.collect(target, fetch_outputs=True)
        elif args.command == "cycle":
            runner.prepare(target)
            report = runner.run(
                target,
                case=args.case,
                env_items=env_items,
                skip_verify=args.skip_verify,
                run_cmd=args.run_cmd,
                verify_cmd=args.verify_cmd,
                run_timeout_s=args.run_timeout_s,
            )
            runner.collect(target, fetch_outputs=args.fetch_outputs)
        else:
            raise RemoteOpsError(f"unsupported command: {args.command}")

        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["status"] == "passed" else 1
    except (FileNotFoundError, KeyError, RemoteOpsError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
