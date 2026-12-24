"""Read back critical choices. HA Store may log a write error and return."""

import logging
from secrets import token_hex

from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def blocked(store, kind):
    issue = kind + '_' + store.key.partition('.')[2]
    return ir.async_get(store.hass).async_get_issue(DOMAIN, issue) is not None


def report(store, kind, failed):
    issue = kind + '_' + store.key.partition('.')[2]
    if failed:
        ir.async_create_issue(
            store.hass,
            DOMAIN,
            issue,
            is_fixable=False,
            is_persistent=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key=kind,
        )
    else:
        ir.async_delete_issue(store.hass, DOMAIN, issue)


async def save_verified(store, record):
    """Write and read back; raises when the file does not hold ``record``."""
    await store.async_save(record)
    reader = Store(store.hass, store.version, store.key, private=True)
    if await reader.async_load() != record:
        raise OSError('Stored choice could not be verified')


async def save_checked(store, kind, data):
    record = {**data, 'write_id': token_hex(16)}
    try:
        await save_verified(store, record)
    except Exception as err:
        _LOGGER.warning('Cosa Local %s not saved (%s)', kind, type(err).__name__)
        report(store, kind, True)
        raise
    report(store, kind, False)
