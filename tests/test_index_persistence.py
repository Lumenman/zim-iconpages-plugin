'''Regression test for what survives closing and reopening the index.

The other scenarios run on an in-memory index, where uncommitted changes
look the same as committed ones. Here the index is a real SQLite file:
each scenario closes the connection the way an exiting Zim does (without
a final commit) and then looks at what is actually in the file.
'''
import sqlite3, sys, traceback
import tests, zim.config, zim.plugins
from zim.plugins import PluginManager, find_extension
from zim.notebook import Path

zim.config.manager.makeConfigManagerVirtual()
zim.plugins.resetPluginManager()

iconpages = __import__('zim.plugins.iconpages', fromlist=['x'])
from zim.plugins.iconpages.indexer import IconsIndexer

SHORTCODE = '**[ICON=crosshairs]**\n'


def drain_main_loop(until=lambda: False):
	'''Run pending GLib callbacks, the icon scan is one of them.'''
	from gi.repository import GLib
	ctx = GLib.MainContext.default()
	while ctx.pending() and not until():
		ctx.iteration(False)


def get_ext(notebook):
	return find_extension(notebook, iconpages.IconPagesNotebookExtension)


def close(notebook):
	'''Drop the notebook like an exiting Zim: no teardown, no commit.'''
	try:
		ext = get_ext(notebook)
	except ValueError:
		pass  # plugin is disabled
	else:
		ext._cancel_backfill()  # the main loop is gone in a real exit
		ext.plugin.extensions.discard(ext)
	PluginManager._extendable_weakrefs[:] = [
		ref for ref in PluginManager._extendable_weakrefs if ref() is not notebook]
	notebook.index._db.close()


def read_file(notebook):
	'''Returns the committed state: icons (None if no table) and version key.'''
	db = sqlite3.connect(notebook.index.dbpath)
	try:
		key = db.execute('SELECT value FROM zim_index WHERE key = ?',
			(IconsIndexer.PLUGIN_NAME,)).fetchone()
		if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'iconlist'").fetchone():
			icons = dict(db.execute('SELECT id, icon FROM iconlist'))
		else:
			icons = None
		return icons, key[0] if key else None
	finally:
		db.close()


class T(tests.TestCase):
	def runTest(self):
		pass

t = T()
t.setUpClass()


def new_notebook(name, content):
	'''An already indexed notebook, with the plugin not enabled yet.'''
	PluginManager.remove_plugin('iconpages')
	return t.setUpNotebook(name, mock=tests.MOCK_ALWAYS_REAL, content=content)


def reopen(notebook):
	'''Open the same index file again and let everything settle.'''
	notebook = t.setUpNotebook(folder=notebook.folder)
	PluginManager.load_plugin('iconpages')
	drain_main_loop()
	return notebook


try:
	COMPLETE = ({'Home': 'crosshairs'}, IconsIndexer.PLUGIN_DB_FORMAT)

	# 1. The result of "Rescan Icons" is committed
	notebook = new_notebook('rescan', {'Home': SHORTCODE})
	PluginManager.load_plugin('iconpages')
	drain_main_loop()
	db = notebook.index._db
	db.execute("UPDATE iconlist SET icon = 'bad'")
	db.commit()
	get_ext(notebook).rescan()
	drain_main_loop()
	close(notebook)
	assert read_file(notebook) == COMPLETE, read_file(notebook)
	print('OK - rescan result survives closing the index')

	# 2. Disabling the plugin removes the table *and* the version key
	notebook = new_notebook('disable', {'Home': SHORTCODE})
	PluginManager.load_plugin('iconpages')
	drain_main_loop()
	notebook.index._db.commit()
	PluginManager.remove_plugin('iconpages')
	close(notebook)
	assert read_file(notebook) == (None, None), read_file(notebook)
	notebook = reopen(notebook)
	close(notebook)
	assert read_file(notebook) == COMPLETE, read_file(notebook)
	print('OK - icons are back after disabling and re-enabling the plugin')

	# 3. An interrupted first scan starts over
	pages = ['Page%02i' % i for i in range(50)]
	notebook = new_notebook('interrupted', dict.fromkeys(pages, SHORTCODE))
	PluginManager.load_plugin('iconpages')
	ext = get_ext(notebook)
	drain_main_loop(until=lambda: ext._backfill_pos > 0)
	# Opening any page makes Zim commit, including our partial result
	notebook.index.touch_current_page_placeholder(Path('Page00'))
	assert ext._backfill_source is not None, 'scan already finished - nothing to interrupt'
	close(notebook)
	icons, key = read_file(notebook)
	assert 0 < len(icons) < len(pages), len(icons)
	notebook = reopen(notebook)
	close(notebook)
	icons, key = read_file(notebook)
	assert sorted(icons) == pages, '%i of %i icons' % (len(icons), len(pages))
	assert key == IconsIndexer.PLUGIN_DB_FORMAT
	print('OK - interrupted first scan is resumed')

	# 4. An index damaged by version 0.9 (key present, no table) is repaired
	notebook = new_notebook('damaged', {'Home': SHORTCODE})
	close(notebook)
	db = sqlite3.connect(notebook.index.dbpath)
	db.execute("INSERT INTO zim_index VALUES ('iconpages', '0.9')")
	db.commit()
	db.close()
	notebook = reopen(notebook)
	close(notebook)
	assert read_file(notebook) == COMPLETE, read_file(notebook)
	print('OK - index damaged by the old version is repaired')

	# 5. A notebook without pages is marked as scanned too
	notebook = new_notebook('empty', {})
	PluginManager.load_plugin('iconpages')
	drain_main_loop()
	close(notebook)
	assert read_file(notebook) == ({}, IconsIndexer.PLUGIN_DB_FORMAT), read_file(notebook)
	print('OK - empty notebook is marked as scanned')

	print('\nALL INDEX-PERSISTENCE CHECKS PASSED')
except Exception:
	traceback.print_exc()
	sys.exit(1)
