from __future__ import annotations

import ast
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Exercise:
    directory: Path
    scripts: tuple[Path, ...]

    @property
    def label(self) -> str:
        return self.directory.name.replace("_", " ").capitalize()


def discover_exercises(root: Path) -> list[Exercise]:
    exercises = []
    for directory in root.iterdir():
        if not directory.is_dir() or not directory.name.lower().startswith("exercise"):
            continue
        scripts = sorted(directory.glob("*_activity.py"))
        if not scripts:
            scripts = sorted(directory.glob("*.py"))
        if scripts:
            exercises.append(Exercise(directory, tuple(scripts)))

    def sort_key(exercise: Exercise) -> tuple[int, str]:
        suffix = exercise.directory.name.lower().removeprefix("exercise").strip("_ -")
        return (int(suffix) if suffix.isdigit() else sys.maxsize, exercise.directory.name)

    return sorted(exercises, key=sort_key)


def public_functions(script: Path) -> set[str]:
    try:
        tree = ast.parse(script.read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError, UnicodeError):
        return set()
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


class ProcessRun:
    def __init__(self, command: list[str], cwd: Path, max_output: int = 200_000) -> None:
        self.command = command
        self.cwd = cwd
        self.started_at = time.monotonic()
        self.finished_at: float | None = None
        self.returncode: int | None = None
        self.cancel_requested = False
        self._lock = threading.RLock()
        self._output: deque[str] = deque()
        self._size = 0
        self._max_output = max_output
        self._truncated = False
        self._status = "Running"
        self._input: queue.Queue[str | None] = queue.Queue(maxsize=20)
        self._record("START", subprocess.list2cmdline(command))
        self._record("CWD", str(cwd))
        environment = os.environ.copy()
        environment.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        self.process = subprocess.Popen(
            command,
            cwd=cwd,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            **options,
        )
        self._reader = threading.Thread(target=self._read_output, daemon=True)
        self._reader.start()
        threading.Thread(target=self._write_input, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()

    def _append(self, text: str) -> None:
        with self._lock:
            self._output.append(text)
            self._size += len(text)
            while self._size > self._max_output and self._output:
                self._size -= len(self._output.popleft())
                self._truncated = True

    def _record(self, category: str, message: str) -> None:
        self._append(f"\n[{datetime.now():%H:%M:%S}] {category} | {message}\n")

    def _read_output(self) -> None:
        import codecs

        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while chunk := os.read(self.process.stdout.fileno(), 4096):
                self._append(decoder.decode(chunk))
            self._append(decoder.decode(b"", final=True))
        except OSError as error:
            self._record("OUTPUT", str(error))
        finally:
            self.process.stdout.close()

    def _write_input(self) -> None:
        while self.process.poll() is None:
            text = self._input.get()
            if text is None:
                return
            try:
                remaining = memoryview((text + "\n").encode("utf-8"))
                while remaining:
                    written = self.process.stdin.write(remaining)
                    if not written:
                        raise BrokenPipeError("Input pipe closed")
                    remaining = remaining[written:]
                self.process.stdin.flush()
            except (BrokenPipeError, OSError, ValueError) as error:
                self._record("INPUT CLOSED", str(error))
                return

    def _watch(self) -> None:
        returncode = self.process.wait()
        try:
            self._input.put_nowait(None)
        except queue.Full:
            pass
        self._reader.join()
        if self.process.stdin is not None:
            self.process.stdin.close()
        with self._lock:
            self.returncode = returncode
            self.finished_at = time.monotonic()
            self._status = "Cancelled" if self.cancel_requested else ("Completed" if returncode == 0 else "Failed")
            self._record("EXIT", f"{self._status}; code={returncode}; elapsed={self.elapsed:.2f}s")

    @property
    def active(self) -> bool:
        with self._lock:
            return self.finished_at is None

    @property
    def elapsed(self) -> float:
        with self._lock:
            return (self.finished_at or time.monotonic()) - self.started_at

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    def output(self) -> str:
        with self._lock:
            prefix = "[Earlier output omitted; console buffer limit reached.]\n" if self._truncated else ""
            return prefix + "".join(self._output)

    def process_log(self) -> str:
        lines = self.output().splitlines()
        return "\n".join(line for line in lines if not line.startswith("@@GENAI_RESULT@@"))

    def results(self) -> list[dict[str, object]]:
        records = []
        for line in self.output().splitlines():
            if line.startswith("@@GENAI_RESULT@@"):
                try:
                    record = json.loads(line.removeprefix("@@GENAI_RESULT@@"))
                except ValueError:
                    continue
                if isinstance(record, dict):
                    records.append(record)
        return records

    def send(self, text: str) -> None:
        if self.process.poll() is not None:
            raise RuntimeError("This process has already exited.")
        try:
            self._input.put_nowait(text)
        except queue.Full as error:
            raise RuntimeError("Input queue is full. Wait for the exercise to consume earlier questions.") from error
        preview = text if len(text) <= 300 else f"<{len(text):,} characters submitted>"
        self._record("INPUT", preview)

    def cancel(self) -> None:
        if self.process.poll() is not None:
            return
        self.cancel_requested = True
        self._record("CANCEL", "Stopping the exercise and its child processes.")
        if os.name == "nt":
            result = subprocess.run(
                ["taskkill", "/PID", str(self.process.pid), "/T", "/F"],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=10,
            )
            if result.returncode and self.process.poll() is None:
                raise RuntimeError(result.stderr.decode(errors="replace") or "Could not stop the process tree.")
        else:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass