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


def check_title_pos(pos):
    """Check the position of the title of a frame.

    Parameters
    ----------
    pos : float
        The part of the free space that is to the left of the title, from
        0.0 (title at the left) to 1.0 (at the right)

    Returns
    -------
    pos : float
        The same position

    Raises
    ------
    ValueError
        If the position is outside of these limits
    """
    pos = float(pos)
    if not 0.0 <= pos <= 1.0:
        raise ValueError(f"title position should be from 0.0 to 1.0: {pos}")
    return pos


def check_scroll_pos(pos):
    """Check a position to scroll to.

    Parameters
    ----------
    pos : float
        The position, from 0.0 (the start) to 1.0 (the end)

    Returns
    -------
    pos : float
        The same position

    Raises
    ------
    ValueError
        If the position is outside of these limits
    """
    pos = float(pos)
    if not 0.0 <= pos <= 1.0:
        raise ValueError(f"scroll position should be from 0.0 to 1.0: {pos}")
    return pos
