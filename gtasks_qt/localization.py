"""The i18n functions that Kirigami Addons call from QML.

KDE applications install KLocalizedContext, a C++ class of KI18n, as the context
object of their QML engine. PySide6 has no binding for it, so without this object
the labels that Kirigami Addons translate itself (About page, date picker) are empty.
The catalogs are the ones installed with the KDE frameworks, read with gettext.
"""
import gettext
import os
import re
from functools import cache
from pathlib import Path

from PySide6.QtCore import QObject, Slot

APPLICATION_DOMAIN = "gtasks"
_PLACEHOLDER = re.compile(r"%(\d+)")
_MAX_ARGUMENTS = 9


def locale_directories():
    directories = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    for directory in directories.split(os.pathsep):
        path = Path(directory) / "locale"
        if directory and path.is_dir():
            yield str(path)


@cache
def catalog(domain):
    if domain == APPLICATION_DOMAIN:
        from gtasks.i18n import _translation
        return _translation
    for directory in locale_directories():
        translation = gettext.translation(domain, directory, fallback=True)
        if isinstance(translation, gettext.GNUTranslations):
            return translation
    return gettext.NullTranslations()


def substitute(text, arguments):
    """Replace %1…%9 like KLocalizedString, leaving unknown markers untouched."""
    def value(match):
        index = int(match.group(1)) - 1
        if 0 <= index < len(arguments):
            argument = arguments[index]
            if isinstance(argument, float) and argument.is_integer():
                argument = int(argument)
            return str(argument)
        return match.group(0)
    return _PLACEHOLDER.sub(value, text)


def _translate(domain, context, singular, plural=None, count=None):
    translation = catalog(domain or APPLICATION_DOMAIN)
    if plural is None:
        return translation.pgettext(context, singular) if context else translation.gettext(singular)
    number = int(count) if isinstance(count, (int, float)) else 1
    if context:
        return translation.npgettext(context, singular, plural, number)
    return translation.ngettext(singular, plural, number)


def _overloads(fixed):
    """One Qt slot per argument count, as KLocalizedContext declares defaults."""
    def decorate(function):
        for extra in range(_MAX_ARGUMENTS, -1, -1):
            function = Slot(*([str] * fixed), *(["QVariant"] * extra), result=str)(function)
        return function
    return decorate


class Localizer(QObject):
    """Context object with the same function names as KLocalizedContext."""

    @_overloads(1)
    def i18n(self, message, *arguments):
        return substitute(_translate(None, None, message), arguments)

    @_overloads(2)
    def i18nc(self, context, message, *arguments):
        return substitute(_translate(None, context, message), arguments)

    @_overloads(2)
    def i18np(self, singular, plural, *arguments):
        return substitute(_translate(None, None, singular, plural, arguments[0] if arguments else 1), arguments)

    @_overloads(3)
    def i18ncp(self, context, singular, plural, *arguments):
        return substitute(_translate(None, context, singular, plural, arguments[0] if arguments else 1), arguments)

    @_overloads(2)
    def i18nd(self, domain, message, *arguments):
        return substitute(_translate(domain, None, message), arguments)

    @_overloads(3)
    def i18ndc(self, domain, context, message, *arguments):
        return substitute(_translate(domain, context, message), arguments)

    @_overloads(3)
    def i18ndp(self, domain, singular, plural, *arguments):
        return substitute(_translate(domain, None, singular, plural, arguments[0] if arguments else 1), arguments)

    @_overloads(4)
    def i18ndcp(self, domain, context, singular, plural, *arguments):
        return substitute(_translate(domain, context, singular, plural, arguments[0] if arguments else 1), arguments)
