# -*- coding: utf-8 -*-

# Released under the MIT license, see LICENSE.
# This is a plugin for the Zim desktop wiki (zim-wiki.org).

'''Content indexer that keeps a small side-table in Zim's index database
mapping page name -> icon name, based on the "[ICON=name]" shortcode found
in the page text (see L{iconutils}).
'''

import logging
import sqlite3

from zim.parse.tokenlist import TEXT, END
from zim.formats import STRONG
from zim.notebook.index.base import IndexerBase, IndexView

from .iconutils import SEVERAL_ICONS, ICON_RE

logger = logging.getLogger('zim.plugins.iconpages')


class IconsIndexer(IndexerBase):
	'''Indexer that gets added to the notebook L{Index} to keep track of
	the icon shortcode per page.

	The result is stored in its own table: one row per page that has an
	icon shortcode, C{icon} is either a single icon name, or the special
	value L{SEVERAL_ICONS} when more than one shortcode was found on the
	page (ambiguous - the page tree view falls back to a "several icons"
	placeholder in that case).
	'''

	PLUGIN_NAME = 'iconpages'
	#: Bump this to force a full rescan, e.g. if the table layout changes.
	#: The key is only written once a scan has completed (see
	#: C{_backfill_step()}), so without it the table is not to be trusted.
	#: 0.10: same layout, repairs indexes left incomplete by 0.9.
	PLUGIN_DB_FORMAT = '0.10'

	#: Key this plugin used before it was renamed from "IconTags". The
	#: table itself ("iconlist") is unchanged, so nothing needs to be
	#: rebuilt - but the old key would sit in "zim_index" forever with
	#: nobody left to read it, so it is cleaned up on startup.
	LEGACY_PLUGIN_NAME = 'icontags'

	# define signals we want to use - (closure type, return type and arg types)
	__signals__ = {'iconlist-changed': (None, None, (object,))}

	@classmethod
	def setup_db(cls, db):
		db.execute('''
			CREATE TABLE IF NOT EXISTS iconlist (
				id TEXT PRIMARY KEY,
				icon TEXT
			);
		''')

	@classmethod
	def teardown_db(cls, db):
		# DELETE goes first: it opens a transaction, DROP TABLE does not and
		# would take effect at once, even if the DELETE is never committed.
		db.execute('DELETE FROM zim_index WHERE key = ?', (cls.PLUGIN_NAME,))
		db.execute('DELETE FROM zim_index WHERE key = ?', (cls.LEGACY_PLUGIN_NAME,))
		db.execute('DROP TABLE IF EXISTS "iconlist"')

	@classmethod
	def new_from_index(cls, index):
		db = index._db
		pagesindexer = index.update_iter.pages
		return cls(db, pagesindexer)

	def __init__(self, db, pagesindexer):
		IndexerBase.__init__(self, db)

		self.setup_db(self.db)

		self.connectto_all(pagesindexer, (
			'page-changed', 'page-row-deleted'
		))

	def on_page_changed(self, o, row, doc):
		# doc is None for a page with no content at all (an empty file, or
		# a row that only exists as the parent of its children). Handled
		# here rather than in the callers so every caller gets it right:
		# no content means no icon, and the old row has to go.
		new_icon = self._extract_icon(doc.iter_tokens()) if doc is not None else False
		if not new_icon:
			self._ind_remove(row['name'])
		else:
			self._ind_insert(row['name'], new_icon)

	def on_page_row_deleted(self, o, row):
		self._ind_remove(row['name'])

	def drop_orphans(self):
		'''Delete rows for pages that are no longer in the index.

		Normally C{on_page_row_deleted()} keeps the table in step, so
		this is only a safety net for rows that were somehow missed
		(e.g. pages deleted while the plugin was disabled). Used at the
		end of a full rescan.

		@returns: the number of rows deleted
		'''
		cursor = self.db.cursor()
		cursor.execute(
			'DELETE FROM iconlist WHERE id NOT IN (SELECT name FROM pages)')
		return cursor.rowcount

	def _ind_insert(self, pagename, icon):
		'''Insert (update) the icon for C{pagename} in the index.

		Like L{_ind_remove()}, this only emits C{iconlist-changed} when
		the stored value actually changed - re-writing the same icon on
		every save of the page would otherwise make every side pane
		widget redraw that row for nothing.
		'''
		try:
			cursor = self.db.cursor()
			row = cursor.execute(
				'SELECT icon FROM iconlist WHERE id = ?', (pagename,)
			).fetchone()
			if row is not None and row[0] == icon:
				return
			cursor.execute(
				'''
				INSERT OR REPLACE INTO iconlist (id, icon)
				VALUES (?, ?)''', (pagename, icon))
			self.emit('iconlist-changed', pagename)
		except sqlite3.Error:
			logger.exception('IconPages: error while indexing icon for page: %s', pagename)

	def _ind_remove(self, pagename):
		cursor = self.db.cursor()
		count, = cursor.execute(
			'SELECT count(*) FROM iconlist WHERE id = ?',
			(pagename,)
		).fetchone()
		if count > 0:
			cursor.execute(
				'DELETE FROM iconlist WHERE id = ?',
				(pagename,)
			)
			self.emit('iconlist-changed', pagename)

	@staticmethod
	def _extract_icon(tokens):
		'''Look for "[ICON=name]" shortcodes inside bold ("strong") text.
		@returns: an icon name (case preserved as written on the page),
		L{SEVERAL_ICONS} if more than one case-insensitively distinct
		name was found, or C{False} if none was found.
		'''
		def find_text(token_iter):
			# Collect *all* text up to the matching end of the bold
			# fragment: a nested object (link, image, ...) splits it into
			# several TEXT tokens, and the shortcode may follow it. Same
			# walk as skip_to_end_token() - a for loop, so an exhausted
			# stream just ends it (see MAINTENANCE.md).
			parts = []
			nesting = 0
			for t in token_iter:
				if t[0] == STRONG:
					nesting += 1
				elif t == (END, STRONG):
					nesting -= 1
					if nesting < 0:
						break
				elif t[0] == TEXT:
					parts.append(t[1])
			return ''.join(parts)

		found_names = []  # preserves order and original case
		token_iter = iter(tokens)

		for token in token_iter:
			if token[0] != STRONG:
				continue
			text = find_text(token_iter)
			found_names.extend(ICON_RE.findall(text))

		if not found_names:
			return False

		# Matching is case-insensitive (see IconStore), so the same icon
		# name typed with different capitalization in more than one place
		# on the page is not treated as ambiguous.
		if len(set(name.lower() for name in found_names)) > 1:
			return SEVERAL_ICONS

		return found_names[0]


class IconsView(IndexView):
	'''Read-only "view" on the index to look up the icon for a page.'''

	def __init__(self, db):
		IndexView.__init__(self, db)

		# Confirm the table is actually there (indexing may be disabled).
		try:
			db.execute('SELECT * FROM iconlist LIMIT 1')
		except sqlite3.OperationalError:
			raise ValueError('No "iconlist" table in the index - icon indexing is not enabled')

	def get_icon(self, pagename):
		'''Returns the icon name stored for C{pagename}, or C{None}.'''
		cursor = self.db.cursor()
		cursor.execute('SELECT icon FROM iconlist WHERE id = ?', (pagename,))
		result = cursor.fetchone()
		return result[0] if result else None
