#
# Settings.py -- Simple class to manage stateful user preferences.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import os
import re
import ast
import bisect

import numpy as np

from . import Callback
from . import Bunch

unset_value = "^^UNSET^^"
regex_assign = re.compile(r'^([a-zA-Z_]\w*)\s*=\s*(\S.*)$')
regex_array = re.compile(r'^\s*array\((\[.*\])\s*(,\s*dtype=(.+)\s*)?\)\s*$',
                         flags=re.DOTALL)
# a section heading: [name]
regex_section = re.compile(r'^\[\s*([a-zA-Z_][\w.\-]*)\s*\]$')


class SettingError(Exception):
    pass


class Setting(Callback.Callbacks):

    def __init__(self, value=unset_value, name=None, logger=None,
                 check_fn=None):
        Callback.Callbacks.__init__(self)

        self.value = value
        self._unset = np.isscalar(value) and value == unset_value
        self.name = name
        self.logger = logger
        if check_fn is None:
            check_fn = self._check_none
        self.check_fn = check_fn

        # For callbacks
        for name in ('set', ):
            self.enable_callback(name)

    def _check_none(self, value):
        return value

    def set(self, value, callback=True):
        self.value = self.check_fn(value)
        if callback:
            self.make_callback('set', value)

    def get(self, *args):
        if self._unset:
            if len(args) == 0:
                raise KeyError("setting['%s'] value is not set!" % (
                    self.name))
            else:
                if len(args) != 1:
                    raise SettingError("Illegal parameter use to get(): %s" % (
                        str(args)))
                return args[0]
        return self.value

    def __repr__(self):
        return repr(self.value)

    def __str__(self):
        return str(self.value)


