import logging
import os
import sys
from types import SimpleNamespace

import numpy as np

from seismanta.utilities.intercept_times import shot_picks
from seismanta.utilities.output_capture import OutputCapture


def test_picks_at_zero_or_negative_time_ignored():
    traces = SimpleNamespace(
        npick=[1, 1, 1, 1, 0],
        pick_times=[[0.010], [0.0], [-0.002], [0.020], []],
        shot=[0, 0, 0, 0, 0], shot_pos=[0.] * 5,
        receiver_pos=[1., 2., 3., 4., 5.], file=[0] * 5)
    p = shot_picks(traces, geom=None)
    assert np.allclose(p[0]["t"], [0.010, 0.020])
    assert np.allclose(p[0]["rec_x"], [1., 4.])


def test_output_capture_python_print_and_logger():
    got = []
    cap = OutputCapture(got.append).start()
    try:
        print("0: chi^2 = 3.5")
        sys.stderr.write("\x1b[0;32mINFO\x1b[0m line two\n")
        logging.getLogger("pyGIMLi").warning("from the logger")
        print("no newline yet", end="")
        cap.poll()
        assert "0: chi^2 = 3.5" in "\n".join(got)
    finally:
        cap.stop()
    text = "\n".join(got)
    assert "INFO line two" in text      # colour codes removed
    assert "WARNING - from the logger" in text
    assert text.endswith("no newline yet")     # last part given at stop
    assert not isinstance(sys.stdout, type(cap)) and cap.saved is None


def test_output_capture_leaves_file_descriptors_alone():
    before = os.fstat(1).st_ino if hasattr(os, "fstat") else None
    cap = OutputCapture(lambda text: None).start()
    try:
        assert os.fstat(1).st_ino == before
    finally:
        cap.stop()
