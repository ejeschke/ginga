"""Tests of the settings files and of the sections of a SettingGroup."""
import io

import numpy as np
import pytest

from ginga.misc import Settings
from ginga.misc import log


@pytest.fixture
def logger():
    return log.get_logger('test_settings', null=True)


def saved(settings):
    out = io.StringIO()
    settings.save(output=out)
    return out.getvalue()


old_file = """\
# an older file, with all the settings at the top
numImages = 3
color_map = 'heat'
viewer_restore_pan = False
columns = [
    [True],
    [None],
    ['a', 'b']]
unknown_key = 5
"""


def test_parse_sections():
    top, sections = Settings.parse_settings("""\
a = 1
# a comment
[one]
b = (2, 3)
c = array([1, 2], dtype=int16)

[two.three]
d = None
""")
    assert top == {'a': 1}, "settings before a heading should be at the top"
    assert list(sections.keys()) == ['one', 'two.three'], \
        "the sections should be read in the order of the file"
    assert sections['one']['b'] == (2, 3), "a value should be read"
    assert np.array_equal(sections['one']['c'], [1, 2]) and \
        sections['one']['c'].dtype == np.int16, \
        "an array, as saved with repr(), should be read"
    assert repr(np.array([1, 2], dtype=np.int16)) == \
        "array([1, 2], dtype=int16)", "the test should use the saved form"
    assert sections['two.three'] == {'d': None}, \
        "a dotted section name should be allowed"


def test_parse_continued_value():
    top, sections = Settings.parse_settings(old_file)
    assert sections == {}, \
        "lines of a value that look like headings should not start sections"
    assert top['columns'] == [[True], [None], ['a', 'b']], \
        "a value should go on over lines that look like headings"


def test_parse_heading_after_value():
    top, sections = Settings.parse_settings("a = [1,\n  2]\n[name]\nb = 1\n")
    assert top == {'a': [1, 2]} and sections == {'name': {'b': 1}}, \
        "a heading after a whole value should start a section"


def test_parse_error():
    with pytest.raises(Settings.SettingError):
        Settings.parse_settings("a = [1,\n")
    with pytest.raises(Exception):
        Settings.parse_settings("[name\n")


def test_flat_group_unchanged(logger):
    settings = Settings.SettingGroup(logger=logger)
    settings.set(b=2, a=1)
    assert saved(settings) == "a = 1\nb = 2\n", \
        "a group that wasn't read from a file should be saved sorted"
    settings = Settings.SettingGroup(logger=logger)
    settings.load(buf="b = 2\na = 1\n")
    assert saved(settings) == "b = 2\na = 1\n", \
        "a file without sections should be saved as it was"


def test_old_file_adopted(logger):
    root = Settings.SettingGroup(logger=logger)
    root.load(buf=old_file)
    ch = root.get_section('channel')
    ch.add_defaults(numImages=1)
    img = root.get_section('ginga_image')
    img.add_defaults(color_map='gray', viewer_restore_pan=True)
    plot = root.get_section('ginga_plot')
    plot.add_defaults(viewer_restore_pan=True, plot_bg='white')

    assert ch['numImages'] == 3, \
        "a section should take over the value of an older file"
    assert img['color_map'] == 'heat', \
        "a section should take over the value of an older file"
    assert img['viewer_restore_pan'] is False and \
        plot['viewer_restore_pan'] is False, \
        "each section that declares a setting should take it over"
    assert plot['plot_bg'] == 'white', \
        "a setting the file doesn't have should get its default"

    top, sections = Settings.parse_settings(saved(root))
    assert top == {'columns': [[True], [None], ['a', 'b']],
                   'unknown_key': 5}, \
        "only the settings no section declares should stay at the top"
    assert sections == {
        'channel': {'numImages': 3},
        'ginga_image': {'color_map': 'heat', 'viewer_restore_pan': False},
        'ginga_plot': {'viewer_restore_pan': False, 'plot_bg': 'white'}}, \
        "each section should be saved under its heading"


def test_round_trip(logger):
    root = Settings.SettingGroup(logger=logger)
    root.load(buf=old_file)
    root.get_section('ginga_image').add_defaults(color_map='gray')
    text = saved(root)

    root2 = Settings.SettingGroup(logger=logger)
    root2.load(buf=text)
    assert root2.section_names() == ['ginga_image'], \
        "the sections should be read back"
    assert root2.get_section('ginga_image')['color_map'] == 'heat', \
        "a setting should be read back into its section"
    assert saved(root2) == text, \
        "saving the settings read back should give the same file"


def test_load_into_declared_section(logger):
    # the section declares its settings before the file is read
    root = Settings.SettingGroup(logger=logger)
    img = root.get_section('ginga_image')
    img.add_defaults(color_map='gray')
    root.load(buf="color_map = 'heat'\n")
    assert img['color_map'] == 'heat', \
        "a setting at the top of an older file should go to the section " \
        "that declared it"
    assert 'color_map' not in root.group, \
        "the setting should not also be at the top"


