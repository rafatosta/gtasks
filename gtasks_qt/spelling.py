"""Qt spelling decorations and suggestions using the runtime's Enchant dictionaries."""
import ctypes as C
from functools import lru_cache

from PySide6.QtCore import QLocale, QTextBoundaryFinder
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat


_DictCallback = C.CFUNCTYPE(None, C.c_char_p, C.c_char_p, C.c_char_p,
                           C.c_char_p, C.c_void_p)
_StringList = C.POINTER(C.c_char_p)


def _load_library():
    # The GNOME runtime ships this stable ABI for libspelling as well.
    lib = C.CDLL("libenchant-2.so.2")
    signatures = {
        "enchant_broker_init": (C.c_void_p, []),
        "enchant_broker_free": (None, [C.c_void_p]),
        "enchant_broker_list_dicts": (None, [C.c_void_p, _DictCallback, C.c_void_p]),
        "enchant_broker_request_dict": (C.c_void_p, [C.c_void_p, C.c_char_p]),
        "enchant_broker_free_dict": (None, [C.c_void_p, C.c_void_p]),
        "enchant_dict_add_to_session": (None, [C.c_void_p, C.c_char_p, C.c_ssize_t]),
        "enchant_dict_add": (None, [C.c_void_p, C.c_char_p, C.c_ssize_t]),
        "enchant_dict_check": (C.c_int, [C.c_void_p, C.c_char_p, C.c_ssize_t]),
        "enchant_dict_suggest": (_StringList, [C.c_void_p, C.c_char_p, C.c_ssize_t,
                                              C.POINTER(C.c_size_t)]),
        "enchant_dict_free_string_list": (None, [C.c_void_p, _StringList]),
    }
    for name, (result, arguments) in signatures.items():
        function = getattr(lib, name)
        function.restype = result
        function.argtypes = arguments
    return lib


def _words(text):
    """Yield Unicode word spans in the UTF-16 offsets used by Qt's text APIs."""
    finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Word, text)
    data = text.encode("utf-16-le")
    start = 0
    while True:
        end = finder.toNextBoundary()
        if end == -1:
            break
        token = data[2 * start:2 * end].decode("utf-16-le")
        if any(letter.isalpha() for letter in token):
            yield start, end, token
        start = end


class Spelling:
    def __init__(self):
        self._lib = _load_library()
        self._broker = self._lib.enchant_broker_init()
        self._dict = None
        self._loaded = False
        self.language = ""
        self.enabled = False
        languages = set()

        @_DictCallback
        def collect(tag, _name, _description, _file, _data):
            languages.add(tag.decode())

        if self._broker:
            self._lib.enchant_broker_list_dicts(self._broker, collect, None)
        self.languages = sorted(languages)
        self._check = lru_cache(maxsize=4096)(self._misspelled)

    def _release_dict(self):
        if self._dict:
            self._lib.enchant_broker_free_dict(self._broker, self._dict)
            self._dict = None
        self._check.cache_clear()

    def configure(self, enabled, preferred):
        self.enabled = enabled
        language = next((lang for lang in (preferred, QLocale.system().name(),
                                            *self.languages) if lang in self.languages), "")
        if language != self.language:
            # The dictionary (about 25 MB for pt_BR) loads when text is first checked.
            self._release_dict()
            self._loaded = False
            self.language = language
        if not enabled:
            self._release_dict()
            self._loaded = False

    def _dictionary(self):
        if self.enabled and not self._loaded:
            self._loaded = True
            self._dict = self._lib.enchant_broker_request_dict(
                self._broker, self.language.encode()
            ) if self.language else None
        return self._dict if self.enabled else None

    def _misspelled(self, word):
        data = word.encode()
        return self._lib.enchant_dict_check(self._dict, data, len(data)) > 0

    def accept(self, word, personal):
        if self._dictionary() and word:
            data = word.encode()
            add = self._lib.enchant_dict_add if personal else self._lib.enchant_dict_add_to_session
            add(self._dict, data, len(data))
            self._check.cache_clear()

    def ranges(self, text):
        if self._dictionary():
            for start, end, word in _words(text):
                if self._check(word):
                    yield start, end

    def at(self, text, position):
        if self._dictionary():
            for start, end, word in _words(text):
                if start <= position <= end and self._check(word):
                    data = word.encode()
                    count = C.c_size_t()
                    choices = self._lib.enchant_dict_suggest(
                        self._dict, data, len(data), C.byref(count)
                    )
                    suggestions = []
                    if choices:
                        try:
                            suggestions = [choices[i].decode() for i in range(min(count.value, 12))]
                        finally:
                            self._lib.enchant_dict_free_string_list(self._dict, choices)
                    return {"start": start, "end": end, "suggestions": suggestions}
        return {"start": position, "end": position, "suggestions": []}

    def close(self):
        self._release_dict()
        if self._broker:
            self._lib.enchant_broker_free(self._broker)
            self._broker = None


class SpellingHighlighter(QSyntaxHighlighter):
    def __init__(self, document, spelling):
        super().__init__(document)
        self._spelling = spelling
        self._format = QTextCharFormat()
        self._format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self._format.setUnderlineColor(QColor("#d33535"))

    def highlightBlock(self, text):
        for start, end in self._spelling.ranges(text):
            self.setFormat(start, end - start, self._format)
