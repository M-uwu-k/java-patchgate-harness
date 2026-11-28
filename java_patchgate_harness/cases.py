from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PORTABLE_PATH = re.compile(r"[A-Za-z0-9_.$/-]+")
CASE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


class HarnessError(Exception):
    """A task, tool request, or run could not be completed as specified."""


def java_path(value: object) -> str:
    if not isinstance(value, str) or len(value) > 240 or not PORTABLE_PATH.fullmatch(value):
        raise HarnessError("Use a portable relative Java source path.")
    path = PurePosixPath(value)
    if (path.as_posix() != value or path.is_absolute() or ".." in path.parts
            or path.suffix != ".java"):
        raise HarnessError("Use a portable relative Java source path.")
    return value


@dataclass(frozen=True)
class Edit:
    path: str
    before: str
    after: str


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    issue: str
    project: Path
    expected_failures: tuple[str, ...]
    editable_files: tuple[str, ...]
    scripted_edit: Edit | None = None
    built_in: bool = False
    hidden_root: Path | None = None
    hidden_tests: tuple[str, ...] = ()
    hidden_expected_failures: tuple[str, ...] = ()

    @property
    def all_expected_failures(self) -> tuple[str, ...]:
        return self.expected_failures + self.hidden_expected_failures


def load_case(path: Path, *, built_in: bool = False) -> Case:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        case_id, title, issue, project = (data[key] for key in ("id", "title", "issue", "project"))
        editable = data["editable_files"]
        expected = _test_ids(data["expected_failures"], required=True)
        hidden_expected = _test_ids(data.get("hidden_expected_failures", []), required=False)
        hidden = data.get("hidden_tests", [])
        if not isinstance(case_id, str) or not CASE_ID.fullmatch(case_id):
            raise HarnessError("Invalid case id.")
        for text, limit in ((title, 200), (issue, 3000), (project, 1024)):
            if not isinstance(text, str) or not text.strip() or len(text) > limit:
                raise HarnessError("Invalid title, issue, or project path.")
        if not isinstance(editable, list) or not 1 <= len(editable) <= 12:
            raise HarnessError("Provide 1 to 12 editable files.")
        paths = tuple(java_path(item) for item in editable)
        if len(set(paths)) != len(paths) or not all(item.startswith("src/main/java/") for item in paths):
            raise HarnessError("Editable paths must be unique production Java files.")
        if not isinstance(hidden, list) or len(hidden) > 20:
            raise HarnessError("Provide no more than 20 hidden Java test files.")
        hidden_paths = tuple(java_path(item) for item in hidden)
        if (not all(item.startswith("src/test/java/") for item in hidden_paths)
                or len({item.casefold() for item in hidden_paths}) != len(hidden_paths)):
            raise HarnessError("Hidden files must be unique test Java paths.")
        if set(expected).intersection(hidden_expected) or (hidden_expected and not hidden_paths):
            raise HarnessError("Hidden expected failures must be separate and have hidden test files.")
        edit = Edit(**data["scripted_edit"]) if built_in else None
        project_root = (path.parent / project).resolve(strict=True)
        if not project_root.is_dir():
            raise HarnessError("Project must be a directory.")
        return Case(case_id, title, issue, project_root, expected, paths, edit, built_in,
                    path.resolve().parent / "hidden" if hidden_paths else None, hidden_paths, hidden_expected)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HarnessError(f"Cannot load case {path.name}: {exc}") from exc


def _test_ids(values: object, *, required: bool) -> tuple[str, ...]:
    if (not isinstance(values, list) or not int(required) <= len(values) <= 20
            or any(not isinstance(item, str) or item.count("#") != 1
                   or not all(item.split("#")) or len(item) > 250 for item in values)
            or len(set(values)) != len(values)):
        raise HarnessError("Provide unique expected failures as classname#method.")
    return tuple(values)


def built_in_cases() -> list[Case]:
    return [load_case(path, built_in=True) for path in sorted(FIXTURES.glob("*/case.json"))]
