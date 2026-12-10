#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""
Deprecated: the 'astropy' WCS wrapper now does everything that this one did
(e.g. it supports GWCS), and this is just another name for it.
"""
import warnings

from ginga.util.wcsmod import common
from ginga.util.wcsmod.wcs_astropy import AstropyWCS, coord_types

warnings.warn("The 'astropy_ape14' WCS wrapper is deprecated: use 'astropy', "
              "which now includes its features",
              DeprecationWarning, stacklevel=2)

# register our WCS with ginga
common.register_wcs('astropy_ape14', AstropyWCS, coord_types)
