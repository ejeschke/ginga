# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
See the logging output of the reference viewer.

**Plugin Type: Global**

``Log`` is a global plugin.  Only one instance can be opened.

**Usage**

The ``Log`` plugin builds a UI that includes a large scrolling text widget
showing the active output of the logger.  The latest output shows up at
the bottom.  This can be useful for troubleshooting problems.

Each line shows, after the time and level of the message, the *logging
area* it comes from (``-`` if none): e.g. ``render`` (the rendering of the
viewers), ``viewer.image`` (an image viewer), ``data.image`` (an image),
``plugin.pick`` (the ``Pick`` plugin) or ``ginga`` (the reference viewer
itself).  The level of each area can be set apart from the rest.

The controls are:

* "Level" sets the level of the messages shown here: "Error", "Warn",
  "Info" or "Debug", from the fewest messages to the most.  It does not
  change what is written to the log file (``--log``) or to the terminal
  (``--stderr``), whose level is set with ``--loglevel``.  It starts at
  the ``loglevel`` setting in ``general.cfg`` (INFO by default).
* "History" sets how many messages to keep (e.g. keep only the last 1000
  messages).
* "Area" chooses a logging area, and "Area level" sets its level: the
  level of its messages wherever they are written (here, in the log file
  and in the terminal).  "Default" makes it follow the level of the area
  it is part of (e.g. ``viewer`` for ``viewer.image``), or else the level
  of the rest.  An area that is part of another follows the level that
  one is given, unless it has a level of its own.
* "Only this area", if checked, shows only the messages of the area
  chosen with "Area" (and of the areas that are part of it).
* "Auto scroll", if checked, will cause the large text widget to scroll to
  the end as new log messages are added.  Uncheck this if you want to
  peruse the older messages and study them.
* "Clear" clears the messages, so that only new ones show up.
* "Save" saves the messages shown to a file.

