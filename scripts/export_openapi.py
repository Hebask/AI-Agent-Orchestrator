import json
from pathlib import Path

import yaml
from openapi_spec_validator import validate

from app.main import app

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    schema = app.openapi()
    validate(schema)
    (ROOT / "openapi.json").write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    (ROOT / "docs/openapi.yaml").write_text(
        yaml.safe_dump(schema, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
