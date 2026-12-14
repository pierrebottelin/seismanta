# -*- coding: utf-8 -*-
"""
Start screen: every logo is found and the screen renders.

    python tests/test_splash.py [out_folder]

With out_folder, the start screen is also saved as splash.png there.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5 import QtWidgets  # noqa: E402
from seismanta import splash  # noqa: E402


def test_splash(out=None):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    names = ["pyrefra_logo.png", "logo_pygimli.png"]
    for _, _, _, logos in splash.AUTHORS:
        names += [name for name, _ in logos]
    for name in names:
        assert not splash._logo(name, 40, 1.0).isNull(), name
    splash.load_fonts()
    pm = splash.render_splash(2.0)
    assert pm.width() == 2*splash.WIDTH and pm.height() == 2*splash.HEIGHT
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        pm.save(str(Path(out) / "splash.png"))
    del app


if __name__ == "__main__":
    test_splash(sys.argv[1] if len(sys.argv) > 1 else None)
    print("ok")