class SettingGroup:
    """A group of settings, which can be read from and saved to a file.

    A group can have *sections* (see `get_section`): named groups of
    settings of their own, which are saved in the same file under a
    ``[name]`` heading.  The settings before the first heading of a file
    are those of the group itself.

    Files written before sections were used have all the settings at the
    top.  A section then takes over a setting from the top of the file
    when it declares that setting (with `add_defaults`, `set_defaults` or
    `setdefault`), and the setting is saved in the section from then on.

    Getting or setting a key that a group doesn't have looks for it in the
    group that the sections belong to, and in its other sections, so that
    code written before the sections keeps working.

    The comments and the layout of the file that was read are kept when the
    settings are saved: each setting keeps the comment lines above it, and
    the text of its value as written, if the value hasn't changed (see
    `save`).

    Parameters
    ----------
    name : str or None
        The name of the group (of the section, for a section).
    logger : `~logging.Logger` or None
        Logger for errors and warnings.
    preffile : str or None
        The path of the file the settings are read from and saved to.
    parent : `SettingGroup` or None
        For a section, the group it belongs to (see `get_section`).
    """

    def __init__(self, name=None, logger=None, preffile=None, parent=None):
        self.name = name
        self.logger = logger
        self.preffile = preffile
        self.parent = parent
        # True once the settings have been read from `preffile`
        self.loaded = False

        # TODO: add group change callback?
        self.group = Bunch.Bunch()
        self._group_b = Bunch.Bunch()
        # the sections, by name (in the order they were made)
        self.sections = {}
        # the values of the settings read from the top of the file, which
        # a section can take over (see setdefault())
        self._legacy = {}
        # the layout of the part of the file read for this group (its
        # comments, and the text of its settings), or None
        self._layout = None
        # the names of the sections, in the order of the file read
        self._file_order = []

    def get_section(self, name):
        """Get the section `name` of these settings, making it if needed.

        Parameters
        ----------
        name : str
            The name of the section: the heading ``[name]`` in the file.

        Returns
        -------
        section : `SettingGroup`
            The settings of the section.
        """
        if self.parent is not None:
            # (sections of a section are those of the top group)
            return self.parent.get_section(name)
        if regex_section.match(f"[{name}]") is None or \
                name in ('True', 'False', 'None'):
            raise SettingError(f"not a valid section name: {name!r}")
        section = self.sections.get(name, None)
        if section is None:
            section = SettingGroup(name=name, logger=self.logger,
                                   parent=self)
            self.sections[name] = section
        return section

    def has_section(self, name):
        """True if these settings have a section named `name`."""
        return name in self._root().sections

    def section_names(self):
        """The names of the sections of these settings."""
        return list(self._root().sections.keys())

    def _root(self):
        return self if self.parent is None else self.parent

    def _find(self, key):
        """The group that holds `key`: this group, else the top group or
        one of its sections (in that order), else None.
        """
        if key in self.group:
            return self
        root = self._root()
        for grp in [root] + list(root.sections.values()):
            if grp is not self and key in grp.group:
                return grp
        return None

    def _target(self, holder, other):
        """Where a setting of `holder` goes in `other`, when settings are
        copied or shared: the section of the same name, for a section of
        this group; otherwise `other` itself.
        """
        if holder is not self and holder.parent is self and \
                other.parent is None:
            return other.get_section(holder.name)
        return other

    def _adopt(self, key):
        """Take over `key` from the top group into this section, if the top
        group has it (e.g. it was read from the top of an older file, or set
        there before the section declared it).  Returns True if it did.
        """
        root = self.parent
        if root is None or (key not in root.group and
                            key not in root._legacy):
            return False
        setting = root.group.pop(key, None)
        root._group_b.pop(key, None)
        if setting is None:
            # (another section has taken it over already)
            setting = Setting(value=root._legacy[key], name=key,
                              logger=self.logger)
        else:
            # it keeps its value and callbacks
            setting.add_callback = setting._add_callback
        self._mk_add_callback(key, setting)
        self.group[key] = setting
        self._group_b[key] = setting
        self._take_entry(key)
        return True

    def _take_entry(self, key):
        """Move the text of `key` in the file (with its comments) from the
        top group into this section, where it goes in the order of the file.
        """
        root = self.parent
        if root._layout is None:
            return
        entries = root._layout.entries
        idx = [i for i, entry in enumerate(entries) if entry.key == key]
        if len(idx) == 0:
            # (another section has taken it over already)
            return
        entry = entries.pop(idx[0])
        if self._layout is None:
            self._layout = _Layout()
        entries = self._layout.entries
        pos = bisect.bisect([e.line_no for e in entries], entry.line_no)
        entries.insert(pos, entry)

    def add_settings(self, **kwdargs):
        for key, value in kwdargs.items():
            if key not in self.group:
                setting = Setting(value=value, name=key,
                                  logger=self.logger)
                self._mk_add_callback(key, setting)
                self.group[key] = setting
            # add to backup group
            if key not in self._group_b:
                self._group_b[key] = setting

    def keys(self):
        return self.group.keys()

    def _mk_add_callback(self, key, setting):
        setting._add_callback = setting.add_callback

        def _add_callback(*args, **kwargs):
            self.group[key]._add_callback(*args, **kwargs)
            self._group_b[key]._add_callback(*args, **kwargs)

        setting.add_callback = _add_callback

    def share_settings(self, other, keylist=None, include_callbacks=True,
                       callback=True):
        """Sharing settings with `other`
        """
        if keylist is None:
            keylist = list(self.group.keys())
            if self.parent is None:
                for section in self.sections.values():
                    section.share_settings(self._target(section, other),
                                           include_callbacks=include_callbacks,
                                           callback=callback)
        pairs = []
        for key in keylist:
            holder = self._find(key)
            if holder is None:
                raise KeyError(key)
            target = self._target(holder, other)
            if key not in target.group and not target._adopt(key):
                target.add_settings(**{key: holder.group[key].value})
            pairs.append((key, holder, target))
        if include_callbacks:
            for key, holder, target in pairs:
                oset, mset = target.group[key], holder.group[key]
                target.group[key] = mset
                oset.merge_callbacks_to(mset)
        if callback:
            # make callbacks only after all items are set in the group
            # TODO: only make callbacks for values that changed?
            for key, holder, target in pairs:
                target.group[key].make_callback('set', target.group[key].value)

    def unshare_settings(self, keylist=None, callback=True):
        if keylist is None:
            keylist = self._group_b.keys()
        for key in keylist:
            # copy value from current setting, while restoring old setting
            if self.group[key] is not self._group_b[key]:
                value = self.group[key].value
                self.group[key] = self._group_b[key]
                self.group[key].set(value, callback=False)
        if callback:
            # make callbacks only after all items are set in the group
            # TODO: only make callbacks for values that changed?
            for key in keylist:
                self.group[key].make_callback('set', self.group[key].value)

    def copy_settings(self, other, keylist=None, include_callbacks=False,
                      callback=True):
        if keylist is None:
            keylist = list(self.group.keys())
            if self.parent is None:
                # (and the sections, into the same sections of `other`)
                for section in self.sections.values():
                    section.copy_settings(self._target(section, other),
                                          include_callbacks=include_callbacks,
                                          callback=callback)
        by_target = {}
        for key in keylist:
            holder = self._find(key)
            if holder is None:
                raise KeyError(key)
            target = self._target(holder, other)
            d = by_target.setdefault(id(target), (target, holder, {}))[2]
            d[key] = holder.group[key].get()

        for target, holder, d in by_target.values():
            if include_callbacks:
                for key in d:
                    oset, mset = target.group[key], holder.group[key]
                    mset.merge_callbacks_to(oset)
            target.set_dict(d, callback=callback)

    def setdefault(self, key, value):
        """Declare the setting `key` in this group, with the default
        `value`, and return its value.

        A section takes over a setting of the same name read from the top
        of an older file (see `SettingGroup`).
        """
        if key in self.group or self._adopt(key):
            return self.group[key].get(value)
        else:
            d = {key: value}
            self.add_settings(**d)
            return self.group[key].get(value)

    def add_defaults(self, **kwdargs):
        for key, value in kwdargs.items():
            self.setdefault(key, value)

    def set_defaults(self, **kwdargs):
        return self.add_defaults(**kwdargs)

    def get_setting(self, key):
        holder = self._find(key)
        if holder is None:
            raise KeyError(key)
        return holder.group[key]

    def get(self, *args):
        key = args[0]
        holder = self._find(key)
        if len(args) == 1:
            if holder is None:
                raise KeyError(key)
            return holder.group[key].get()
        else:
            if holder is not None:
                return holder.group[key].get(*args[1:])
            if len(args) > 2:
                raise SettingError("Illegal parameter use to get(): %s" % (
                    str(args)))
            return args[1]

    def get_dict(self, keylist=None):
        if keylist is None:
            return dict([[name, self.group[name].value]
                         for name in self.group.keys()])
        return dict([[name, self.get_setting(name).value]
                     for name in keylist])

    def get_all_dict(self):
        """All the settings of the group, with those of its sections, in
        one dict (as they were in a file without sections).  A setting at
        the top comes before one of the same name in a section, and a
        section made earlier before one made later.
        """
        root = self._root()
        d = {}
        for grp in reversed([root] + list(root.sections.values())):
            d.update(grp.get_dict())
        return d

    def set_dict(self, d, callback=True):
        settings = []
        for key, value in d.items():
            holder = self._find(key)
            if holder is None:
                self.setdefault(key, value)
                holder = self
            else:
                holder.group[key].set(value, callback=False)
            settings.append((holder.group[key], value))

        if callback:
            # make callbacks only after all items are set in the group
            for setting, value in settings:
                setting.make_callback('set', value)

    def set(self, callback=True, **kwdargs):
        self.set_dict(kwdargs, callback=callback)

    def __getitem__(self, key):
        return self.get_setting(key).value

    def __setitem__(self, key, value):
        self.get_setting(key).set(value)

    # TODO: Should deprecate this and encourage __contains__ like Python dict
    def has_key(self, key):
        return self._find(key) is not None

    def __contains__(self, key):
        return self._find(key) is not None

    def clear_callbacks(self, keylist=None):
        if keylist is None:
            keylist = self.group.keys()

        for key in keylist:
            self.group[key].clear_callback('set')

    def load(self, onError='raise', buf=None):
        """Load settings from the preferences file, or from a buffer.

        Parameters
        ----------
        onError : str
            What to do if the settings cannot be loaded: 'raise' raises a
            `SettingError`, 'warn' logs a warning and 'silent' does nothing.
        buf : str or None
            If given, the settings are read from this text instead of from
            the preferences file.
        """
        if self.parent is not None:
            # a section is read with the file of its group
            return self.parent.load(onError=onError, buf=buf)
        try:
            from_file = buf is None
            if from_file:
                with open(self.preffile, 'r') as in_f:
                    buf = in_f.read()
            doc = _parse_document(buf)
            self._load_dicts(doc.top, doc.sections)
            self._set_layouts(doc.layouts)
            if from_file:
                self.loaded = True

        except Exception as e:
            errmsg = "Error loading settings file (%s): %s" % (
                self.preffile, str(e))
            if onError == 'silent':
                pass
            elif onError == 'warn':
                self.logger.warning(errmsg)
            else:
                raise SettingError(errmsg)

    def _load_dicts(self, top, sections):
        """Set the settings read from a file: `top`, a dict of the settings
        at the top of the file, and `sections`, a dict of a dict of settings
        for each section.
        """
        d = {}
        for key, value in top.items():
            holder = None
            for section in self.sections.values():
                if key in section.group:
                    holder = section
            if holder is not None:
                # (a section has taken it over already)
                holder.set_dict({key: value})
                self._legacy[key] = value
            else:
                self._legacy[key] = value
                d[key] = value
        # (only into this group: not into a section, through the fallback)
        for key, value in d.items():
            if key in self.group:
                self.group[key].set(value, callback=False)
            else:
                self.add_settings(**{key: value})
        for key, value in d.items():
            self.group[key].make_callback('set', value)

        for name, sd in sections.items():
            section = self.get_section(name)
            for key, value in sd.items():
                if key in section.group:
                    section.group[key].set(value, callback=False)
                else:
                    section.add_settings(**{key: value})
            for key, value in sd.items():
                section.group[key].make_callback('set', value)

    def _set_layouts(self, layouts):
        """Keep the layouts of the file read (see `_parse_document`)."""
        self._layout = layouts.get(None, None)
        self._file_order = [name for name in layouts if name is not None]
        for name, section in self.sections.items():
            section._layout = layouts.get(name, None)
        # the settings at the top of the file that a section has already
        # taken over (see _load_dicts) go to the section, with their text
        for section in self.sections.values():
            for key in list(section.group.keys()):
                if key in self._legacy:
                    section._take_entry(key)

    def _check(self, d):
        if isinstance(d, dict):
            for key, value in d.items():
                d[key] = self._check(value)
            return d
        try:
            if np.isnan(d):
                return 0.0
            elif np.isinf(d):
                return 0.0
        except Exception:
            pass
        return d

    def _save(self, out_f, keys, d):
        for key in keys:
            val_s = repr(d[key])
            out_f.write("%s = %s\n" % (key, val_s))

    def _render(self, lines, d):
        """Add the lines of the settings `d` of this group to `lines`: in the
        layout of the file read, if there is one, and then those that are
        not in it (sorted, for easy reading/editing).
        """
        layout = self._layout
        written = set()
        if layout is not None:
            for entry in layout.entries:
                if entry.key not in d or entry.key in written:
                    # (the setting is gone, or is written twice in the file)
                    continue
                lines.extend(entry.pre)
                val_s = repr(d[entry.key])
                if val_s == entry.val_repr:
                    # unchanged: keep its text as written
                    lines.extend(entry.text)
                else:
                    lines.append("%s = %s" % (entry.key, val_s))
                written.add(entry.key)
        for key in sorted(d.keys()):
            if key not in written:
                lines.append("%s = %s" % (key, repr(d[key])))
        if layout is not None:
            lines.extend(layout.tail)

    def _save_all(self, out_f, keylist):
        # the settings of this group, then those of each section, under
        # its heading
        d = self.get_dict(keylist=keylist)
        # sanitize data -- hard to parse NaN or Inf
        self._check(d)
        lines = []
        if self._layout is not None:
            # the comments at the beginning of the file
            lines.extend(self._layout.head)
        self._render(lines, d)
        if keylist is None:
            # the sections of the file read first, in its order
            names = [name for name in self._file_order
                     if name in self.sections]
            names.extend([name for name in self.sections
                          if name not in names])
            for name in names:
                section = self.sections[name]
                layout = section._layout
                sd = section.get_dict()
                if len(sd) == 0 and (layout is None or
                                     layout.heading is None):
                    continue
                self._check(sd)
                head = [] if layout is None else layout.head
                if len(head) == 0 and len(lines) > 0 and \
                        len(lines[-1].strip()) > 0:
                    lines.append('')
                lines.extend(head)
                if layout is None or layout.heading is None:
                    lines.append("[%s]" % (name))
                else:
                    lines.append(layout.heading)
                section._render(lines, sd)
        if len(lines) > 0:
            out_f.write('\n'.join(lines) + '\n')

    def save(self, keylist=None, output=None):
        """Save the settings to the preferences file, or to `output`.

        The settings of the sections are saved too, each under its
        ``[name]`` heading (unless `keylist` is given).  Saving a section
        saves all the settings of its group.

        If the settings were read from a file, its comments and layout are
        kept: each setting is written where it was, with the comment lines
        above it, and with the text of its value as written if its value
        hasn't changed (a changed value is written on one line).  The
        settings that weren't in the file are written after the others of
        their group or section, and the new sections at the end.  A setting
        that a section took over from the top of an older file moves to the
        section with its comments.

        Parameters
        ----------
        keylist : list of str or None
            If given, only these settings of the group are saved.
        output : str, file-like or None
            A path or a file to write to, instead of the preferences file.
        """
        if self.parent is not None:
            return self.parent.save(output=output)
        try:
            if output is None:
                output = self.preffile
            if isinstance(output, str):
                with open(output, 'w') as out_f:
                    self._save_all(out_f, keylist)
            else:
                self._save_all(output, keylist)

        except Exception as e:
            errmsg = "Error writing settings output: %s" % (str(e))
            self.logger.error(errmsg)


