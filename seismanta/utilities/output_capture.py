# -*- coding: utf-8 -*-
"""
Capture of what pyGIMLi prints while the tomography runs (its C++ core
writes to the standard output, its Python part logs to the standard error),
for the "pyGIMLi output" box of the tomography window (as the mini-terminal
of geoelec-ert).

The inversion runs in the main thread: the file descriptors 1 and 2 are
redirected to a temporary file during the inversion; poll() (called after
every iteration and at the end) reads what was added, gives it to the
callback and writes it to the console too, so nothing is lost there.
If the descriptors cannot be redirected (no console, e.g. pythonw), nothing
is captured and the inversion runs as before.
"""
import os
import re
import sys
import tempfile

ANSI_CODES = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class OutputCapture:
    def __init__(self, callback):
        self.callback = callback
        self.file = None
        self.saved = {}
        self.pos = 0
        self.rest = b""

    def start(self):
        """Redirect stdout and stderr (file descriptors 1 and 2)."""
        try:
            self._flush()
            self.file = tempfile.TemporaryFile()
            for fd in (1, 2):
                self.saved[fd] = os.dup(fd)
                os.dup2(self.file.fileno(), fd)
        except (OSError, ValueError, AttributeError):
            self._restore()
            self.file = None
        return self

    def poll(self):
        """Give the text written since the last call to the callback."""
        if self.file is None:
            return
        self._flush()
        self.file.seek(self.pos)
        data = self.file.read()
        self.pos += len(data)
        if not data:
            return
        console = self.saved.get(1)
        if console is not None:
            try:
                os.write(console, data)
            except OSError:
                pass
        *lines, self.rest = (self.rest + data).replace(b"\r\n", b"\n") \
            .split(b"\n")
        text = [ANSI_CODES.sub("", raw.decode("utf-8", errors="replace"))
                .rstrip() for raw in lines]
        text = [t for t in text if t.strip()]
        if text:
            self.callback("\n".join(text))

    def stop(self):
        """Last poll, then stdout and stderr as before."""
        if self.file is None:
            return
        self.poll()
        if self.rest.strip():
            self.callback(self.rest.decode("utf-8", errors="replace").strip())
            self.rest = b""
        self._restore()
        self.file.close()
        self.file = None

    def _restore(self):
        self._flush()
        for fd, saved in self.saved.items():
            try:
                os.dup2(saved, fd)
                os.close(saved)
            except OSError:
                pass
        self.saved = {}

    @staticmethod
    def _flush():
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except (AttributeError, OSError, ValueError):
                pass
# Buffers of the C runtime (C++ output of pyGIMLi written into a file)
        if _C_FFLUSH is not None:
            try:
                _C_FFLUSH(None)
            except (OSError, ValueError):
                pass


def _c_fflush():
    """fflush of the C runtime (NULL: all streams), None if not found."""
    import ctypes
    names = ["ucrtbase", "msvcrt"] if sys.platform == "win32" else [None]
    for name in names:
        try:
            return ctypes.CDLL(name).fflush
        except (OSError, AttributeError):
            continue
    return None


_C_FFLUSH = _c_fflush()
