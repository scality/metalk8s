# coding: utf-8

"""Helpers to test how doit runs a task."""

from types import SimpleNamespace
from typing import Any

from doit.tools import config_changed  # type: ignore


def up_to_date_after(previous: Any, current: Any) -> bool:
    """Would doit skip `current`, had it last run `previous`?"""

    def config_check(image: Any) -> config_changed:
        (check,) = (
            check
            for check in image.task["uptodate"]
            if isinstance(check, config_changed)
        )
        return check

    ran = SimpleNamespace(value_savers=[])
    check = config_check(previous)
    check.configure_task(ran)
    check(ran, {})
    saved = {key: val for save in ran.value_savers for key, val in save().items()}
    return bool(config_check(current)(None, saved))
