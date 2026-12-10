import logging
import warnings

import numpy as np
import pytest
from numpy.testing import assert_allclose

from ginga import AstroImage
from ginga.util import wcsmod

_logger = logging.getLogger("TestWCS")
_wcsmods = ('starlink', 'astropy')
_hdr = {'2d': {'ADC-END': 6.28,
               'ADC-STR': 6.16,
               'ADC-TYPE': 'IN',
               'AIRMASS': 1.0526,
               'ALTITUDE': 72.142,
               'AUTOGUID': 'ON',
               'AZIMUTH': 282.679,
               'BIN-FCT1': 1,
               'BIN-FCT2': 1,
               'BITPIX': -32,
               'BLANK': -32768,
               'BUNIT': 'ADU',
               'CD1_1': -5.611e-05,
               'CD1_2': 0.0,
               'CD2_1': 0.0,
               'CD2_2': 5.611e-05,
               'CDELT1': -5.611e-05,
               'CDELT2': 5.611e-05,
               'COADD': 1,
               'CRPIX1': 5276.0,
               'CRPIX2': 25.0,
               'CRVAL1': 299.91736667,
               'CRVAL2': 22.68769444,
               'CTYPE1': 'RA---TAN',
               'CTYPE2': 'DEC--TAN',
               'CUNIT1': 'degree',
               'CUNIT2': 'degree',
               'DATA-TYP': 'OBJECT',
               'DATASET': 'DS000',
               'DATE-OBS': '2009-08-22',
               'DEC': '+22:41:15.70',
               'DEC2000': '+22:41:15.70',
               'DET-A01': 90.0,
               'DET-ID': 6,
               'DET-P101': -79.14,
               'DET-P201': -0.375,
               'DET-TMAX': 0.0,
               'DET-TMED': 0.0,
               'DET-TMIN': 0.0,
               'DET-TMP': 172.74,
               'DET-VER': 'spcam20080721',
               'DETECTOR': 'chihiro',
               'DOM-HUM': 12.4,
               'DOM-PRS': 622.3,
               'DOM-TMP': 276.35,
               'DOM-WND': 0.6,
               'EFP-MIN1': 9,
               'EFP-MIN2': 49,
               'EFP-RNG1': 2256,
               'EFP-RNG2': 4177,
               'EQUINOX': 2000.0,
               'EXP-ID': 'SUPE01118760',
               'EXP1TIME': 90.0,
               'EXPTIME': 90.0,
               'EXTEND': False,
               'FILTER01': 'W-J-B',
               'FOC-POS': 'Prime',
               'FOC-VAL': 7.14,
               'FRAMEID': 'SUPA01118766',
               'GAIN': 3.73,
               'HST': '23:34:25.911',
               'HST-END': '23:35:55.010',
               'HST-STR': '23:34:25.911',
               'INR-END': -174.487,
               'INR-STR': -174.239,
               'INS-VER': 'Messia5/sup080721',
               'INST-PA': 90.0,
               'INSTRUME': 'SuprimeCam',
               'LONGPOLE': 180.0,
               'LST': '21:15:48.968',
               'LST-END': '21:17:18.311',
               'LST-STR': '21:15:48.968',
               'M2-ANG1': 1.5,
               'M2-ANG2': -0.0,
               'M2-ANG3': 0.0,
               'M2-POS1': -0.753,
               'M2-POS2': -2.1,
               'M2-POS3': 8.205,
               'MJD': 55065.398914,
               'MJD-END': 55065.399945,
               'MJD-STR': 55065.398914,
               'NAXIS': 2,
               'NAXIS1': 2272,
               'NAXIS2': 4273,
               'OBJECT': 'M27',
               'OBS-ALOC': 'Observation',
               'OBS-MOD': 'IMAG_N_VGW',
               'OBSERVAT': 'NAOJ',
               'OBSERVER': 'Jeschke, Inagaki, Streeper, Yagi, Nakata',
               'OUT-HUM': 13.1,
               'OUT-PRS': 622.3,
               'OUT-TMP': 275.95,
               'OUT-WND': 6.0,
               'PRD-MIN1': 1,
               'PRD-MIN2': 1,
               'PRD-RNG1': 2272,
               'PRD-RNG2': 4273,
               'PROP-ID': 'o99005',
               'RA': '19:59:40.168',
               'RA2000': '19:59:40.168',
               'RADECSYS': 'FK5',
               'SECZ-END': 1.053,
               'SECZ-STR': 1.051,
               'SEEING': 0.29,
               'SIMPLE': True,
               'S_AG-DEC': 'N/A',
               'S_AG-EQN': 2000.0,
               'S_AG-OBJ': 'N/A',
               'S_AG-R': 999.99,
               'S_AG-RA': 'N/A',
               'S_AG-TH': 999.99,
               'S_AG-X': 109.97,
               'S_AG-Y': 19.3,
               'S_BCTAVE': 999.999,
               'S_BCTSD': 999.999,
               'S_DELTAD': 0.0,
               'S_DELTAZ': 0.0,
               'S_EFMN11': 9,
               'S_EFMN12': 49,
               'S_EFMN21': 617,
               'S_EFMN22': 49,
               'S_EFMN31': 1145,
               'S_EFMN32': 49,
               'S_EFMN41': 1753,
               'S_EFMN42': 49,
               'S_EFMX11': 520,
               'S_EFMX12': 4225,
               'S_EFMX21': 1128,
               'S_EFMX22': 4225,
               'S_EFMX31': 1656,
               'S_EFMX32': 4225,
               'S_EFMX41': 2264,
               'S_EFMX42': 4225,
               'S_ETMAX': 0.0,
               'S_ETMED': 273.15,
               'S_ETMIN': 0.0,
               'S_FRMPOS': '0001',
               'S_GAIN1': 3.73,
               'S_GAIN2': 2.95,
               'S_GAIN3': 3.1,
               'S_GAIN4': 3.17,
               'S_M2OFF1': 0.0,
               'S_M2OFF2': 0.0,
               'S_M2OFF3': 7.14,
               'S_OSMN11': 521,
               'S_OSMN12': 1,
               'S_OSMN21': 569,
               'S_OSMN22': 1,
               'S_OSMN31': 1657,
               'S_OSMN32': 1,
               'S_OSMN41': 1705,
               'S_OSMN42': 1,
               'S_OSMX11': 568,
               'S_OSMX12': 48,
               'S_OSMX21': 616,
               'S_OSMX22': 48,
               'S_OSMX31': 1704,
               'S_OSMX32': 48,
               'S_OSMX41': 1752,
               'S_OSMX42': 48,
               'S_SENT': False,
               'S_UFNAME': 'object060_chihiro.fits',
               'S_XFLIP': False,
               'S_YFLIP': True,
               'TELESCOP': 'Subaru',
               'TELFOCUS': 'P_OPT',
               'TIMESYS': 'UTC',
               'UT': '09:34:25.911',
               'UT-END': '09:35:55.010',
               'UT-STR': '09:34:25.911',
               'WCS-ORIG': 'SUBARU Toolkit',
               'WEATHER': 'Fine',
               'ZD-END': 18.2,
               'ZD-STR': 17.858},
        '3d': {'SIMPLE': True,
               'BITPIX': 16,
               'NAXIS': 3,
               'NAXIS1': 100,
               'NAXIS2': 100,
               'NAXIS3': 101,
               'BLOCKED': True,
               'CDELT1': -7.165998823E-03,
               'CRPIX1': 5.1E+01,
               'CRVAL1': -5.12820847959E+01,
               'CTYPE1': 'RA---NCP',
               'CUNIT1': 'deg',
               'CDELT2': 7.165998823E-03,
               'CRPIX2': 5.1E+01,
               'CRVAL2': 6.01538880206E+01,
               'CTYPE2': 'DEC--NCP',
               'CUNIT2': 'deg',
               'CDELT3': 4.199999809,
               'CRPIX3': -2.0E+01,
               'CRVAL3': -2.43E+02,
               'CTYPE3': 'VOPT',
               'CUNIT3': 'km/s',
               'EPOCH': 2.0E+03,
               'FREQ0': 1.420405758370E+09,
               'BUNIT': 'JY/BEAM ',
               'BMAJ': 1.82215739042E-02,
               'BMIN': 1.76625289023E-02,
               'BTYPE': 'intensity',
               'BPA': -7.41641769409E+01,
               'NITERS': 2626643,
               'LWIDTH': 4.19999980927E+00,
               'LSTEP': 4.19999980927E+00,
               'LSTART': -2.43E+02,
               'VOBS': -1.95447368244E+00,
               'LTYPE': 'velocity',
               'SPECSYS': 'BARYCENT'},
        'spectral': {'XTENSION': 'IMAGE',
                     'BITPIX': -64,
                     'NAXIS': 2,
                     'NAXIS1': 9547,
                     'NAXIS2': 2182,
                     'PCOUNT': 0,
                     'GCOUNT': 1,
                     'EXTNAME': 'MSC01',
                     'CTYPE1': 'LAMBDA',
                     'CUNIT1': 'Angstrom',
                     'CDELT1': 0.6375808050775049,
                     'CRPIX1': 0,
                     'CRVAL1': 5217.0,
                     'CTYPE2': 'LINEAR',
                     'CUNIT2': 'pixel',
                     'CDELT2': 1.0,
                     'CRPIX2': 0,
                     'CRVAL2': 0.0,
                     'NSPEC': 9547,
                     'NSPAT': 2182,
                     'WAVEMIN': 5217.0,
                     'WAVEMAX': 11303.346365269863,
                     'DETNAME': 'MSC01',
                     'PIPELINE': 'PYPEIT',
                     'PYPELINE': 'MultiSlit',
                     'PYP_SPEC': 'keck_deimos'},
        'spectral_rot': {'XTENSION': 'IMAGE',
                         'BITPIX': -64,
                         'NAXIS': 2,
                         'NAXIS1': 2182,
                         'NAXIS2': 9547,
                         'PCOUNT': 0,
                         'GCOUNT': 1,
                         'EXTNAME': 'MSC01',
                         'CTYPE1': 'LINEAR',
                         'CUNIT1': 'pixel',
                         'CDELT1': 1.0,
                         'CRPIX1': 0,
                         'CRVAL1': 0.0,
                         'CTYPE2': 'LAMBDA',
                         'CUNIT2': 'Angstrom',
                         'CDELT2': 0.637597286039636,
                         'CRPIX2': 0,
                         'CRVAL2': 5217.0,
                         'NSPEC': 9547,
                         'NSPAT': 2182,
                         'WAVEMIN': 5217.0,
                         'WAVEMAX': 11303.503692534365,
                         'DETNAME': 'MSC01',
                         'PIPELINE': 'PYPEIT',
                         'PYPELINE': 'MultiSlit',
                         'PYP_SPEC': 'keck_deimos'}}