"""
import logging
from collections import deque

from ginga import GingaPlugin
from ginga.gw import Widgets
from ginga.misc import log
from ginga.locale.localize import _tr

__all__ = ['Log']


class Log(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        # superclass defines some variables for us, like logger
        super(Log, self).__init__(fv)

        self.histlimit = 1000
        self.histmax = 10000
        self.levels = (('Error', logging.ERROR),
                       ('Warn', logging.WARN),
                       ('Info', logging.INFO),
                       ('Debug', logging.DEBUG))
        self.area_levels = (('Default', logging.NOTSET),) + self.levels
        self.autoscroll = True
        self.only_area = False
        self.area = None
        self.tw = None
        # the messages kept: (area, text) for each
        self._entries = deque([], self.histlimit)
        # the logging areas listed under "Area", and the names of the
        # areas of the messages seen
        self._areas = []
        self._seen = set()
        self.gui_up = False

    def build_gui(self, container):
        vbox = Widgets.VBox()

        self.msg_font = self.fv.get_font('fixed', 12)
        tw = Widgets.TextArea(wrap=False, editable=False)
        tw.set_font(self.msg_font)
        tw.set_limit(self.histlimit)
        self.tw = tw

        vbox.add_widget(self.tw, stretch=1)

        captions = (('Level:', 'label', 'Level', 'combobox',
                     'History:', 'label', 'History', 'spinbutton'),
                    ('Area:', 'label', 'Area', 'combobox',
                     'Area level:', 'label', 'Area level', 'combobox'),
                    ('Only this area', 'checkbutton',
                     'Auto scroll', 'checkbutton'),
                    ('Clear', 'button', 'Save', 'button'),
                    )
        w, b = Widgets.build_info(captions)
        self.w.update(b)

        combobox = b.level
        for (name, level) in self.levels:
            combobox.append_text(name)
        combobox.set_index(self._level_index(self.fv.get_gui_loglevel()))
        combobox.add_callback('activated', self.set_loglevel_cb)
        combobox.set_tooltip(_tr("Set the level of the messages shown"))

        spinbox = b.history
        spinbox.set_limits(100, self.histmax, incr_value=10)
        spinbox.set_value(self.histlimit)
        spinbox.add_callback('value-changed', self.set_history_cb)
        spinbox.set_tooltip(_tr("Set the logging history line limit"))

        combobox = b.area
        # (there are many areas: scroll through them)
        combobox.set_dropdown_limit(20)
        combobox.add_callback('activated', self.set_area_cb)
        combobox.set_tooltip(_tr("Choose a logging area"))

        combobox = b.area_level
        for (name, level) in self.area_levels:
            combobox.append_text(name)
        combobox.add_callback('activated', self.set_area_level_cb)
        combobox.set_tooltip(_tr("Set the level of the logging area"))

        btn = b.only_this_area
        btn.set_state(self.only_area)
        btn.add_callback('activated', self.set_only_area_cb)
        btn.set_tooltip(_tr("Show only the messages of the logging area"))

        btn = b.auto_scroll
        btn.set_state(self.autoscroll)
        btn.set_tooltip(_tr("Scroll the log window automatically"))
        btn.add_callback('activated', self.set_autoscroll_cb)

        btn = b.clear
        btn.add_callback('activated', lambda w: self.clear())
        btn.set_tooltip(_tr("Clear the log history"))

        btn = b.save
        btn.add_callback('activated', lambda w: self.w.save_fs.popup())
        btn.set_tooltip(_tr("Save the messages shown to a file"))
        vbox.add_widget(w, stretch=0)

        fs = Widgets.FileDialog(title=_tr("Save log"))
        fs.set_mode('save')
        fs.set_directory('.')
        fs.set_filename('ginga_log.txt')
        fs.add_callback('activated', self._save_cb)
        self.w.save_fs = fs

        btns = Widgets.HBox()
        btns.set_border_width(4)
        btns.set_spacing(4)

        btn = Widgets.Button(_tr("Close"))
        btn.add_callback('activated', lambda w: self.close())
        btns.add_widget(btn)
        btn = Widgets.Button(_tr("Help"))
        btn.add_callback('activated', lambda w: self.help())
        btns.add_widget(btn, stretch=0)
        btns.add_widget(Widgets.Label(''), stretch=1)
        vbox.add_widget(btns, stretch=0)

        container.add_widget(vbox, stretch=1)
        self.gui_up = True

    def _level_index(self, level):
        # the index of the first of our levels at or below `level` (e.g.
        # "Info" for 20, or for 25), so that nothing is hidden
        if level is None:
            level = logging.INFO
        for i, (name, lvl) in enumerate(self.levels):
            if lvl <= level:
                return i
        return len(self.levels) - 1

    def set_history(self, histlimit):
        if histlimit > self.histmax:
            raise Exception(
                "Limit exceeds maximum value of %d" % (self.histmax))
        self.histlimit = histlimit
        self._entries = deque(self._entries, histlimit)
        self.logger.debug("Logging history limit set to %d", histlimit)
        if self.tw is not None:
            self.tw.set_limit(histlimit)

    def set_history_cb(self, w, val):
        self.set_history(val)

    def set_loglevel_cb(self, w, index):
        name, level = self.levels[index]
        self.fv.set_gui_loglevel(level)
        self.logger.info("Log pane level changed to '%s'", name)

    def set_area_cb(self, w, index):
        self.area = self._areas[index]
        self._show_area_level()
        if self.only_area:
            self._redisplay()

    def _show_area_level(self):
        if self.area is None:
            return
        level = log.get_child(self.fv.logger, self.area).level
        levels = [lvl for name, lvl in self.area_levels]
        self.w.area_level.set_index(levels.index(level)
                                    if level in levels else 0)

    def set_area_level_cb(self, w, index):
        if self.area is None:
            return
        name, level = self.area_levels[index]
        log.set_levels(self.fv.logger, {self.area: level})
        self.logger.info("Logging area '%s' level changed to '%s'",
                         self.area, name)

    def set_only_area_cb(self, w, val):
        self.only_area = val
        self._redisplay()

    def set_autoscroll_cb(self, w, val):
        self.autoscroll = val

    def _shows(self, area):
        # whether a message of the logging area `area` is shown
        if not self.only_area or self.area is None:
            return True
        return area is not None and (area == self.area or
                                     area.startswith(self.area + '.'))

    def log(self, text):
        self.log_entries([(None, text)])

    def log_entries(self, entries):
        """Add log messages: an ``(area, text)`` for each, the logging area
        of the message (`None` if not known) and its text.
        """
        self._entries.extend(entries)
        new = {area for area, text in entries} - self._seen
        if new:
            self._seen |= new
            if self.gui_up:
                self._update_areas()
        if self.gui_up:
            text = '\n'.join(text for area, text in entries
                             if self._shows(area))
            if len(text) > 0:
                self.tw.append_text(text + '\n', autoscroll=self.autoscroll)

    def _redisplay(self):
        if not self.gui_up:
            return
        self.tw.clear()
        text = '\n'.join(text for area, text in self._entries
                         if self._shows(area))
        if len(text) > 0:
            self.tw.append_text(text + '\n', autoscroll=self.autoscroll)

    def _update_areas(self):
        # list the logging areas made so far, and those of the viewers and
        # data objects even if there is none of them yet
        from ginga.ImageView import ImageViewBase
        from ginga.table.TableView import TableViewBase
        from ginga.plot.PlotView import PlotViewBase
        from ginga.BaseImage import BaseImage
        from ginga.table.AstroTable import AstroTable
        from ginga.plot.Plotable import Plotable

        areas = set(log.get_areas(self.fv.logger))
        for cls in (ImageViewBase, TableViewBase, PlotViewBase,
                    BaseImage, AstroTable, Plotable):
            parts = cls.log_area.split('.')
            areas.update('.'.join(parts[:i + 1]) for i in range(len(parts)))
        areas = sorted(areas)
        if areas == self._areas:
            return
        self._areas = areas
        combobox = self.w.area
        combobox.clear()
        for area in areas:
            combobox.append_text(area)
        if self.area not in areas:
            self.area = areas[0] if len(areas) > 0 else None
        if self.area is not None:
            combobox.set_index(areas.index(self.area))
        self._show_area_level()

    def _save_cb(self, w, paths):
        path = paths[0]
        text = '\n'.join(text for area, text in self._entries
                         if self._shows(area))
        try:
            with open(path, 'w', encoding='utf-8') as out_f:
                out_f.write(text + '\n' if len(text) > 0 else '')
        except Exception as e:
            self.fv.show_error("Error saving log to '%s': %s" % (path, e))
            return
        self.logger.info("Saved log to '%s'", path)

    def clear(self):
        if self.gui_up:
            self.tw.clear()
        self._entries.clear()
        return True

    def start(self):
        self._update_areas()
        self._redisplay()

    def stop(self):
        self.tw = None
        self.gui_up = False

    def close(self):
        self.fv.stop_global_plugin(str(self))
        return True

    def __str__(self):
        return 'log'

# END
