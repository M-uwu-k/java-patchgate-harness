from dataclasses import asdict, dataclass
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic
from uuid import uuid4
from xml.etree import ElementTree

from .cases import HarnessError
from .workspace import Workspace, is_link

MAX_LOG_BYTES = 96_000
MAX_XML_BYTES = 2_000_000
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


@dataclass(frozen=True)
class Suite:
    tests: dict[str, str]
    exit_code: int
    duration_ms: int
    error: str | None = None

    def trace_data(self) -> dict:
        return asdict(self)


class Maven:
    def __init__(self, runner: str, timeout: int, image: str):
        self.runner = runner
        self.timeout = timeout
        self.image = image
        program = "docker" if runner == "docker" else "mvn"
        executable = shutil.which(program)
        if executable is None:
            raise HarnessError(f"{program} is required on PATH.")
        self.executable = executable

    def test(self, workspace: Workspace, log_path: Path, *, baseline: bool = False,
             include_hidden: bool = False) -> Suite:
        started = monotonic()
        timed_out = False
        with TemporaryDirectory(prefix="java-patchgate-harness-") as scratch:
            root = Path(scratch)
            project = root / "source"
            workspace.materialize(project, baseline=baseline, include_hidden=include_hidden)
            container = None
            if self.runner == "docker":
                reports = root / "reports"
                reports.mkdir()
                container = "java-patchgate-harness-" + uuid4().hex
                command = self._docker_command(container, project, reports)
                cwd = root
            else:
                reports = project / "target" / "surefire-reports"
                command = [self.executable, "-o", "-B", "-ntp", "-Dstyle.color=never", "test"]
                cwd = project

            with TemporaryFile() as output:
                try:
                    process = subprocess.Popen(command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                               stdin=subprocess.DEVNULL, env=_build_env(), shell=False,
                                               start_new_session=os.name != "nt",
                                               creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
                    try:
                        code = process.wait(timeout=self.timeout)
                    except subprocess.TimeoutExpired:
                        timed_out = True
                        if container:
                            self._remove_container(container)
                        _kill_group(process)
                        code = -1
                except OSError as exc:
                    raise HarnessError(f"Could not start the test runner: {exc.strerror}") from exc
                finally:
                    output.seek(0, os.SEEK_END)
                    size = output.tell()
                    output.seek(max(0, size - MAX_LOG_BYTES))
                    log = ANSI.sub("", output.read(MAX_LOG_BYTES).decode("utf-8", errors="replace"))
                    if size > MAX_LOG_BYTES:
                        log = "… earlier build output omitted …\n" + log
                    log_path.write_text(log, encoding="utf-8")
            duration = round((monotonic() - started) * 1000)
            if timed_out:
                return Suite({}, code, duration, f"Test runner timed out after {self.timeout}s.")
            try:
                tests = read_surefire(reports)
            except HarnessError as exc:
                return Suite({}, code, duration, str(exc))
            if code != 0 and (code != 1 or not any(value in {"failed", "error"} for value in tests.values())):
                return Suite(tests, code, duration, "Maven failed independently of the reported test assertions.")
            return Suite(tests, code, duration)

    def _docker_command(self, name: str, project: Path, reports: Path) -> list[str]:
        project_mount = f"type=bind,source={project},target=/input,readonly"
        report_mount = f"type=bind,source={reports},target=/reports"
        user = "1000:1000" if os.name == "nt" else f"{os.getuid()}:{os.getgid()}"
        if user.startswith("0:"):
            reports.chmod(0o777)
            user = "1000:1000"
        return [self.executable, "run", "--rm", "--pull", "never", "--name", name, "--network", "none",
                "--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m",
                "--memory", "768m", "--cpus", "2", "--pids-limit", "192",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--user", user, "--mount", project_mount, "--mount", report_mount, self.image]

    def _remove_container(self, name: str) -> None:
        try:
            subprocess.run([self.executable, "rm", "-f", name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=12, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass


def _build_env() -> dict[str, str]:
    allowed = {
        "PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT",
        "JAVA_HOME", "MAVEN_HOME", "M2_HOME", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA",
        "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "DOCKER_CERT_PATH",
        "DOCKER_TLS_VERIFY", "XDG_RUNTIME_DIR", "LANG", "LC_ALL",
    }
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


def _kill_group(process: subprocess.Popen) -> None:
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.kill()
    process.wait(timeout=8)


def read_surefire(report_dir: Path) -> dict[str, str]:
    tests: dict[str, str] = {}
    remaining = MAX_XML_BYTES
    paths = sorted(report_dir.glob("TEST-*.xml"))
    if not 1 <= len(paths) <= 150:
        raise HarnessError("Missing or excessive Surefire XML reports. Read the Maven log.")
    try:
        if is_link(report_dir) or is_link(report_dir.parent):
            raise HarnessError("Report directory is a link.")
        for path in paths:
            if is_link(path) or not path.is_file():
                raise HarnessError("Unexpected report type.")
            with path.open("rb") as stream:
                contents = stream.read(remaining + 1)
            remaining -= len(contents)
            if remaining < 0 or b"<!DOCTYPE" in contents.upper():
                raise HarnessError("Invalid or oversized Surefire XML reports.")
            suite = ElementTree.fromstring(contents)
            if suite.tag != "testsuite":
                raise HarnessError("Unexpected Surefire XML structure.")
            for case in suite.findall("testcase"):
                key = f'{case.attrib["classname"]}#{case.attrib["name"]}'
                if key in tests:
                    raise HarnessError(f"Duplicate Surefire test identifier: {key}")
                tests[key] = (
                    "error" if case.find("error") is not None else
                    "failed" if case.find("failure") is not None else
                    "skipped" if case.find("skipped") is not None else "passed"
                )
    except (OSError, ElementTree.ParseError, KeyError) as exc:
        raise HarnessError("Could not parse Surefire XML reports.") from exc
    if not tests:
        raise HarnessError("Surefire did not report any test cases.")
    return tests
