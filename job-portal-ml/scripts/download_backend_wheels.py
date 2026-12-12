"""Download pinned Linux wheels using the host network for an offline Docker build."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


def docker_architecture(parser):
    platform = os.getenv("DOCKER_DEFAULT_PLATFORM")
    if platform:
        return platform.split("/")[1] if "/" in platform else platform
    result = subprocess.run(
        ["docker", "info", "--format", "{{.Architecture}}"],
        capture_output=True,
        text=True,
        check=True,
    )
    architecture = {"x86_64": "amd64", "aarch64": "arm64"}.get(result.stdout.strip(), result.stdout.strip())
    if architecture not in {"amd64", "arm64"}:
        parser.error(f"Unsupported Docker architecture: {architecture}")
    return architecture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=["amd64", "arm64"], help="Override the Docker engine architecture.")
    args = parser.parse_args()
    try:
        architecture = args.arch or docker_architecture(parser)
    except (OSError, subprocess.CalledProcessError):
        parser.error("Start Docker Desktop or pass --arch amd64 or --arch arm64.")
    if architecture not in {"amd64", "arm64"}:
        parser.error(f"Unsupported Docker platform: {architecture}")

    backend = Path(__file__).resolve().parents[1] / "backend"
    destination = backend / "wheelhouse" / architecture
    destination.mkdir(parents=True, exist_ok=True)
    wheel_arch = "x86_64" if architecture == "amd64" else "aarch64"
    platforms = [f"manylinux_2_{minor}_{wheel_arch}" for minor in range(41, 16, -1)]
    platforms.append(f"manylinux2014_{wheel_arch}")
    command = [
        sys.executable, "-m", "pip", "download", "--disable-pip-version-check", "--no-deps",
        "--only-binary=:all:", "--python-version", "3.12", "--implementation", "cp", "--abi", "cp312",
        "--timeout", "120", "--retries", "10", "--dest", str(destination),
        "--requirement", str(backend / "requirements.txt"),
    ]
    for platform in platforms:
        command.extend(("--platform", platform))
    subprocess.run(command, check=True)
    print(f"Wheelhouse ready for linux/{architecture}.")


if __name__ == "__main__":
    main()
