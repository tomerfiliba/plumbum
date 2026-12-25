from __future__ import annotations

import signal
import sys
import time
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

import plumbum
from plumbum._testtools import skip_on_windows
from plumbum.commands.base import BaseCommand, RedirectionError
from plumbum.commands.processes import ProcessTimedOut

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

    from plumbum.machines.base import BaseMachine, PopenWithAddons


@skip_on_windows
@pytest.mark.timeout(3)
def test_draining_stderr(generate_cmd, process_cmd):
    stdout, stderr = get_output_with_iter_lines(
        generate_cmd | process_cmd | process_cmd
    )
    expected_output = {f"generated {i}" for i in range(5000)}
    expected_output.update(f"consumed {i}" for i in range(5000))
    assert set(stderr) - expected_output == set()
    assert len(stderr) == 15000
    assert len(stdout) == 5000


@skip_on_windows
@pytest.mark.timeout(3)
def test_draining_stderr_with_stderr_redirect(tmp_path, generate_cmd, process_cmd):
    stdout, stderr = get_output_with_iter_lines(
        generate_cmd | (process_cmd >= str(tmp_path / "output.txt")) | process_cmd
    )
    expected_output = {f"generated {i}" for i in range(5000)}
    expected_output.update(f"consumed {i}" for i in range(5000))
    assert set(stderr) - expected_output == set()
    assert len(stderr) == 10000
    assert len(stdout) == 5000


@skip_on_windows
@pytest.mark.timeout(3)
def test_draining_stderr_with_stdout_redirect(tmp_path, generate_cmd, process_cmd):
    stdout, stderr = get_output_with_iter_lines(
        generate_cmd | process_cmd | process_cmd > str(tmp_path / "output.txt")
    )
    expected_output = {f"generated {i}" for i in range(5000)}
    expected_output.update(f"consumed {i}" for i in range(5000))
    assert set(stderr) - expected_output == set()
    assert len(stderr) == 15000
    assert len(stdout) == 0


@pytest.fixture
def generate_cmd(tmp_path):
    generate = tmp_path / "generate.py"
    generate.write_text(
        """\
import sys
for i in range(5000):
    print("generated", i, file=sys.stderr)
    print(i)
"""
    )
    return plumbum.local["python"][generate]


@pytest.fixture
def process_cmd(tmp_path):
    process = tmp_path / "process.py"
    process.write_text(
        """\
import sys
for line in sys.stdin:
    i = line.strip()
    print("consumed", i, file=sys.stderr)
    print(i)
"""
    )
    return plumbum.local["python"][process]


def get_output_with_iter_lines(cmd: BaseCommand) -> tuple[list[str], list[str]]:
    stderr, stdout = [], []
    proc = cmd.popen()
    for stdout_line, stderr_line in proc.iter_lines(retcode=[0, None]):
        if stderr_line:
            stderr.append(stderr_line)
        if stdout_line:
            stdout.append(stdout_line)
    proc.wait()
    return stdout, stderr


class _RecordingCommand(BaseCommand):
    """Test wrapper that records every process spawned by *cmd*."""

    def __init__(self, cmd: BaseCommand) -> None:
        self.cmd = cmd
        self.procs: list[PopenWithAddons[str]] = []

    def _get_encoding(self) -> str | None:
        return self.cmd._get_encoding()

    @property
    def machine(self) -> BaseMachine:
        return self.cmd.machine

    def formulate(self, level: int = 0, args: Sequence[Any] = ()) -> list[str]:
        return self.cmd.formulate(level, args)

    def popen(self, args: Sequence[Any] = (), **kwargs: Any) -> PopenWithAddons[str]:
        proc = self.cmd.popen(args, **kwargs)
        self.procs.append(proc)
        return proc


def _sleep_cmd(seconds: float = 10.0) -> BaseCommand:
    return plumbum.local[sys.executable]["-c", f"import time; time.sleep({seconds})"]


def _cat_cmd() -> BaseCommand:
    return plumbum.local[sys.executable][
        "-c", "import sys; sys.stdout.write(sys.stdin.read())"
    ]


def _force_cleanup(procs: Sequence[PopenWithAddons[Any]]) -> None:
    """Best-effort cleanup so a failing test leaves no leaked child processes."""
    for proc in procs:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None and not stream.closed:
                stream.close()


