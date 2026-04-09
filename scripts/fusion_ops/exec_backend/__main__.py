"""CLI for exec_backend.

Usage:
    python -m scripts.fusion_ops.exec_backend compile "cmake .. && make -j"
    python -m scripts.fusion_ops.exec_backend execute "./build/my_op"
    python -m scripts.fusion_ops.exec_backend verify "python3 verify.py"
    python -m scripts.fusion_ops.exec_backend sync ./local /tmp/remote
    python -m scripts.fusion_ops.exec_backend sync-file ./f.cpp /tmp/f.cpp
    python -m scripts.fusion_ops.exec_backend fetch /tmp/out.bin ./out.bin
    python -m scripts.fusion_ops.exec_backend health
"""

import argparse
import sys

from scripts.fusion_ops.exec_backend import create_backend


def main():
    parser = argparse.ArgumentParser(description="Exec backend CLI")
    parser.add_argument("--config", help="Path to config JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    # compile
    p = sub.add_parser("compile", help="Build with CANN env")
    p.add_argument("cmd")
    p.add_argument("--timeout", type=int, default=180)

    # execute
    p = sub.add_parser("execute", help="Run on NPU device")
    p.add_argument("cmd")
    p.add_argument("--timeout", type=int, default=60)

    # verify
    p = sub.add_parser("verify", help="Run verification")
    p.add_argument("cmd")
    p.add_argument("--timeout", type=int, default=60)

    # sync
    p = sub.add_parser("sync", help="Upload directory")
    p.add_argument("local_dir")
    p.add_argument("remote_dir")

    # sync-file
    p = sub.add_parser("sync-file", help="Upload single file")
    p.add_argument("local_path")
    p.add_argument("remote_path")

    # fetch
    p = sub.add_parser("fetch", help="Download file")
    p.add_argument("remote_path")
    p.add_argument("local_path")

    # health
    sub.add_parser("health", help="Check backend status")

    args = parser.parse_args()
    backend = create_backend(config_path=args.config if hasattr(args, "config") else None)

    if args.command == "compile":
        r = backend.compile(args.cmd, timeout=args.timeout)
        _output(r)
    elif args.command == "execute":
        r = backend.execute(args.cmd, timeout=args.timeout)
        _output(r)
    elif args.command == "verify":
        r = backend.verify(args.cmd, timeout=args.timeout)
        _output(r)
    elif args.command == "sync":
        backend.sync(args.local_dir, args.remote_dir)
        print(f"OK: synced {args.local_dir} -> {args.remote_dir}")
    elif args.command == "sync-file":
        backend.sync_file(args.local_path, args.remote_path)
        print(f"OK: {args.local_path} -> {args.remote_path}")
    elif args.command == "fetch":
        backend.fetch(args.remote_path, args.local_path)
        print(f"OK: {args.remote_path} -> {args.local_path}")
    elif args.command == "health":
        ok = backend.health_check()
        print(f"{'OK' if ok else 'FAIL'}: {type(backend).__name__}")
        sys.exit(0 if ok else 1)


def _output(result):
    import sys
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