class Preferences:

    def __init__(self, basefolder=None, logger=None):
        self.folder = basefolder
        self.logger = logger
        self.settings = Bunch.Bunch(caseless=True)

    def set_defaults(self, category, **kwdargs):
        self.settings[category].add_defaults(**kwdargs)

    def get_settings(self, category):
        return self.settings[category]

    def remove_settings(self, category):
        del self.settings[category]

    def get_dict_category(self, category):
        # (with the settings of the sections)
        return self.settings[category].get_all_dict()

    def create_category(self, category):
        if category not in self.settings:
            suffix = '.cfg'
            path = os.path.join(self.folder, category + suffix)
            self.settings[category] = SettingGroup(logger=self.logger,
                                                   name=category,
                                                   preffile=path)
        return self.settings[category]

    def rename_category(self, category, new_category):
        """Rename a category of settings, and its saved file.

        The settings of `category` (and its file, if it has been saved)
        become those of `new_category`, replacing any there were.

        Parameters
        ----------
        category : str
            The name of the category to rename.

        new_category : str
            The new name of the category.

        Returns
        -------
        settings : `~ginga.misc.Settings.SettingGroup`
            The settings, under their new name.

        """
        settings = self.settings[category]
        del self.settings[category]
        self.settings[new_category] = settings
        settings.name = new_category

        old_path = settings.preffile
        if old_path is not None:
            new_path = os.path.join(os.path.dirname(old_path),
                                    new_category + '.cfg')
            settings.preffile = new_path
            if old_path != new_path and os.path.exists(old_path):
                os.replace(old_path, new_path)
        return settings

    def get_base_folder(self):
        return self.folder

    def get_dict(self):
        return dict([[name, self.settings[name].get_all_dict()] for name in
                     self.settings.keys()])


