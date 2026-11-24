"""Write the OpenAPI spec to ``api/openapi.yaml`` (the contract the iOS client is generated from).

uv run python -m app.export_openapi          # rewrite the file
uv run python -m app.export_openapi --check  # exit 1 if the committed file is stale
"""

import argparse
import sys
from pathlib import Path

import yaml

from app.main import create_app
from app.settings import Settings

SPEC_PATH = Path(__file__).resolve().parents[2] / "api" / "openapi.yaml"
HEADER = "# Generated from the FastAPI app by `uv run python -m app.export_openapi`. Do not edit.\n"


def render_spec() -> str:
    spec = create_app(Settings()).openapi()
    body = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=100)  # pyright: ignore[reportUnknownMemberType]
    return HEADER + body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export the OpenAPI spec.")
    parser.add_argument("--check", action="store_true", help="fail if the spec is out of date")
    parser.add_argument("--output", type=Path, default=SPEC_PATH)
    args = parser.parse_args(argv)
    output: Path = args.output

    spec = render_spec()
    if args.check:
        if not output.is_file() or output.read_text() != spec:
            print(f"{output} is stale. Run: uv run python -m app.export_openapi", file=sys.stderr)
            return 1
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(spec)
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
