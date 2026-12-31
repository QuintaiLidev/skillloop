"""Verify that installed dev lock satisfies the declared direct dependencies.

The dev environment contains all runtime dependencies at identical versions
(the release workflow separately compares environments). A stale lock whose
constraints no longer satisfy an input line fails here before deployment.
"""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def validate() -> None:
    checked = 0
    for source in ("requirements.in", "requirements-dev.in"):
        for raw_line in (ROOT / source).read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line == "-r requirements.in":
                continue
            req = Requirement(line)
            if req.marker is not None and not req.marker.evaluate():
                continue
            try:
                installed = version(req.name)
            except PackageNotFoundError as exc:
                raise RuntimeError(f"Lock missing declared dependency: {req.name}") from exc
            if installed not in req.specifier:
                raise RuntimeError(
                    f"Stale lock: {req.name}=={installed} does not satisfy {req.specifier}"
                )
            checked += 1
    if not checked:
        raise RuntimeError("No direct dependency declarations checked")
    print(f"{checked} direct dependency declarations satisfied.")


if __name__ == "__main__":
    validate()