class TestPipelineLifecycle:
    def test_popen_cleans_up_source_on_downstream_failure(self, tmp_path):
        src = _RecordingCommand(_sleep_cmd())
        missing = plumbum.local[str(tmp_path / "does-not-exist-cmd")]

        start = time.monotonic()
        try:
            with pytest.raises(OSError):
                (src | missing).popen()

            assert time.monotonic() - start < 5
            assert len(src.procs) == 1
            srcproc = src.procs[0]
            assert srcproc.poll() is not None
            assert srcproc.stdout is not None
            assert srcproc.stdout.closed
            assert srcproc.stderr is not None
            assert srcproc.stderr.closed
            assert srcproc.stdin is not None
            assert srcproc.stdin.closed
        finally:
            _force_cleanup(src.procs)

    def test_popen_cleans_up_source_on_redirection_error(self, tmp_path):
        src = _RecordingCommand(_sleep_cmd())
        infile = tmp_path / "in.txt"
        infile.write_text("hello", encoding="utf-8")

        try:
            with pytest.raises(RedirectionError):
                (src | (_cat_cmd() < str(infile))).popen()

            assert len(src.procs) == 1
            srcproc = src.procs[0]
            assert srcproc.poll() is not None
            assert srcproc.stdout is not None
            assert srcproc.stdout.closed
            assert srcproc.stderr is not None
            assert srcproc.stderr.closed
            assert srcproc.stdin is not None
            assert srcproc.stdin.closed
        finally:
            _force_cleanup(src.procs)

    def test_popen_cleans_up_nested_upstream_stages_and_preserves_caller_stdin(
        self, tmp_path
    ):
        stage1 = _RecordingCommand(_sleep_cmd())
        stage2 = _RecordingCommand(_cat_cmd())
        missing = plumbum.local[str(tmp_path / "does-not-exist-cmd")]
        infile = tmp_path / "input.txt"
        infile.write_text("data", encoding="utf-8")

        start = time.monotonic()
        try:
            with infile.open("rb") as caller_stdin:
                with pytest.raises(OSError):
                    (stage1 | stage2 | missing).popen(stdin=caller_stdin)
                # Caller-owned stdin file must not be closed by pipeline cleanup.
                assert not caller_stdin.closed

            assert time.monotonic() - start < 5
            assert len(stage1.procs) == 1
            assert len(stage2.procs) == 1
            for proc in (stage1.procs[0], stage2.procs[0]):
                assert proc.poll() is not None
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        assert stream.closed
        finally:
            _force_cleanup([*stage1.procs, *stage2.procs])

    def test_popen_cleans_up_right_nested_stages_on_failure(self, tmp_path):
        stage1 = _RecordingCommand(_sleep_cmd())
        stage2 = _RecordingCommand(_cat_cmd())
        missing = plumbum.local[str(tmp_path / "does-not-exist-cmd")]

        start = time.monotonic()
        try:
            with pytest.raises(OSError):
                (stage1 | (stage2 | missing)).popen()

            assert time.monotonic() - start < 5
            assert len(stage1.procs) == 1
            assert len(stage2.procs) == 1
            for proc in (stage1.procs[0], stage2.procs[0]):
                assert proc.poll() is not None
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        assert stream.closed
        finally:
            _force_cleanup([*stage1.procs, *stage2.procs])

    @pytest.mark.parametrize("method", ["terminate", "kill", "send_signal"])
    def test_signal_methods_propagate_to_upstream_stages(self, method):
        proc = (_sleep_cmd() | _cat_cmd() | _cat_cmd()).popen()
        mid = proc.srcproc  # type: ignore[attr-defined]
        head = mid.srcproc
        head_calls = 0
        orig_method = getattr(head._proc, method)

        def count_call(*args: Any) -> None:
            nonlocal head_calls
            head_calls += 1
            orig_method(*args)

        setattr(head._proc, method, count_call)
        start = time.monotonic()
        try:
            if method == "send_signal":
                proc.send_signal(signal.SIGTERM)
            else:
                getattr(proc, method)()
            proc.wait()

            assert time.monotonic() - start < 5
            assert head_calls == 1
            assert proc.poll() is not None
            assert mid.poll() is not None
            assert head.poll() is not None
        finally:
            _force_cleanup([head, mid, proc])

    def test_signal_propagation_handles_already_exited_downstream_stage(self):
        exit_now = plumbum.local[sys.executable]["-c", "pass"]
        proc = (_sleep_cmd() | exit_now).popen()
        head = proc.srcproc  # type: ignore[attr-defined]
        start = time.monotonic()
        try:
            # Wait for the downstream stage to exit on its own while upstream sleeps.
            deadline = time.monotonic() + 5
            while proc._proc.returncode is None and time.monotonic() < deadline:  # type: ignore[attr-defined]
                assert proc.poll() is None
                time.sleep(0.02)
            assert proc._proc.returncode == 0  # type: ignore[attr-defined]
            assert proc.poll() is None
            assert head.poll() is None

            proc.terminate()
            proc.wait()

            assert time.monotonic() - start < 5
            assert proc.poll() is not None
            assert head.poll() is not None
        finally:
            _force_cleanup([head, proc])

    def test_context_manager_popen_terminate_propagates_to_upstream(self):
        start = time.monotonic()
        with (_sleep_cmd() | _cat_cmd()).popen() as p:
            p.terminate()
        assert time.monotonic() - start < 5
        assert p.poll() is not None

    def test_run_timeout_kills_upstream_stage(self):
        start = time.monotonic()
        with pytest.raises(ProcessTimedOut):
            (_sleep_cmd(10.0) | _cat_cmd()).run(timeout=0.3)
        assert time.monotonic() - start < 3.0

    def test_run_timeout_kills_slow_upstream_when_downstream_exits_early(self):
        exit_now = plumbum.local[sys.executable]["-c", "pass"]
        start = time.monotonic()
        with pytest.raises(ProcessTimedOut):
            (_sleep_cmd(10.0) | exit_now).run(timeout=0.3)
        assert time.monotonic() - start < 3.0

    def test_bgrun_exception_cleans_up_all_stages(self):
        start = time.monotonic()
        proc_ref: list[Any] = []
        head_terminates = 0

        def body() -> None:
            nonlocal head_terminates
            with (_sleep_cmd() | _cat_cmd() | _cat_cmd()).bgrun() as p:
                proc_ref.append(p)
                head = p.srcproc.srcproc  # type: ignore[attr-defined]
                orig_terminate = head._proc.terminate

                def count_terminate() -> None:
                    nonlocal head_terminates
                    head_terminates += 1
                    orig_terminate()

                head._proc.terminate = count_terminate
                raise RuntimeError("boom")

        try:
            with pytest.raises(RuntimeError, match="boom"):
                body()

            assert time.monotonic() - start < 5
            assert head_terminates == 1
            p = proc_ref[0]
            mid = p.srcproc
            head = mid.srcproc
            for stage in (head, mid, p):
                assert stage.poll() is not None
                for stream in (stage.stdin, stage.stdout, stage.stderr):
                    if stream is not None:
                        assert stream.closed
        finally:
            if proc_ref:
                p = proc_ref[0]
                _force_cleanup([p.srcproc.srcproc, p.srcproc, p])

    def test_bgrun_normal_pipeline_run_succeeds(self):
        echo = plumbum.local[sys.executable]["-c", "print('hello')"]
        with (echo | _cat_cmd()).bgrun() as p:
            rc, out, _err = p.run()
        assert rc == 0
        assert out.strip() == "hello"
        assert p.poll() == 0
        assert p.srcproc.poll() == 0  # type: ignore[attr-defined]

    def test_bgrun_exception_handles_plain_mock_proc_without_looping(self, mocker):
        fake_proc = Mock()
        fake_proc.poll.return_value = 0
        cmd = plumbum.local[sys.executable]
        mocker.patch.object(type(cmd), "popen", return_value=fake_proc)

        with pytest.raises(RuntimeError, match="boom"), cmd.bgrun():
            raise RuntimeError("boom")

        fake_proc.stdin.close.assert_called_once()
        fake_proc.stdout.close.assert_called_once()
        fake_proc.stderr.close.assert_called_once()