def strip_comments(lines):
    """Strips all blank lines and comments from `lines`.

    Parameters
    ----------
    lines : iterable of str
        The input file, stripped into lines

    Returns
    -------
    results : iterable of (int, str)
        An iterable containing tuples of (line number, text)
    """
    for line_no, line in enumerate(lines):
        line = line.strip()
        if len(line) == 0 or line.startswith('#'):
            continue
        yield (line_no, line)


def make_assignments(results):
    """Makes line_no, kwd, value string triples.

    Parameters
    ----------
    results: iterable of (int, str)
        Output of `strip_comments()`

    Returns
    -------
    results: iterable of (int, str, str)
        An iterable containing tuples of (line_number, kwd, val_str)
    """
    building = False
    kwd, vals, n = None, [], 0
    for line_no, line in results:
        match = regex_assign.match(line)
        if match:
            if building:
                yield n, kwd, ' '.join(vals)

            building = True
            n = line_no
            kwd, val = match.groups()
            vals = [val]
        else:
            if building:
                vals.append(line)
            else:
                raise Exception("Unexpected syntax on line {}: {}".format(line_no, line))

    if len(vals) > 0:
        yield n, kwd, ' '.join(vals)


def _eval_value(val_s):
    """The value of the setting written as `val_s`: a Python literal, or a
    numpy ``array(...)``."""
    match = regex_array.match(val_s)
    if match:
        data, _x, dtype = match.groups()
        # special case for parsing numpy arrays
        return np.asarray(ast.literal_eval(data), dtype=dtype)
    return ast.literal_eval(val_s)


