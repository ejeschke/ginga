#
# mode_base.py -- base class for defining modes
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.

import math

from ginga.events import ScrollEvent


class Mode:
    """Base class for defining a mode
    """

    # this should match that given in ~ginga.util.addons.show_mode_indicator()
    tag = '_$mode_indicator'

    @classmethod
    def is_compatible_viewer(cls, viewer):
        """Return True if this mode can be used with this viewer.
        """
        # raise NotImplementedError("Subclass should override this abstract class method!")
        return False

    def __init__(self, viewer, settings=None):
        super().__init__()

        self.viewer = viewer
        self.logger = viewer.get_logger()
        if settings is None:
            #settings = Settings.SettingGroup()
            settings = viewer.get_settings()
        self.settings = settings
        self.actions = dict()

        self._start_x = None
        self._start_y = None

    def get_docstring(self):
        import inspect
        from ginga.locale import localize

        mode_name = self.__class__.__name__
        # prefer a whole-document translation for the active language, if any
        _doc = localize.get_localized_doc(mode_name, category='modes')
        if _doc is None:
            mode_mod = inspect.getmodule(self)
            _doc = "(No docstring found)"
            if self.__class__.__doc__ is not None:
                # prefer class docstring if found
                _doc = self.__class__.__doc__
            elif mode_mod.__doc__ is not None:
                # other
                _doc = mode_mod.__doc__

        # Insert section title at the beginning
        mode_doc = ('{}\n{}\n'.format(mode_name, '=' * len(mode_name)) + _doc)
        return mode_name, mode_doc

    def get_settings(self):
        if self.settings is not None:
            return self.settings
        return self.viewer.get_settings()

    def start(self):
        """This method is called when the mode is explicitly invoked
        by the user.
        """
        raise NotImplementedError("subclass should implement this method")

    def stop(self):
        """This method is called when the mode is explicitly changed
        to a different mode (after having been started) by the user.
        """
        raise NotImplementedError("subclass should implement this method")

    def onscreen_message(self, msg, delay=None):
        self.viewer.onscreen_message(msg, delay=delay)

    def get_mode_line(self):
        canvas = self.viewer.get_private_canvas()
        indic = canvas.get_object_by_tag(self.tag)
        return indic

    def get_win_xy(self, viewer):
        x, y = viewer.get_last_win_xy()

        if not viewer.window_has_origin_upper():
            wd, ht = viewer.get_window_size()
            y = ht - y

        return x, y

    def get_direction(self, direction, rev=False):
        """
        Translate a direction in compass degrees into 'up' or 'down'.
        """
        # TODO: merge with the one in Bindings
        if (direction < 90.0) or (direction >= 270.0):
            if not rev:
                return 'up'
            else:
                return 'down'
        elif (90.0 <= direction < 270.0):
            if not rev:
                return 'down'
            else:
                return 'up'
        else:
            return 'none'

    def _pa_synth_scroll_event(self, event):

        dx, dy = float(event.delta_x), float(event.delta_y)
        amount = math.sqrt(dx ** 2.0 + dy ** 2.0)
        # in degrees, as with the scroll events of the viewer widgets: 0 is
        # up and 180 is down
        direction = math.degrees(math.atan2(dy, dx)) - 90.0
        direction = math.fmod(direction + 360.0, 360.0)

        self.logger.debug("scroll amount=%f direction=%f" % (
            amount, direction))

        # synthesize a scroll event
        event = ScrollEvent(button=event.button, state=event.state,
                            mode=event.mode, modifiers=event.modifiers,
                            direction=direction, amount=amount,
                            data_x=event.data_x, data_y=event.data_y,
                            viewer=event.viewer)
        return event