img_dict = {}


def setup_module():
    """Create objects once and re-use throughout this module."""
    global img_dict

    img_dict = {}
    for modname in _wcsmods:
        if not wcsmod.use(modname, raise_err=False):
            continue
        img_dict[modname] = {}
        for dim in _hdr.keys():
            w = wcsmod.WCS(_logger)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                w.load_header(_hdr[dim])
            img = AstroImage.AstroImage(logger=_logger)
            img.wcs = w
            if dim == '2d':
                img.revnaxis = []
                img.naxispath = []
            else:  # 3d
                img.revnaxis = [0]
                img.naxispath = [0]
            img_dict[modname][dim] = img


@pytest.mark.parametrize('modname', _wcsmods)
def test_scalar_2d(modname):
    if modname not in img_dict:
        pytest.skip("WCS '{}' not available".format(modname))

    img = img_dict[modname]['2d']

    xy_v1 = (120, 100)
    radec_deg_v1 = (300.2308791294835, 22.691653517073615)

    # If this works here, should already work for other cases.
    assert img.wcs.has_valid_wcs()

    # 0.01% agreement is good enough across different libraries.
    radec = img.pixtoradec(*xy_v1)
    assert_allclose(radec, radec_deg_v1, rtol=1e-4)

    xy = img.radectopix(*radec_deg_v1)
    assert_allclose(xy, xy_v1)

    gal = img.wcs.pixtosystem(xy_v1, system='galactic')
    assert_allclose(gal, (60.97030081935234, -3.9706229385605307), rtol=1e-4)

    # spectral
    xy_v1 = (4612., 1461.)
    wave_spat_v1 = (8158.1, None)
    img = img_dict[modname]['spectral']
    img.set(header=_hdr['spectral'])
    wav, spat, wav_lb, spat_lbl = img.pixtospec(xy_v1[0], xy_v1[1])
    assert_allclose(wav, wave_spat_v1[0], rtol=1e-4)
    assert spat is wave_spat_v1[1]
    assert wav_lb == "\u03bb"
    assert spat_lbl == ""
    # spectral rotated
    img = img_dict[modname]['spectral_rot']
    img.set(header=_hdr['spectral_rot'])
    wav, spat, wav_lb, spat_lbl = img.pixtospec(xy_v1[1], xy_v1[0])
    assert_allclose(wav, wave_spat_v1[0], rtol=1e-4)
    assert spat is wave_spat_v1[1]
    assert wav_lb == "\u03bb"
    assert spat_lbl == ""


