"""Pair once and check enrollment. Execution adapters arrive in the dispatch phase."""

import argparse
import getpass
import json
import os
from pathlib import Path
import platform
import stat
import sys
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from uuid import UUID, uuid4

def _playwright_available():
    try:
        from .playwright_agent import discover
        return discover()["playwright_installed"]
    except Exception:
        return False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def origin(value):
    url = urlsplit(value)
    if (
        url.scheme not in ("https", "http")
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in ("", "/")
    ):
        raise ValueError(
            "Use the BugNuke HTTP(S) origin without a path or credentials."
        )
    if url.scheme == "http" and url.hostname not in ("127.0.0.1", "localhost", "::1") and os.environ.get("BUGNUKE_ALLOW_INSECURE_REMOTE_HTTP") != "1":
        raise ValueError("Remote runner connections require HTTPS.")
    return value.rstrip("/")


def call(base, path, body, credential=None, *, timeout=15):
    headers = {"Content-Type": "application/json"}
    if credential:
        headers["Authorization"] = "Bearer " + credential
    try:
        with build_opener(NoRedirect()).open(
            Request(
                origin(base) + path,
                data=json.dumps(body).encode(),
                headers=headers,
                method="POST",
            ),
            timeout=timeout,
        ) as response:
            return json.load(response)
    except HTTPError as error:
        # Never echo response bodies, request headers or credentials to logs.
        raise RuntimeError(
            f"BugNuke returned HTTP {error.code}. Check enrollment with a maintainer."
        ) from None
    except (URLError, TimeoutError):
        raise RuntimeError(
            "Could not reach BugNuke. Enrollment files were retained."
        ) from None


def private_directory(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or (os.name != "nt" and info.st_uid != os.getuid())
        or (os.name != "nt" and stat.S_IMODE(info.st_mode) != 0o700)
    ):
        raise ValueError(
            "Runner state directory must be owned by you and have mode 0700."
        )


def save_config(folder, data):
    private_directory(folder)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(
        folder / "identity.json",
        os.O_CREAT | os.O_EXCL | os.O_WRONLY | nofollow,
        0o600,
    )
    with os.fdopen(fd, "w") as file:
        json.dump(data, file)
        file.flush()
        os.fsync(file.fileno())
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(folder, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def load_config(folder):
    private_directory(folder)
    if (folder / "identity.json").is_symlink():
        raise ValueError("Runner identity cannot be a symbolic link.")
    fd = os.open(folder / "identity.json", os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd) as file:
        info = os.fstat(file.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or (os.name != "nt" and info.st_uid != os.getuid())
            or (os.name != "nt" and stat.S_IMODE(info.st_mode) != 0o600)
        ):
            raise ValueError("Runner identity must be owned by you and have mode 0600.")
        data = json.load(file)
    origin(data["server"])
    UUID(data["project"])
    UUID(data["runner_id"])
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path.home() / ".local" / "state" / "bugnuke-runner",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    pair = sub.add_parser("pair")
    pair.add_argument("--server", required=True, type=origin)
    pair.add_argument("--project", required=True, type=UUID)
    pair.add_argument("--name", default="Linux fixture runner")
    sub.add_parser("hello")
    sub.add_parser("fixture-once")
    args = parser.parse_args()
    if platform.system() not in {"Linux", "Windows"}:
        raise ValueError("This runner client supports Linux and Windows enrollment.")
    runner_platform = "linux" if platform.system() == "Linux" else "windows"
    if args.command == "pair":
        private_directory(args.state_dir)
        if (args.state_dir / "identity.json").exists():
            raise ValueError(
                "This state directory is already paired. Use hello to reconnect."
            )
        result = call(
            args.server,
            f"/api/v1/projects/{args.project}/runners/pair",
            {
                "token": getpass.getpass("One-time pairing token: "),
                "instance_id": str(uuid4()),
                "name": args.name,
                "protocol": 1,
                "platform": runner_platform,
            },
        )
        save_config(
            args.state_dir,
            {**result, "server": args.server, "project": str(args.project)},
        )
        print(
            "Paired. Credential saved privately. Execution is not enabled in this milestone."
        )
    elif args.command == "fixture-once":
        from .fixture import run_once

        print(
            "Synthetic fixture:",
            run_once(args.state_dir, load_config(args.state_dir), call),
        )
    else:
        data = load_config(args.state_dir)
        response = call(
            data["server"],
            f'/api/v1/projects/{data["project"]}/runners/{data["runner_id"]}/hello',
            {"protocol": 1, "platform": runner_platform, "capabilities": ["fixture_noop", "playwright"] if _playwright_available() else ["fixture_noop"]},
            data["credential"],
        )
        print(
            "Runner enrollment:",
            response["status"],
            "· execution enabled:",
            response["execution_enabled"],
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