def _is_complete(val_s):
    """True if `val_s` is a whole value (not one continued on the next
    line)."""
    try:
        _eval_value(val_s)
        return True
    except Exception:
        return False


class _Entry:
    """A setting in a file: its key, the lines above it (comments and blank
    lines), the lines of its text, the repr() of its value and the number
    of its first line."""

    def __init__(self, key, pre, line, line_no):
        self.key = key
        self.pre = pre
        self.text = [line]
        self.val_repr = None
        self.line_no = line_no


class _Layout:
    """The layout of a section of a file (or of the part before the first
    heading): the lines before its heading, its heading line, its settings
    (`_Entry`) and the lines after them, at the end of the file.  For the
    part before the first heading, `head` is the comment at the beginning
    of the file, and `heading` is None."""

    def __init__(self):
        self.head = []
        self.heading = None
        self.entries = []
        self.tail = []


def _split_header(lines):
    """Split the lines before the first setting or heading of a file into
    the comment at the beginning of the file (up to its first blank line
    after a comment) and the rest (the comment of that setting or heading).
    """
    i = 0
    while i < len(lines) and len(lines[i].strip()) == 0:
        i += 1
    j = i
    while j < len(lines) and len(lines[j].strip()) > 0:
        j += 1
    if j == i or j == len(lines):
        # no comment at the beginning, or one that touches the setting
        return [], lines
    while j < len(lines) and len(lines[j].strip()) == 0:
        j += 1
    return lines[:j], lines[j:]