@pytest.mark.parametrize('modname', _wcsmods)
def test_vectorized_2d(modname):
    if modname not in img_dict:
        pytest.skip("WCS '{}' not available".format(modname))

    img = img_dict[modname]['2d']

    xy_v1 = [(0, 0), (120, 100)]
    radec_deg_v1 = np.array([(300.2381639, 22.68602823),
                             (300.2308791294835, 22.691653517073615)])
    gal_v1 = np.array([(60.96903325, -3.97929572),
                       (60.97030081935234, -3.9706229385605307)])

    # 0.01% agreement is good enough across different libraries.
    radec = img.wcs.datapt_to_wcspt(xy_v1)
    assert_allclose(radec, radec_deg_v1, rtol=1e-4)

    xy = img.wcs.wcspt_to_datapt(radec_deg_v1)
    assert_allclose(xy, xy_v1, atol=7e-5)

    # (a SkyCoord)
    gal = img.wcs.datapt_to_system(xy_v1, system='galactic')
    assert_allclose(gal.l.degree, gal_v1[:, 0], rtol=1e-7)
    assert_allclose(gal.b.degree, gal_v1[:, 1], rtol=1e-6)


@pytest.mark.parametrize('modname', _wcsmods)
def test_scalar_3d(modname):
    if modname not in img_dict:
        pytest.skip("WCS '{}' not available".format(modname))

    img = img_dict[modname]['3d']
    idxs = (0, 0, 0)
    ra_deg_v1 = -50.569931842112965
    dec_deg_v1 = 59.79236398619401
    vel_v1 = -159000.00382

    c = img.spectral_coord(idxs)
    assert_allclose(c, vel_v1)

    # 0.01% agreement is good enough across different libraries.
    # RA can be off by 360 degrees and still be valid.
    c = img.pixtoradec(*idxs[:2])
    assert (np.allclose(c, (ra_deg_v1, dec_deg_v1), rtol=1e-4) or
            np.allclose(c, (ra_deg_v1 + 360, dec_deg_v1), rtol=1e-4))

    px = img.radectopix(*c)
    assert_allclose(px, idxs[:2], atol=1e-3)

    c = img.wcs.pixtosystem(idxs, system='galactic')
    assert_allclose(c, (95.62934261967311, 11.172927294480449), rtol=1e-4)


