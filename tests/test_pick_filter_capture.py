import os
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


def test_output_capture_reads_file_descriptor_1():
    got = []
    cap = OutputCapture(got.append).start()
    if cap.file is None:          # no console (pythonw): nothing captured
        return
    os.write(1, b"0: chi^2 = 3.5\r\n\x1b[0;32mINFO\x1b[0m line two\n")
    cap.poll()
    cap.stop()
    text = "\n".join(got)
    assert "0: chi^2 = 3.5" in text
    assert "INFO line two" in text      # colour codes removed
