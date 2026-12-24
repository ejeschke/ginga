#
# Mixins.py -- Mixin classes for FITS viewer.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.

from ginga.events import UIEvent


def _handled(res, args):
    """Whether a UI callback handled its event: it returned True, or it
    accepted the event (``event.accept()``), if the first argument of the
    callback is an event object (as for the high-level callbacks made by
    the bindings)."""
    if res:
        return res
    return (len(args) > 0 and isinstance(args[0], UIEvent) and
            args[0].was_handled())


class UIMixin:

    def __init__(self):
        self.ui_active = False
        self.ui_viewer = set([])

        for name in ('motion', 'button-press', 'button-release',
                     'key-press', 'key-release', 'drag-drop',
                     'scroll', 'map', 'focus', 'enter', 'leave',
                     'cursor-changed'):
            self.enable_callback(name)

    def ui_is_active(self):
        return self.ui_active

    def ui_set_active(self, tf, viewer=None):
        self.ui_active = tf
        if viewer is not None:
            if tf:
                self.ui_viewer.add(viewer)
            else:
                if viewer in self.ui_viewer:
                    self.ui_viewer.remove(viewer)

    def make_ui_callback(self, name, *args, **kwargs):
        """Invoke callbacks on all objects (i.e. layers) from the top to
        the bottom, returning when the first one handles the event: when
        one of its callbacks returns True, or accepts the event (if the
        first argument is an event object).  If none handles it, then make
        the callback on our 'native' layer.  Returns whether the event was
        handled.
        """
        if hasattr(self, 'objects'):
            # Invoke callbacks on all our layers that have the UI mixin
            num = len(self.objects) - 1
            while num >= 0:
                obj = self.objects[num]
                if isinstance(obj, UIMixin) and obj.ui_is_active():
                    res = obj.make_ui_callback(name, *args, **kwargs)
                    if _handled(res, args):
                        return _handled(res, args)
                num -= 1

        if self.ui_active:
            res = super(UIMixin, self).make_callback(name, *args, **kwargs)
            return _handled(res, args)

        return False

    def make_ui_callback_viewer(self, viewer, name, *args, **kwargs):
        """Invoke callbacks on all objects (i.e. layers) from the top to
        the bottom, returning when the first one handles the event: when
        one of its callbacks returns True, or accepts the event (if the
        first argument is an event object).  If none handles it, then make
        the callback on our 'native' layer.  Returns whether the event was
        handled.
        """
        if len(self.ui_viewer) == 0 or viewer in self.ui_viewer:
            if hasattr(self, 'objects'):
                # Invoke callbacks on all our layers that have the UI mixin
                num = len(self.objects) - 1
                while num >= 0:
                    obj = self.objects[num]
                    if isinstance(obj, UIMixin) and obj.ui_is_active():
                        res = obj.make_ui_callback_viewer(viewer, name,
                                                          *args, **kwargs)
                        if _handled(res, args):
                            return _handled(res, args)
                    num -= 1

            if self.ui_active:
                # NOTE: should be this! But we'd need to make additional
                # changes
                # return super(UIMixin, self).make_callback(viewer, name, *args, **kwargs)
                res = super(UIMixin, self).make_callback(name, *args, **kwargs)
                return _handled(res, args)

        return False

    def make_callback_children(self, name, *args, **kwargs):
        """Invoke callbacks on all objects (i.e. layers) from the top to
        the bottom, returning when the first one returns True.  If none
        returns True, then make the callback on our 'native' layer.
        """
        if hasattr(self, 'objects'):
            # Invoke callbacks on all our layers
            num = len(self.objects) - 1
            while num >= 0:
                obj = self.objects[num]
                if isinstance(obj, UIMixin):
                    res = obj.make_callback_children(name, *args, **kwargs)
                    if res:
                        return res
                num -= 1

        return super(UIMixin, self).make_callback(name, *args, **kwargs)
