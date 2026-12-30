#
# widget_helpers.py -- common backend routines
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#

from decimal import Decimal

DIALOG_FLAGS_ONTOP = 0x1


def slider_digits(incr_value):
    """Get the number of decimals for a slider of `float` values.

    Parameters
    ----------
    incr_value : float
        The step of the slider

    Returns
    -------
    digits : int
        Enough decimals to show each step, but at least 2
    """
    exponent = Decimal(repr(float(incr_value))).normalize().as_tuple().exponent
    return min(max(2, -exponent), 10)
