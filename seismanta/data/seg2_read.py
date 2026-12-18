# -*- coding: utf-8 -*-
"""
Tolerant reading of SEG2 files.

Contains the following function:
    read_seg2
"""

import io
import struct
import warnings

from obspy.io.seg2 import seg2


def _repaired(name):
    """
    Return the file as a BytesIO whose "size of trace pointer sub-block" is
    corrected when it is larger than the space before the first trace
    (obspy then fails with "read length must be non-negative or -1").
    Return None if the file needs no repair.
    """
    with open(name, "rb") as f:
        data = bytearray(f.read())
    if len(data) < 36:
        return None
    if data[0:2] == b"\x55\x3a":
        e = "<"
    elif data[0:2] == b"\x3a\x55":
        e = ">"
    else:
        return None
    size, ntr = struct.unpack_from(e + "HH", data, 4)
    if ntr < 1 or 32+4*ntr > len(data):
        return None
    first = struct.unpack_from(e + "L", data, 32)[0]
    if 32+size <= first:
        return None
    struct.pack_into(e + "H", data, 4, 4*ntr)
    return io.BytesIO(bytes(data))


def _read(name):
    """
    obspy warns for every file about custom header variables and a DELAY
    field it does not use for the start time. SeisManta reads DELAY itself
    (Data.readData), so these two warnings are hidden; others are kept.
    """
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="Many companies use custom defined SEG2")
        warnings.filterwarnings(
            "ignore", message="Non-zero value found in Trace's 'DELAY'")
        return seg2._read_seg2(name)


def read_seg2(name):
    """Read a SEG2 file with obspy, repairing the pointer block size if needed."""
    try:
        return _read(name)
    except ValueError:
        fixed = _repaired(name)
        if fixed is None:
            raise
        return _read(fixed)