@pytest.mark.parametrize('modname', _wcsmods)
def test_vectorized_3d(modname):
    if modname not in img_dict:
        pytest.skip("WCS '{}' not available".format(modname))

    img = img_dict[modname]['3d']

    xy_v1 = [(0, 0), (120, 100)]
    nxp = [0]
    radec_deg_v1 = np.array([[-50.5699318, 59.7923640],
                             [-52.3010162, 60.5064254]])
    gal_v1 = np.array([(95.62934262, 11.17292729),
                       (95.72174081, 12.28825976)])

    vel_v1 = -154800.004

    # 0.01% agreement is good enough across different libraries.
    # RA can be off by 360 degrees and still be valid.
    radec = img.wcs.datapt_to_wcspt(xy_v1, naxispath=nxp)
    assert (np.allclose(radec[:, 0], radec_deg_v1[:, 0]) or
            np.allclose(radec[:, 0], radec_deg_v1[:, 0] + 360))
    assert_allclose(radec[:, 1], radec_deg_v1[:, 1], rtol=1e-4)
    assert_allclose(radec[:, 2], vel_v1, rtol=1e-4)

    xy = img.wcs.wcspt_to_datapt(radec_deg_v1, naxispath=nxp)
    assert_allclose(xy[:, :2], xy_v1, atol=3e-6)

    # (a SkyCoord)
    gal = img.wcs.datapt_to_system([(0, 0, 0), (120, 100, 0)],
                                   system='galactic')
    assert_allclose(gal.l.degree, gal_v1[:, 0], rtol=1e-7)
    assert_allclose(gal.b.degree, gal_v1[:, 1], rtol=1e-6)


def test_fixheader():
    w = wcsmod.common.BaseWCS(_logger)
    w.header = {'SIMPLE': True, 'CUNIT1': 'degree', 'CUNIT2': 'Degree'}
    w.fix_bad_headers()
    assert w.get_keyword('SIMPLE')
    assert w.get_keywords('CUNIT1', 'CUNIT2') == ['deg', 'deg']

    with pytest.raises(wcsmod.common.WCSError):
        w.datapt_to_system((0, 0))


@pytest.mark.parametrize('val', ['degr', 'blah'])
def test_choose_coord_units(val):
    assert wcsmod.common.choose_coord_units({'CUNIT1': val}) == 'degree'


@pytest.mark.parametrize(
    ('hdr', 'val'),
    [({'RA': 0, 'EQUINOX': 1983.9}, 'fk4'),
     ({'RA': 0, 'EQUINOX': 1984.0}, 'fk5'),
     ({'RA': 0}, 'icrs'),
     ({}, 'raw'),
     ({'CTYPE1': 'GLON-TAN'}, 'galactic'),
     ({'CTYPE1': 'ELON-TAN'}, 'ecliptic'),
     ({'CTYPE1': 'RA---TAN', 'EQUINOX': 1983.9}, 'fk4'),
     ({'CTYPE1': 'RA---TAN', 'EQUINOX': 1984.0}, 'fk5'),
     ({'CTYPE1': 'RA---TAN'}, 'icrs'),
     ({'CTYPE1': 'RA---TAN', 'RADECSYS': 'foo'}, 'foo'),
     ({'CTYPE1': 'RA---TAN', 'RADESYS': 'bar'}, 'bar'),
     ({'CTYPE1': 'HPLN-TAN'}, 'helioprojective'),
     ({'CTYPE1': 'HGLT-TAN'}, 'heliographicstonyhurst'),
     ({'CTYPE1': 'LAMBDA'}, 'spectral'),
     ({'CTYPE1': 'WAVE'}, 'spectral'),
     ({'CTYPE1': 'LINEAR', 'CTYPE2': 'LAMBDA'}, 'spectral'),
     ({'CTYPE1': 'LINEAR', 'CTYPE2': 'WAVE'}, 'spectral'),
     ({'CTYPE1': 'PIXEL'}, 'pixel'),
     ({'CTYPE1': 'LINEAR'}, 'pixel'),
     ({'CTYPE1': 'foo'}, 'icrs')])