def test_callbacks_kept_on_adopt(logger):
    root = Settings.SettingGroup(logger=logger)
    root.load(buf="numImages = 3\n")
    seen = []
    root.get_setting('numImages').add_callback(
        'set', lambda setting, value: seen.append(value))
    ch = root.get_section('channel')
    ch.add_defaults(numImages=1)
    ch.set(numImages=4)
    assert seen == [4], \
        "a callback added before the section took over the setting should " \
        "still be called"


def test_fallback(logger):
    root = Settings.SettingGroup(logger=logger)
    ch = root.get_section('channel')
    ch.add_defaults(numImages=1)
    img = root.get_section('ginga_image')
    img.add_defaults(color_map='gray')

    assert root['color_map'] == 'gray' and root.get('numImages') == 1, \
        "the group should find the settings of its sections"
    assert img['numImages'] == 1 and 'numImages' in img, \
        "a section should find the settings of the other sections"
    assert root.get('missing', 'dflt') == 'dflt', \
        "a missing setting should give the default"
    with pytest.raises(KeyError):
        root.get('missing')

    root.set(color_map='heat')
    assert img['color_map'] == 'heat', \
        "setting through the group should set the setting of the section"
    img['numImages'] = 7
    assert ch['numImages'] == 7, \
        "setting through a section should set the other section's setting"
    assert 'color_map' not in root.group, \
        "setting through the group should not add the setting at the top"


def test_section_names(logger):
    root = Settings.SettingGroup(logger=logger)
    sec = root.get_section('a')
    assert root.get_section('a') is sec, "a section should be made once"
    assert sec.get_section('b') is root.get_section('b'), \
        "the sections of a section should be those of the group"
    assert root.has_section('b') and root.section_names() == ['a', 'b'], \
        "the sections should be listed in the order they were made"
    for name in ('', 'True', 'two words', '1abc'):
        with pytest.raises(Settings.SettingError):
            root.get_section(name)


def test_save_from_section(logger, tmp_path):
    path = tmp_path / 'channel_X.cfg'
    root = Settings.SettingGroup(logger=logger, preffile=str(path))
    root.set(top_key=1)
    img = root.get_section('ginga_image')
    img.add_defaults(color_map='gray')
    img.save()
    assert path.read_text() == \
        "top_key = 1\n\n[ginga_image]\ncolor_map = 'gray'\n", \
        "saving a section should save the whole file"

    root2 = Settings.SettingGroup(logger=logger, preffile=str(path))
    root2.get_section('ginga_image').load(onError='raise')
    assert root2.get_section('ginga_image')['color_map'] == 'gray' and \
        root2['top_key'] == 1, "loading a section should load the whole file"


def test_copy_settings(logger):
    src = Settings.SettingGroup(logger=logger)
    src.set(top_key=1)
    src.get_section('channel').add_defaults(numImages=3)
    src.get_section('ginga_image').add_defaults(color_map='heat')

    dst = Settings.SettingGroup(logger=logger)
    src.copy_settings(dst)
    assert dst.section_names() == ['channel', 'ginga_image'], \
        "copying a group should copy its sections"
    assert dst.get_section('ginga_image')['color_map'] == 'heat' and \
        dst.get_section('channel')['numImages'] == 3 and \
        dst['top_key'] == 1, "the values should be copied"

    dst2 = Settings.SettingGroup(logger=logger)
    src.copy_settings(dst2, keylist=['color_map'])
    assert dst2.get_section('ginga_image').group['color_map'].value == \
        'heat', "a copied setting should go to the same section"


def test_share_settings(logger):
    src = Settings.SettingGroup(logger=logger)
    src.get_section('ginga_image').add_defaults(color_map='heat')
    dst = Settings.SettingGroup(logger=logger)
    dst.get_section('ginga_image').add_defaults(color_map='gray')

    src.share_settings(dst, keylist=['color_map'])
    dst.get_section('ginga_image').set(color_map='rainbow')
    assert src.get_section('ginga_image')['color_map'] == 'rainbow', \
        "a shared setting should be shared by the sections of the same name"

    dst3 = Settings.SettingGroup(logger=logger)
    src.share_settings(dst3, keylist=['color_map'])
    assert dst3.get_section('ginga_image')['color_map'] == 'rainbow', \
        "sharing a setting the other group lacks should add it"


def test_nan_saved_as_zero(logger):
    root = Settings.SettingGroup(logger=logger)
    root.get_section('s').add_defaults(x=float('nan'))
    assert "x = 0.0" in saved(root), \
        "a NaN in a section should be saved as 0.0, as at the top"


commented_file = """\
#
# The header of the file
#

# the first setting
a = 1
b = [1,
     # within the value
     2]

# ---------------
# The image viewer

[ginga_image]
# a comment for the color map
color_map = 'gray'

# at the end of the file
"""


