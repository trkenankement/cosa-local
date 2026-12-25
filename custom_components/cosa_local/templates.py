"""The user's own weekly program templates, one private file per entry.

Home Assistant keeps them; nothing here reaches the thermostat. A template only
fills the program draft in the panel, which the user then saves as usual.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import re
from uuid import uuid4

from homeassistant.helpers.storage import Store

from .verified_storage import save_verified

_LOGGER = logging.getLogger(__name__)
STORE_KEY = 'cosa_local_templates'
MAX_TEMPLATES = 20
MAX_NAME = 40
_ROW = re.compile('[2345]{96}')
_CONTROL = re.compile('[\x00-\x1f\x7f-\x9f\ud800-\udfff]')  # also half characters, which no file can hold


class TemplateError(Exception):
    """``code``: 'invalid', 'limit', 'not_found' or 'storage'."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _name(value) -> str:
    name = value.strip() if isinstance(value, str) else ''
    if not 1 <= len(name) <= MAX_NAME or _CONTROL.search(name):
        raise TemplateError('invalid')
    return name


def _rows(value) -> list[str]:
    """Seven days of 96 quarter hours, as in a program draft."""
    if (
        not isinstance(value, list)
        or len(value) != 7
        or not all(isinstance(row, str) and _ROW.fullmatch(row) for row in value)
    ):
        raise TemplateError('invalid')
    return list(value)


def _id(value) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise TemplateError('invalid')
    return value


def _stored(data) -> list[dict]:
    """The usable templates of a file; anything damaged is left out."""
    items = data.get('templates') if isinstance(data, dict) else None
    found: dict[str, dict] = {}
    for item in items if isinstance(items, list) else []:
        try:
            template = {'id': _id(item['id']), 'name': _name(item['name']), 'rows': _rows(item['rows'])}
        except (TemplateError, TypeError, KeyError):
            continue
        found.setdefault(template['id'], template)
    return list(found.values())


class Templates:
    """Read on first use, so a damaged file cannot keep the entry from loading."""

    def __init__(self, hass, entry_id: str):
        self.hass, self.key = hass, f'{STORE_KEY}.{entry_id}'
        self.lock = asyncio.Lock()  # one change at a time, each based on the one before
        self._items: list[dict] | None = None
        self._closed = False

    async def list(self) -> list[dict]:
        async with self.lock:
            return await self._load()

    async def save(self, name, rows, template_id=None) -> list[dict]:
        """A new template, or the changed one with ``template_id``."""
        content = {'name': _name(name), 'rows': _rows(rows)}
        wanted = None if template_id is None else _id(template_id)

        def change(items):
            if wanted is None:
                if len(items) >= MAX_TEMPLATES:
                    raise TemplateError('limit')
                return [*items, {'id': uuid4().hex, **content}]
            self._must_exist(items, wanted)
            return [{'id': wanted, **content} if item['id'] == wanted else item for item in items]

        return await self._change(change)

    async def delete(self, template_id) -> list[dict]:
        wanted = _id(template_id)

        def change(items):
            self._must_exist(items, wanted)
            return [item for item in items if item['id'] != wanted]

        return await self._change(change)

    async def close(self) -> None:
        """At unload: a running save may finish, waiting ones are refused."""
        self._closed = True
        async with self.lock:
            pass

    @staticmethod
    def _must_exist(items, wanted) -> None:
        if all(item['id'] != wanted for item in items):
            raise TemplateError('not_found')

    def _store(self) -> Store:
        return Store(self.hass, 1, self.key, private=True, atomic_writes=True)

    async def _load(self) -> list[dict]:
        if self._closed:
            raise TemplateError('not_found')
        if self._items is None:
            try:
                self._items = _stored(await self._store().async_load())
            except Exception as err:
                raise self._storage_error('read', err) from None
        return self._items

    async def _change(self, change: Callable[[list[dict]], list[dict]]) -> list[dict]:
        async with self.lock:
            items = change(await self._load())
            self._items = None  # read the file again unless the write is known to be good
            try:
                await save_verified(self._store(), {'templates': items})
            except Exception as err:
                raise self._storage_error('saved', err) from None
            self._items = items
            return items

    @staticmethod
    def _storage_error(what, err) -> TemplateError:
        _LOGGER.warning('Cosa Local program templates could not be %s (%s)', what, type(err).__name__)
        return TemplateError('storage')
