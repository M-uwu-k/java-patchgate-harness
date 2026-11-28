from collections.abc import Iterator
import difflib
from hashlib import sha256
from itertools import chain
import os
from pathlib import Path
import stat

from .cases import Case, Edit, HarnessError, java_path

TOTAL_BYTES = 512 * 1024
MAX_FILES = 150
MAX_EDIT_CHARS = 6000
MAX_DIFF_LINES = 80


def is_link(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def source_files(root: Path) -> Iterator[Path]:
    for name in ("src/main/java", "src/test/java"):
        tree = root
        for part in name.split("/"):
            tree = tree / part
            if not tree.exists() or is_link(tree) or not tree.is_dir():
                raise HarnessError(f"Expected an ordinary source directory: {name}")
        for directory, subdirs, files in os.walk(tree, followlinks=False):
            folder = Path(directory)
            for subdir in subdirs:
                if is_link(folder / subdir):
                    raise HarnessError("Linked source directories are outside the snapshot scope.")
            for file in files:
                if file.endswith(".java"):
                    yield folder / file


class Workspace:
    def __init__(self, case: Case):
        self.editable = frozenset(case.editable_files)
        self._original = self._capture(case.project)
        self._hidden = self._capture_hidden(case)
        self._edits: dict[str, bytes] = {}
        missing = self.editable - self._original.keys()
        if missing:
            raise HarnessError(f"Editable source missing: {', '.join(sorted(missing))}")

    @staticmethod
    def _capture(root: Path) -> dict[str, bytes]:
        files: dict[str, bytes] = {}
        remaining = TOTAL_BYTES
        try:
            for entry in chain((root / "pom.xml",), source_files(root)):
                label = entry.relative_to(root).as_posix()
                if label != "pom.xml":
                    java_path(label)
                if len(files) >= MAX_FILES or is_link(entry) or not entry.is_file():
                    raise HarnessError("Snapshot contains too many files or a linked/non-regular file.")
                with entry.open("rb") as stream:
                    contents = stream.read(remaining + 1)
                remaining -= len(contents)
                if remaining < 0:
                    raise HarnessError("Snapshot exceeds 512 KiB.")
                files[label] = contents
        except OSError as exc:
            raise HarnessError(f"Cannot snapshot the project: {exc.strerror}") from exc
        return files


    def _capture_hidden(self, case: Case) -> dict[str, bytes]:
        if not case.hidden_tests:
            return {}
        if case.hidden_root is None:
            raise HarnessError("Hidden test directory is missing.")
        occupied = {label.casefold() for label in self._original}
        remaining = TOTAL_BYTES - sum(map(len, self._original.values()))
        hidden: dict[str, bytes] = {}
        try:
            for label in case.hidden_tests:
                if label.casefold() in occupied or len(self._original) + len(hidden) >= MAX_FILES:
                    raise HarnessError("Hidden test collides with a visible file or exceeds the snapshot limit.")
                path = case.hidden_root
                for part in ("", *label.split("/")):
                    if part:
                        path = path / part
                    if is_link(path):
                        raise HarnessError("Linked hidden test paths are outside the snapshot scope.")
                if not path.is_file():
                    raise HarnessError("Expected an ordinary hidden test file.")
                with path.open("rb") as stream:
                    body = stream.read(remaining + 1)
                remaining -= len(body)
                if remaining < 0:
                    raise HarnessError("Snapshot including hidden tests exceeds 512 KiB.")
                hidden[label] = body
        except OSError as exc:
            raise HarnessError("Cannot read the configured hidden tests.") from exc
        return hidden

    def fingerprint(self) -> str:
        digest = sha256()
        for path, content in sorted((self._original | self._hidden).items()):
            digest.update(path.encode("utf-8") + b"\0" + len(content).to_bytes(8, "big"))
            digest.update(content)
        return digest.hexdigest()

    def materialize(self, destination: Path, *, baseline: bool = False, include_hidden: bool = False) -> None:
        destination.mkdir()
        files = self._original | self._hidden if include_hidden else self._original
        for label, original in files.items():
            output = destination / label
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(original if baseline else self._edits.get(label, original))

    def list_sources(self) -> list[str]:
        return sorted(self._original.keys() - {"pom.xml"})

    def read(self, path: str, first_line: int, last_line: int) -> dict:
        path = java_path(path)
        if path not in self._original:
            raise HarnessError("File is outside the source snapshot.")
        if (type(first_line) is not int or type(last_line) is not int or first_line < 1
                or last_line < first_line or last_line - first_line >= 100):
            raise HarnessError("Select a range of at most 100 lines.")
        try:
            text = self._edits.get(path, self._original[path]).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HarnessError("Source must be UTF-8.") from exc
        lines = text.splitlines()
        return {"path": path, "first_line": first_line, "total_lines": len(lines),
                "text": "\n".join(lines[first_line - 1:last_line])[:9000]}

    def search(self, query: str) -> dict:
        if not isinstance(query, str) or not query.strip() or len(query) > 120 or len(query.splitlines()) != 1:
            raise HarnessError("Provide one literal search string up to 120 characters.")
        results: list[dict] = []
        for path in self.list_sources():
            text = self._edits.get(path, self._original[path]).decode("utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                offset = line.find(query)
                if offset >= 0:
                    if len(results) == 20:
                        return {"matches": results, "truncated": True}
                    start = max(0, offset - 70)
                    results.append({"path": path, "line": number, "text": line[start:start + 240]})
        return {"matches": results, "truncated": False}

    def replace(self, edit: Edit) -> None:
        path = java_path(edit.path)
        if path not in self.editable:
            raise HarnessError("Only explicitly editable production Java files can change.")
        if (not isinstance(edit.before, str) or not isinstance(edit.after, str)
                or not edit.before or edit.before == edit.after
                or max(len(edit.before), len(edit.after)) > MAX_EDIT_CHARS
                or "\x00" in edit.before or "\x00" in edit.after):
            raise HarnessError("Submit a nonempty, bounded, exact replacement.")
        current = self._edits.get(path, self._original[path])
        before, after = edit.before, edit.after
        if b"\r\n" in current and b"\n" not in current.replace(b"\r\n", b""):
            before, after = (text.replace("\r\n", "\n").replace("\n", "\r\n")
                             for text in (before, after))
        before_bytes, after_bytes = before.encode("utf-8"), after.encode("utf-8")
        if current.count(before_bytes) != 1:
            raise HarnessError("The original text must occur exactly once in this file.")
        candidate = current.replace(before_bytes, after_bytes, 1)
        if candidate == self._original[path]:
            self._edits.pop(path, None)
            return
        other_bytes = sum(len(self._edits.get(key, value))
                          for key, value in self._original.items() if key != path)
        if other_bytes + len(candidate) + sum(map(len, self._hidden.values())) > TOTAL_BYTES:
            raise HarnessError("Candidate exceeds 512 KiB.")
        self._edits[path] = candidate
        try:
            self.patch()
        except HarnessError:
            if current == self._original[path]:
                self._edits.pop(path)
            else:
                self._edits[path] = current
            raise

    def patch(self) -> bytes:
        patch: list[bytes] = []
        changes = 0
        for path, candidate in sorted(self._edits.items()):
            original = self._original[path]
            patch.append(f"diff --git a/{path} b/{path}\n".encode())
            for index, line in enumerate(difflib.diff_bytes(
                difflib.unified_diff, _lines(original), _lines(candidate),
                f"a/{path}".encode(), f"b/{path}".encode()
            )):
                if index > 1 and line.startswith((b"+", b"-")):
                    changes += 1
                if line.endswith(b"\n"):
                    patch.append(line)
                else:
                    patch.extend((line, b"\n\\ No newline at end of file\n"))
        if changes > MAX_DIFF_LINES:
            raise HarnessError("Patch exceeds 80 added/deleted lines.")
        return b"".join(patch)


def _lines(source: bytes) -> list[bytes]:
    parts = source.split(b"\n")
    return [part + b"\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
