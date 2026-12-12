"""Test that the reference viewer's cursor readout follows the channel's
WCS preferences ("WCS Coords" and "WCS Display" in Preferences), which are
kept in the settings of the channel's viewer.
"""
import ast
import os
import subprocess
import sys

import pytest

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# NOTE: run in a process of its own, because ginga.rv.Control uses
# ginga.gw.Widgets, which can be bound to only one toolkit in a process
script = '''
import logging
from unittest import mock

import numpy as np
from astropy.io import fits

from ginga import toolkit
toolkit.use('qt')
from ginga.AstroImage import AstroImage
from ginga.gw import Widgets
from ginga.misc import Settings
from ginga.qtw.ImageViewQt import CanvasView
from ginga.rv.Control import GingaShell

logger = logging.getLogger("TestReadoutPrefs")
app = Widgets.Application(logger=logger)
hdr = fits.Header()
hdr.update(CTYPE1='RA---TAN', CTYPE2='DEC--TAN', CRVAL1=266.4,
           CRVAL2=-28.9, CRPIX1=100.5, CRPIX2=100.5, CDELT1=-0.001,
           CDELT2=0.001, CUNIT1='deg', CUNIT2='deg', RADESYS='ICRS')
image = AstroImage(logger=logger)
image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200)), header=hdr))

viewer = CanvasView(logger=logger)
viewer.configure(100, 100)
viewer.set_image(image)

# the shell: its general settings are not where the WCS preferences are
fv = mock.MagicMock()
fv.settings = Settings.SettingGroup(logger=logger)
fv.settings.set(pixel_coords_offset=1.0, wcs_coords='icrs',
                wcs_display='sexagesimal')
infos = []
fv.make_callback.side_effect = lambda name, channel, info: infos.append(info)


def readout():
    infos.clear()
    GingaShell._showxy(fv, viewer, 99.0, 99.0)
    info = infos[-1]
    return info.ra_lbl, info.ra_txt, info.dec_lbl, info.dec_txt


print(readout())
viewer.get_settings().set(wcs_coords='galactic')
print(readout())
viewer.get_settings().set(wcs_display='degrees')
print(readout())
'''


def test_readout_follows_the_channel_wcs_preferences():
    # NOTE: the readout has Greek letters, so the output is in UTF-8, not
    # in the console's encoding (e.g. cp1252 on Windows)
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONIOENCODING='utf-8')
    res = subprocess.run([sys.executable, '-c', script], env=env,
                         capture_output=True, encoding='utf-8',
                         timeout=120)
    assert res.returncode == 0, res.stderr
    lines = res.stdout.strip().splitlines()
    assert len(lines) == 3, res.stdout
    default, galactic, degrees = [ast.literal_eval(line) for line in lines]
    # ICRS, in sexagesimal (the default)
    assert default[0] == 'α' and default[1].startswith('17:45:')
    # galactic, as the viewer's settings say
    assert galactic[0] == 'l' and galactic[2] == 'b'
    assert galactic[1].startswith('+000:01:')
    # and in degrees
    assert degrees[0] == 'l'
    assert float(degrees[1]) == pytest.approx(0.0284, abs=1e-3)
    assert float(degrees[3]) == pytest.approx(0.0219, abs=1e-3)