def test_get_coord_sys_name(hdr, val):
    assert wcsmod.common.get_coord_system_name(hdr) == val

# END


# ---- The same results from each WCS package ----

def _wcs(modname, header):
    """A WCS wrapper of package `modname` for `header`, or skip."""
    if modname not in img_dict:
        pytest.skip("WCS '{}' not available".format(modname))
    from ginga.util.wcsmod import common
    w = common.custom_wcs[modname].wrapper_class(_logger)
    hdr = AstroImage.AstroHeader()
    for kwd, val in header.items():
        hdr[kwd] = val
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w.load_header(hdr)
    return w


_base2d = dict(NAXIS=2, NAXIS1=100, NAXIS2=100,
               CTYPE1='RA---TAN', CTYPE2='DEC--TAN',
               CRVAL1=150.0, CRVAL2=2.0, CRPIX1=50.0, CRPIX2=50.0,
               CDELT1=-0.001, CDELT2=0.001, CUNIT1='deg', CUNIT2='deg',
               RADESYS='FK5', EQUINOX=2000.0)
_systems2d = {
    'fk5': _base2d,
    'fk4': dict(_base2d, RADESYS='FK4', EQUINOX=1950.0),
    'icrs': {k: v for k, v in dict(_base2d, RADESYS='ICRS').items()
             if k != 'EQUINOX'},
    'galactic': {k: v for k, v in dict(_base2d, CTYPE1='GLON-TAN',
                                       CTYPE2='GLAT-TAN', CRVAL1=30.0,
                                       CRVAL2=5.0).items()
                 if k not in ('RADESYS', 'EQUINOX')},
}


@pytest.mark.parametrize('modname', _wcsmods)
@pytest.mark.parametrize('system', list(_systems2d))
def test_frame_round_trip(modname, system):
    # the world coordinates are in the system of the header, both ways
    hdr = _systems2d[system]
    w = _wcs(modname, hdr)
    assert w.coordsys == system
    ref = _wcs('astropy', hdr)
    pts = np.array([(10.0, 20.0), (80.0, 5.0)])
    wcspt = w.datapt_to_wcspt(pts)
    assert_allclose(wcspt, ref.datapt_to_wcspt(pts), rtol=0, atol=1e-9)
    assert_allclose(w.wcspt_to_datapt(wcspt), pts, atol=1e-6)
    lon, lat = w.pixtoradec(pts[0])
    assert_allclose((lon, lat), wcspt[0], atol=1e-9)
    assert_allclose(w.radectopix(lon, lat), pts[0], atol=1e-6)
    # and converted to other systems (by different libraries: to 0.05")
    for to_sys in ('icrs', 'galactic'):
        assert_allclose(w.pixtosystem(pts[0], system=to_sys),
                        ref.pixtosystem(pts[0], system=to_sys),
                        rtol=0, atol=0.05 / 3600)
        c = w.datapt_to_system(pts, system=to_sys)
        cref = ref.datapt_to_system(pts, system=to_sys)
        assert c.separation(cref).max().arcsec < 0.05


@pytest.mark.parametrize('modname', _wcsmods)
def test_spectral_coord_default(modname):
    # (with the default coords='data', as AstroImage.spectral_coord())
    img = img_dict.get(modname, {}).get('3d')
    if img is None:
        pytest.skip("WCS '{}' not available".format(modname))
    c = img.spectral_coord()
    assert_allclose(c, -154800.00382)


@pytest.mark.parametrize('modname', _wcsmods)
def test_header_with_other_items(modname):
    # items that can't be FITS cards (e.g. of an RGB image with a WCS)
    # are left out
    hdr = dict(_base2d, SIMPLE=True, OBJECT="O'Brien field",
               COMMENT='x' * 100, icc_profile=b'\x00\x01' * 50,
               ExifImageWidth=100)
    hdr['ESO DET CHIP'] = 'CCD1'
    w = _wcs(modname, hdr)
    assert w.has_valid_wcs()
    assert_allclose(w.pixtoradec((10, 20)),
                    _wcs('astropy', _base2d).pixtoradec((10, 20)),
                    rtol=0, atol=1e-9)


@pytest.mark.parametrize('modname', _wcsmods)
def test_no_wcs(modname, caplog):
    # a header without a WCS: no errors are logged
    with caplog.at_level(logging.WARNING, logger=_logger.name):
        w = _wcs(modname, dict(NAXIS=2, NAXIS1=10, NAXIS2=10, OBJECT='x'))
    assert w.coordsys == 'raw'
    assert caplog.text == ''


@pytest.mark.parametrize('modname', _wcsmods)
def test_wcsaxes(modname):
    # WCSAxes (which converts both ways) draws the grid
    w = _wcs(modname, _base2d)
    from ginga.pilw.ImageViewPil import CanvasView
    from ginga.canvas.CanvasObject import get_canvas_types
    v = CanvasView(logger=_logger)
    v.configure(200, 200)
    img = AstroImage.AstroImage(logger=_logger)
    img.set_data(np.zeros((100, 100), dtype=np.float32))
    img.wcs = w
    v.set_image(img)
    axes = get_canvas_types().WCSAxes()
    v.get_canvas().add(axes)
    v.redraw_now(whence=0)
    assert len(axes.objects) > 0


