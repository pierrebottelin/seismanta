# -*- coding: utf-8 -*-
"""
Capture of what pyGIMLi prints while the tomography runs, for the "pyGIMLi
output" box of the tomography window (as the mini-terminal of geoelec-ert).

Only the Python level is captured: sys.stdout and sys.stderr are replaced by
copies that write to the console as before and keep the lines (iterations,
chi², lambda, abort criterion are printed by pyGIMLi's Python part), and a
handler is added to the "pyGIMLi" logger (its messages INFO, WARNING...).
The file descriptors 1 and 2 are NOT redirected: pyGIMLi's C++ core keeps
the console handles it got at start-up, and replacing them under it (dup2)
made the inversion crash at random (access violation). The detailed lines
of the C++ core therefore only go to the console.

The inversion runs in the main thread: poll() (called after every iteration
and at the end) gives the whole lines written since the last call to the
callback.
"""
import logging
import re
import sys
import threading

ANSI_CODES = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
LOGGER = "pyGIMLi"


class _Tee:
    """Stream writing to the original stream and keeping the text."""

    def __init__(self, stream, capture):
        self.stream = stream
        self.capture = capture

    def write(self, text):
        self.capture._add(text)
        if self.stream is not None:
            try:
                return self.stream.write(text)
            except (OSError, ValueError):
                pass
        return len(text)

    def flush(self):
        if self.stream is not None:
            try:
                self.stream.flush()
            except (OSError, ValueError):
                pass

    def __getattr__(self, name):            # encoding, isatty, fileno...
        return getattr(self.stream, name)


class _Handler(logging.Handler):
    def __init__(self, capture):
        super().__init__()
        self.capture = capture
        self.setFormatter(logging.Formatter("%(levelname)s - %(message)s"))

    def emit(self, record):
        try:
            self.capture._add(self.format(record)+"\n")
        except Exception:
            pass


class OutputCapture:
    def __init__(self, callback):
        self.callback = callback
        self.parts = []
        self.rest = ""
        self.lock = threading.Lock()
        self.saved = None
        self.handler = None

    def _add(self, text):
        with self.lock:
            self.parts.append(str(text))

    def start(self):
        """Copy what is printed from now on."""
        if self.saved is not None:
            return self
        self.saved = (sys.stdout, sys.stderr)
        sys.stdout = _Tee(sys.stdout, self)
        sys.stderr = _Tee(sys.stderr, self)
        self.handler = _Handler(self)
        logging.getLogger(LOGGER).addHandler(self.handler)
        return self

    def poll(self):
        """Give the lines written since the last call to the callback."""
        with self.lock:
            data, self.parts = "".join(self.parts), []
        if not data:
            return
        *lines, self.rest = (self.rest+data).replace("\r\n", "\n") \
            .split("\n")
        text = [ANSI_CODES.sub("", line).rstrip() for line in lines]
        text = [t for t in text if t.strip()]
        if text:
            self.callback("\n".join(text))

    def stop(self):
        """Last poll, then stdout, stderr and the logger as before."""
        if self.saved is None:
            return
        sys.stdout, sys.stderr = self.saved
        self.saved = None
        logging.getLogger(LOGGER).removeHandler(self.handler)
        self.handler = None
        self.poll()
        if self.rest.strip():
            self.callback(ANSI_CODES.sub("", self.rest).strip())
            self.rest = ""