def _parse_document(buf):
    """Read the text `buf` of a settings file, with its layout.

    A line ``[name]`` starts the section `name`; the settings before the
    first such line are at the top.  A line that looks like ``[name]`` but
    follows a value that is not complete yet (e.g. a list that goes on over
    several lines) is part of that value.

    Returns
    -------
    doc : `~ginga.misc.Bunch.Bunch`
        With ``top`` (a dict of the settings at the top), ``sections`` (for
        each section, by name, a dict of its settings) and ``layouts`` (the
        `_Layout` of the top, as None, and of each section, in the order of
        the file).
    """
    lines = buf.split('\n')
    if len(lines) > 0 and lines[-1] == '':
        # (the end of the last line)
        lines = lines[:-1]
    top, sections = {}, {}
    layouts = {None: _Layout()}
    layout, values = layouts[None], top
    first = True
    pending = []
    entry, vals = None, []

    def _finish():
        # (closure: the parsing state)
        val_s = '\n'.join(vals)
        try:
            val = _eval_value(val_s)
        except Exception as e:
            raise SettingError("bad value for '{}' on line {}: {}".format(
                entry.key, entry.line_no + 1, e))
        entry.val_repr = repr(val)
        values[entry.key] = val
        layout.entries.append(entry)

    for line_no, raw in enumerate(lines):
        line = raw.strip()
        if len(line) == 0 or line.startswith('#'):
            pending.append(raw)
            continue
        if first:
            layouts[None].head, pending = _split_header(pending)
            first = False

        match = regex_section.match(line)
        if match and match.group(1) not in ('True', 'False', 'None') and \
                (entry is None or _is_complete('\n'.join(vals))):
            if entry is not None:
                _finish()
            entry, vals = None, []
            name = match.group(1)
            if name in layouts:
                # a section that appeared before goes on: its lines are
                # those of the next setting
                layout, values = layouts[name], sections[name]
                continue
            layout = _Layout()
            layout.head, layout.heading = pending, raw
            pending = []
            layouts[name] = layout
            values = sections.setdefault(name, {})
            continue

        match = regex_assign.match(line)
        if match:
            if entry is not None:
                _finish()
            kwd, val = match.groups()
            entry = _Entry(kwd, pending, raw, line_no)
            pending = []
            vals = [val]
        elif entry is not None:
            # a value that goes on (with any comments within it)
            entry.text.extend(pending)
            pending = []
            entry.text.append(raw)
            vals.append(line)
        else:
            raise SettingError("Unexpected syntax on line {}: {}".format(
                line_no + 1, line))

    if entry is not None:
        _finish()
    if first:
        # (only comments)
        layouts[None].head, pending = _split_header(pending)
    layout.tail = pending
    return Bunch.Bunch(top=top, sections=sections, layouts=layouts)


def parse_settings(buf):
    """Read the settings written in `buf` (the text of a settings file).

    Returns
    -------
    top : dict
        The settings before the first section heading.
    sections : dict
        For each section, by name (in the order of the file), a dict of its
        settings.
    """
    doc = _parse_document(buf)
    return doc.top, doc.sections


def eval_assignments(results):
    """Makes kwd, value pairs.

    Parameters
    ----------
    results: iterable of (int, str, str)
        Output of `make_assignments()`

    Returns
    -------
    results: iterable of (str, val)
        An iterable containing tuples of (kwd, val)
    """
    for line_no, kwd, val_s in results:
        match = regex_array.match(val_s)
        if match:
            data, _x, dtype = match.groups()
            # special case for parsing numpy arrays
            val = np.asarray(ast.literal_eval(data), dtype=dtype)
        else:
            val = ast.literal_eval(val_s)

        yield kwd, val