@pytest.mark.parametrize('modname', ['astropy'])
def test_lookup_table_distortion(tmp_path, modname):
    # the record-valued keywords of a lookup-table distortion, as in HST
    # images (D2IM1 = 'AXIS.1: 1', ...), are kept in the header that the
    # WCS is made from, so the WCS (with the distortion) can be made
    from astropy.io import fits
    from ginga.util.io import io_fits
    from ginga.util.wcsmod import common

    hdr = fits.Header()
    for kwd, val in (('CTYPE1', 'RA---TAN'), ('CTYPE2', 'DEC--TAN'),
                     ('CRVAL1', 150.0), ('CRVAL2', 2.0),
                     ('CRPIX1', 50.5), ('CRPIX2', 50.5),
                     ('CD1_1', -1e-4), ('CD1_2', 0.0),
                     ('CD2_1', 0.0), ('CD2_2', 1e-4),
                     ('D2IMDIS1', 'LOOKUP'), ('D2IMERR1', 2.0),
                     ('D2IM1.EXTVER', 1.0), ('D2IM1.NAXES', 2.0),
                     ('D2IM1.AXIS.1', 1.0), ('D2IM1.AXIS.2', 2.0)):
        hdr[kwd] = val
    # (a shift of 2 pixels along X everywhere)
    table = fits.ImageHDU(np.full((10, 10), 2.0, dtype=np.float32),
                          name='D2IMARR')
    table.header['EXTVER'] = 1
    for kwd, val in (('CRPIX1', 0.0), ('CRPIX2', 0.0), ('CRVAL1', 0.0),
                     ('CRVAL2', 0.0), ('CDELT1', 11.0), ('CDELT2', 11.0)):
        table.header[kwd] = val
    path = str(tmp_path / 'd2im.fits')
    fits.HDUList([fits.PrimaryHDU(),
                  fits.ImageHDU(np.zeros((100, 100), dtype=np.float32),
                                header=hdr, name='SCI'),
                  table]).writeto(path)

    # (they are kept by fits_header)
    hdr_in = fits.getheader(path, 1)
    assert 'D2IM1.AXIS.1' in common.fits_header(hdr_in)

    wcsmod.use(modname)
    img = io_fits.load_file(path, idx=1, logger=_logger)
    assert img.wcs.wcs is not None
    assert img.wcs.wcs.det2im1 is not None
    # the distortion moves the pixels 2 pixels along X
    ra, dec = img.pixtoradec(20, 30)
    plain = img.wcs.wcs.wcs_pix2world([[20, 30]], 0)[0]
    nodist = img.wcs.wcs.wcs_world2pix([[ra, dec]], 0)[0]
    np.testing.assert_allclose(nodist, [22, 30], atol=1e-6)
    assert not np.allclose((ra, dec), plain, rtol=0, atol=1e-6)


def test_fits_header_keeps_all_keywords(tmp_path):
    # none of the keywords of a FITS file are left out of the header that
    # the WCS is made from
    from astropy.io import fits
    from ginga.util.io import io_fits
    from ginga.util.wcsmod import common

    hdr = fits.Header()
    hdr['CTYPE1'] = 'RA---TAN'
    hdr['CTYPE2'] = 'DEC--TAN'
    hdr['HIERARCH ESO DET CHIP NAME'] = 'CCD-44'
    hdr['D2IM1.EXTVER'] = 1.0
    hdr['LONGSTR'] = 'x' * 100
    hdr['COMMENT'] = 'a comment'
    hdr['HISTORY'] = 'a history'
    path = str(tmp_path / 'kwds.fits')
    fits.PrimaryHDU(np.zeros((10, 10), dtype=np.float32),
                    header=hdr).writeto(path)

    img = io_fits.load_file(path, logger=_logger)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        fhdr = common.fits_header(img.get_header())
    orig = fits.getheader(path)
    assert list(fhdr.keys()) == list(orig.keys())
    for kwd in ('ESO DET CHIP NAME', 'D2IM1.EXTVER', 'LONGSTR'):
        assert fhdr[kwd] == orig[kwd]


# ---- Coordinate frames ----

def _without(hdr, *kwds):
    return {k: v for k, v in hdr.items() if k not in kwds}