def test_comments_round_trip(logger):
    root = Settings.SettingGroup(logger=logger)
    root.load(buf=commented_file)
    assert saved(root) == commented_file, \
        "saving an unchanged file should give the same file"


def test_comments_kept_on_change(logger):
    root = Settings.SettingGroup(logger=logger)
    root.load(buf=commented_file)
    img = root.get_section('ginga_image')
    img.set(color_map='heat')
    root.set(b=[3, 4])
    root.get_section('channel').add_defaults(numImages=4)
    img.add_defaults(autozoom='on')
    text = saved(root)
    assert text == """\
#
# The header of the file
#

# the first setting
a = 1
b = [3, 4]

# ---------------
# The image viewer

[ginga_image]
# a comment for the color map
color_map = 'heat'
autozoom = 'on'

# at the end of the file

[channel]
numImages = 4
""", "a changed value should keep its comments and be written on one " \
        "line; a new setting should follow the others of its section; a " \
        "new section should be at the end"
    root2 = Settings.SettingGroup(logger=logger)
    root2.load(buf=text)
    assert root2.get_section('ginga_image')['color_map'] == 'heat' and \
        root2['b'] == [3, 4] and \
        root2.get_section('channel')['numImages'] == 4, \
        "the saved file should read back"


def test_comments_follow_adopted_key(logger):
    root = Settings.SettingGroup(logger=logger)
    root.load(buf="""\
# Header

# ---------------
# Color

# the color map
color_map = 'heat'

# the number of images
numImages = 3

# a setting nothing uses
unknown = 1
""")
    root.get_section('channel').add_defaults(numImages=1)
    root.get_section('ginga_image').add_defaults(color_map='gray')
    assert saved(root) == """\
# Header


# a setting nothing uses
unknown = 1

[channel]

# the number of images
numImages = 3

[ginga_image]
# ---------------
# Color

# the color map
color_map = 'heat'
""", "a setting a section takes over should move to it with its comments"


def test_comments_follow_key_declared_before_load(logger):
    root = Settings.SettingGroup(logger=logger)
    img = root.get_section('ginga_image')
    img.add_defaults(color_map='gray')
    root.load(buf="# the color map\ncolor_map = 'heat'\n")
    assert saved(root) == "[ginga_image]\n# the color map\n" \
        "color_map = 'heat'\n", \
        "a setting a section declared before the file was read should move " \
        "to it with its comments"


def test_example_channel_file_round_trip(logger):
    from pathlib import Path
    import ginga
    path = Path(ginga.__file__).parent / 'examples' / 'configs' / \
        'channel_Image.cfg'
    text = path.read_text()
    root = Settings.SettingGroup(logger=logger)
    root.load(buf=text)
    assert saved(root) == text, \
        "the example channel file should be saved as it is"


def test_trailing_comments(logger):
    text = "a = 1  # one\nb = 2  # two\nc = [1,  # first\n     2]  # list\n"
    root = Settings.SettingGroup(logger=logger)
    root.load(buf=text)
    assert root['c'] == [1, 2], \
        "a comment after a line of a value that goes on should be ignored"
    root.set(b=3)
    assert saved(root) == \
        "a = 1  # one\nb = 3\nc = [1,  # first\n     2]  # list\n", \
        "a comment after a value should be kept while the value is unchanged"


def test_preferences_categories(logger, tmp_path):
    prefs = Settings.Preferences(basefolder=str(tmp_path), logger=logger)
    # a category without sections, as for a plugin
    plugin = prefs.create_category('plugin_Test')
    plugin.set(a=1)
    plugin.save()
    assert (tmp_path / 'plugin_Test.cfg').read_text() == "a = 1\n", \
        "a category without sections should be saved as before"

    chan = prefs.create_category('channel_A')
    assert prefs.create_category('channel_A') is chan, \
        "a category should be made once"
    prefs.set_defaults('channel_A', numImages=3, unknown=5)
    chan.get_section('channel').add_defaults(numImages=1)
    chan.get_section('ginga_image').add_defaults(color_map='gray')
    assert prefs.get_dict_category('channel_A') == \
        {'numImages': 3, 'unknown': 5, 'color_map': 'gray'}, \
        "the settings of a category should include those of its sections"
    assert prefs.get_dict()['channel_A']['color_map'] == 'gray', \
        "all the settings should include those of the sections"

    chan.save()
    prefs.rename_category('channel_A', 'channel_B')
    assert not (tmp_path / 'channel_A.cfg').exists() and \
        (tmp_path / 'channel_B.cfg').exists(), \
        "renaming a category should rename its file"
    chan.get_section('ginga_image').set(color_map='heat')
    chan.get_section('ginga_image').save()
    reread = Settings.SettingGroup(logger=logger,
                                   preffile=str(tmp_path / 'channel_B.cfg'))
    reread.load(onError='raise')
    assert reread.get_section('ginga_image')['color_map'] == 'heat' and \
        reread.get_section('channel')['numImages'] == 3 and \
        reread['unknown'] == 5, \
        "a section of a renamed category should save to the renamed file"
