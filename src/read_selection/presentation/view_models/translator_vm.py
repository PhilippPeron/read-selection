from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..translator import Translator


class TranslatorViewModel(QObject):
    languageChanged = Signal(str)

    def __init__(self, translator: Translator, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._translator = translator

    @Property(str, notify=languageChanged)
    def language(self) -> str:
        return self._translator.language

    @Slot(str, result=str)
    def translate(self, key: str) -> str:
        """Translate a key; QML bindings that also read .language will re-evaluate on change."""
        return self._translator.tr(key)

    @Slot(str, int, result=str)
    def translateCount(self, key: str, count: int) -> str:
        """Translate a key with a {count} placeholder substitution."""
        return self._translator.tr_count(key, count)

    @Slot(str)
    def setLanguage(self, lang: str) -> None:
        if lang != self._translator.language:
            self._translator.set_language(lang)
            self.languageChanged.emit(lang)