def _frames():
    from astropy.coordinates import (BarycentricMeanEcliptic, FK4, FK5, ICRS,
                                     Galactic)
    return {
        'icrs': (dict(_base2d, RADESYS='ICRS'), ICRS()),
        'fk5-j2000': (_base2d, FK5()),
        'fk5-j1975': (dict(_base2d, EQUINOX=1975.0), FK5(equinox='J1975')),
        'fk4-b1950': (dict(_base2d, RADESYS='FK4', EQUINOX=1950.0), FK4()),
        'epoch-only': (dict(_without(_base2d, 'RADESYS', 'EQUINOX'),
                            EPOCH=1950.0), FK4()),
        'galactic': (_systems2d['galactic'], Galactic()),
        'ecliptic': (dict(_without(_base2d, 'RADESYS', 'EQUINOX'),
                          CTYPE1='ELON-TAN', CTYPE2='ELAT-TAN'),
                     BarycentricMeanEcliptic()),
        'ecliptic-1975': (dict(_base2d, CTYPE1='ELON-TAN', CTYPE2='ELAT-TAN',
                               EQUINOX=1975.0),
                          BarycentricMeanEcliptic(equinox='J1975')),
        # not a type of coordinate that astropy recognizes
        'linear-ra-dec': (dict(_base2d, CTYPE1='RA', CTYPE2='DEC',
                               RADESYS='ICRS'), ICRS()),
    }


@pytest.mark.parametrize('name', list(_frames()))
@pytest.mark.parametrize('system', ['icrs', 'fk5', 'fk4', 'galactic'])
def test_convert_frame(name, system):
    """Test conversions against those done with only astropy."""
    from astropy.coordinates import SkyCoord, frame_transform_graph
    hdr, frame = _frames()[name]
    w = _wcs('astropy', hdr)
    pts = np.array([(10.0, 20.0), (80.0, 5.0)])
    sky = w.datapt_to_wcspt(pts)
    # (fk5 is always J2000, and fk4 B1950)
    to_frame = frame_transform_graph.lookup_name(system)()
    expected = SkyCoord(
        sky[:, 0], sky[:, 1], unit='deg', frame=frame).frame.transform_to(to_frame)
    expected = np.array([expected.spherical.lon.deg,
                         expected.spherical.lat.deg]).T

    c = w.datapt_to_system(pts, system=system)
    assert_allclose(np.array([c.spherical.lon.deg, c.spherical.lat.deg]).T,
                    expected, rtol=0, atol=1e-8)
    for pt, exp in zip(pts, expected):
        assert_allclose(w.pixtosystem(pt, system=system), exp,
                        rtol=0, atol=1e-8)


@pytest.mark.parametrize('name', ['fk5-j1975', 'epoch-only', 'ecliptic',
                                  'ecliptic-1975'])
def test_convert_frame_like_starlink(name):
    hdr, frame = _frames()[name]
    w, ref = _wcs('astropy', hdr), _wcs('starlink', hdr)
    for system in ('icrs', 'galactic'):
        assert_allclose(w.pixtosystem((10, 20), system=system),
                        ref.pixtosystem((10, 20), system=system),
                        rtol=0, atol=0.1 / 3600)


def test_latitude_first():
    ref = _wcs('astropy', _base2d)
    w = _wcs('astropy', dict(
        _base2d, CTYPE1='DEC--TAN', CTYPE2='RA---TAN', CRVAL1=2.0,
        CRVAL2=150.0, CDELT1=0.001, CDELT2=-0.001))
    # the world coordinates are in the order of the header
    lat, lon = w.pixtoradec((20, 10))
    assert_allclose((lon, lat), ref.pixtoradec((10, 20)))
    assert_allclose(w.radectopix(lat, lon), (20, 10), atol=1e-6)
    # but not those of a named system
    assert_allclose(w.pixtosystem((20, 10), system='galactic'),
                    ref.pixtosystem((10, 20), system='galactic'))


def test_no_sky_coordinates():
    w = _wcs('astropy', dict(
        _without(_base2d, 'CUNIT1', 'CUNIT2', 'RADESYS', 'EQUINOX'),
        CTYPE1='LINEAR', CTYPE2='LINEAR'))
    with pytest.raises(wcsmod.common.WCSError):
        w.datapt_to_system([(10, 20)])
    with pytest.raises(wcsmod.common.WCSError):
        _wcs('astropy', _base2d).pixtosystem((10, 20), system='nonesuch')


@pytest.mark.parametrize('modname', _wcsmods)
def test_origin(modname):
    # (coordinates that start from 1)
    w = _wcs(modname, _base2d)
    radec = w.pixtoradec((10, 20))
    assert_allclose(w.pixtoradec((11, 21), coords='fits'), radec)
    assert_allclose(w.radectopix(*radec, coords='fits'), (11, 21))
    assert_allclose(w.datapt_to_wcspt([(11, 21)], coords='fits'), [radec])
    assert_allclose(w.wcspt_to_datapt([radec], coords='fits'), [(11, 21)])


def test_no_convergence(monkeypatch):
    """If the inverse of a distortion is not found, use the best estimate."""
    from astropy.wcs import NoConvergence
    w = _wcs('astropy', _base2d)

    def fail(pts, *args, **kwargs):
        raise NoConvergence("failed", best_solution=np.array([[7.0, 8.0]]))

    monkeypatch.setattr(w.wcs, 'all_world2pix', fail)
    assert w.radectopix(150.0, 2.0) == (7.0, 8.0)
    assert_allclose(w.wcspt_to_datapt([(150.0, 2.0)]), [(7.0, 8.0)])


