import os
from pathlib import Path

from .cases import HarnessError

MODEL_KEYS = {"OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"}


def model_settings(env_file: Path | None = None) -> dict[str, str]:
    """Read only model settings without altering the process environment."""
    path = env_file if env_file is not None else Path(".env")
    result: dict[str, str] = {}
    if env_file is not None or path.exists():
        try:
            with path.open(encoding="utf-8-sig") as stream:
                content = stream.read(32_769)
        except (OSError, UnicodeError) as exc:
            raise HarnessError("Cannot read the model configuration file.") from exc
        if len(content) > 32_768:
            raise HarnessError("Model configuration file exceeds the size limit.")
        for number, raw in enumerate(content.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key = key.removeprefix("export ").strip()
            if key not in MODEL_KEYS:
                continue
            value = value.strip()
            if not separator or (value[:1] in {"'", '"'} and
                                 (len(value) < 2 or value[-1] != value[0])):
                raise HarnessError(f"Invalid model configuration on line {number}.")
            if value[:1] in {"'", '"'}:
                value = value[1:-1]
            result[key] = value
    for key in MODEL_KEYS:
        if key in os.environ:
            result[key] = os.environ[key]
    return result