def test_ape14_is_deprecated():
    import importlib
    import sys
    from ginga.util.wcsmod import common, wcs_astropy

    name = 'ginga.util.wcsmod.wcs_astropy_ape14'
    sys.modules.pop(name, None)
    try:
        with pytest.warns(DeprecationWarning, match="use 'astropy'"):
            importlib.import_module(name)
        assert (common.custom_wcs['astropy_ape14'].wrapper_class is
                wcs_astropy.AstropyWCS)
    finally:
        sys.modules.pop(name, None)
        if 'astropy_ape14' in common.custom_wcs:
            del common.custom_wcs['astropy_ape14']


# ---- Other WCS objects that follow APE 14 ----

def _check_same(w, ref):
    pts = np.array([(10.0, 20.0), (80.0, 5.0)])
    sky = ref.datapt_to_wcspt(pts)
    assert_allclose(w.datapt_to_wcspt(pts), sky, rtol=0, atol=1e-9)
    assert_allclose(w.wcspt_to_datapt(sky), pts, atol=1e-5)
    assert_allclose(w.pixtoradec(pts[0]), sky[0], rtol=0, atol=1e-9)
    assert_allclose(w.radectopix(*sky[0]), pts[0], atol=1e-5)
    assert_allclose(w.pixtoradec(pts[0] + 1, coords='fits'), sky[0],
                    rtol=0, atol=1e-9)
    assert_allclose(w.radectopix(*sky[0], coords='fits'), pts[0] + 1,
                    atol=1e-5)
    for system in ('icrs', 'fk5', 'galactic'):
        assert_allclose(w.pixtosystem(pts[0], system=system),
                        ref.pixtosystem(pts[0], system=system),
                        rtol=0, atol=1e-8)
        sep = w.datapt_to_system(pts, system=system).separation(
            ref.datapt_to_system(pts, system=system))
        assert sep.max().deg < 1e-8


def test_sliced_wcs():
    # e.g. of a slice of an NDData object
    from astropy.nddata import NDData
    from astropy.wcs.wcsapi import HighLevelWCSWrapper, SlicedLowLevelWCS
    ref = _wcs('astropy', _base2d)
    sliced = SlicedLowLevelWCS(ref.wcs, (slice(3, None), slice(5, None)))
    ndd = NDData(np.zeros((97, 95)), wcs=HighLevelWCSWrapper(sliced),
                 meta=dict(_base2d))
    img = AstroImage.AstroImage(logger=_logger)
    img.load_nddata(ndd)
    _check_same(img.wcs, _wcs('astropy', dict(_base2d, CRPIX1=45.0,
                                              CRPIX2=47.0)))


def _make_gwcs(frame, name, unit='deg'):
    """Make the GWCS equivalent of _base2d, except for the frame."""
    gwcs = pytest.importorskip('gwcs')
    from astropy import units as u
    from astropy.modeling import models
    from gwcs import coordinate_frames as cf

    factor = u.deg.to(unit)
    transform = (models.Shift(-49.0) & models.Shift(-49.0) |
                 models.Scale(-0.001) & models.Scale(0.001) |
                 models.Pix2Sky_TAN() |
                 models.RotateNative2Celestial(150.0, 2.0, 180.0) |
                 models.Scale(factor) & models.Scale(factor))
    detector = cf.Frame2D(name='detector', unit=(u.pix, u.pix))
    sky = cf.CelestialFrame(reference_frame=frame, name=name,
                            unit=(u.Unit(unit), u.Unit(unit)))
    return gwcs.WCS([(detector, transform), (sky, None)])


@pytest.mark.parametrize('loader', ['asdf', 'nddata'])
@pytest.mark.parametrize('equinox, name, unit', [
    (2000.0, 'fk5', 'deg'), (2000.0, 'world', 'deg'),
    (1975.0, 'world', 'deg'), (2000.0, 'world', 'arcsec')])
def test_gwcs(loader, equinox, name, unit):
    from astropy.coordinates import FK5
    from astropy.nddata import NDData
    from ginga.util.io import io_asdf

    gw = _make_gwcs(FK5(equinox='J%.1f' % equinox), name, unit=unit)
    data = np.zeros((100, 100))
    if loader == 'asdf':
        # (just needs something with the contents of an ASDF file)
        img = io_asdf.load_asdf(dict(data=data, wcs=gw, meta={}),
                                logger=_logger)
    else:
        img = AstroImage.AstroImage(logger=_logger)
        img.load_nddata(NDData(data, wcs=gw))
    assert img.wcs.wcs is gw
    assert img.wcs.coordsys == name
    _check_same(img.wcs, _wcs('astropy', dict(_base2d, EQUINOX=equinox)))
