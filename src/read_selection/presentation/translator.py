from __future__ import annotations

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "app.title": "Read Selection",
        "player.play": "Play",
        "player.pause": "Pause",
        "player.stop": "Stop",
        "player.previous": "Previous sentence",
        "player.next": "Next sentence",
        "player.speed": "Speed",
        "player.read": "Read",
        "player.state.idle": "Ready",
        "player.state.capturing": "Reading selection\u2026",
        "player.state.preparing": "Preparing\u2026",
        "player.state.buffering": "Buffering\u2026",
        "player.state.playing": "Playing",
        "player.state.paused": "Paused",
        "player.state.stopping": "Stopping\u2026",
        "player.state.completed": "Done",
        "player.state.error": "Error",
        "overlay.expand": "Expand",
        "overlay.compact": "Compact",
        "overlay.icon": "Icon",
        "overlay.hide": "Hide overlay",
        "tray.show": "Show",
        "tray.pause": "Pause",
        "tray.resume": "Resume",
        "tray.stop": "Stop",
        "tray.quit": "Quit",
        "main.text_placeholder": "Enter or paste text to read\u2026",
        "settings.language": "Language",
        "settings.hotkey": "Global hotkey",
        "settings.hotkey.apply": "Apply",
        "settings.hotkey.registered": "Hotkey registered.",
        "settings.hotkey.conflict": "That hotkey is already used by another app.",
        "settings.hotkey.invalid": "Invalid hotkey combination.",
        "settings.hotkey.error": "Could not register hotkey.",
        "capture.error.empty": "No text was selected.",
        "capture.error.protected": "Text can't be copied from this field.",
        "capture.error.no_focus": "No focused text field was found.",
        "capture.error.timeout": "Copying the selection timed out.",
        "capture.error.clipboard_unavailable": "The clipboard is unavailable.",
        "capture.error.clipboard_restore_failed": (
            "The previous clipboard contents could not be restored."
        ),
        "capture.error.unknown": "The selection could not be read.",
        "capture.large.message": "This selection is longer than 100,000 characters.",
        "capture.large.truncate": "Read first part",
        "capture.large.cancel": "Cancel",
        "provider.title": "Local voice",
        "provider.state.setup_required": "Setup required",
        "provider.state.downloading": "Downloading",
        "provider.state.validating": "Validating",
        "provider.state.initializing": "Initializing",
        "provider.state.repair_required": "Repair required",
        "provider.state.ready": "Ready",
        "provider.state.removing": "Removing",
        "provider.state.error": "Error",
        "provider.download": "Download model",
        "provider.cancel_download": "Cancel download",
        "provider.repair": "Repair",
        "provider.retry": "Retry",
        "provider.remove": "Remove model",
        "provider.download_progress": "Model download progress",
        "provider.local_size": "Installed size",
        "provider.download_size": "Download size",
        "provider.voice": "Voice",
        "provider.quality": "Quality",
        "provider.custom_voice_path": "Path to a Voice Builder JSON file",
        "provider.choose_voice": "Choose a Voice Builder profile",
        "provider.import_voice": "Import voice",
    },
    "de": {
        "app.title": "Auswahl vorlesen",
        "player.play": "Abspielen",
        "player.pause": "Pause",
        "player.stop": "Stopp",
        "player.previous": "Vorheriger Satz",
        "player.next": "N\u00e4chster Satz",
        "player.speed": "Geschwindigkeit",
        "player.read": "Vorlesen",
        "player.state.idle": "Bereit",
        "player.state.capturing": "Auswahl wird gelesen\u2026",
        "player.state.preparing": "Vorbereitung\u2026",
        "player.state.buffering": "Puffern\u2026",
        "player.state.playing": "Wird abgespielt",
        "player.state.paused": "Pausiert",
        "player.state.stopping": "Wird gestoppt\u2026",
        "player.state.completed": "Fertig",
        "player.state.error": "Fehler",
        "overlay.expand": "Erweitern",
        "overlay.compact": "Kompakt",
        "overlay.icon": "Symbol",
        "overlay.hide": "Overlay ausblenden",
        "tray.show": "Anzeigen",
        "tray.pause": "Pausieren",
        "tray.resume": "Fortsetzen",
        "tray.stop": "Stopp",
        "tray.quit": "Beenden",
        "main.text_placeholder": "Text zum Vorlesen eingeben oder einf\u00fcgen\u2026",
        "settings.language": "Sprache",
        "settings.hotkey": "Globale Tastenkombination",
        "settings.hotkey.apply": "Anwenden",
        "settings.hotkey.registered": "Tastenkombination registriert.",
        "settings.hotkey.conflict": "Diese Tastenkombination wird bereits verwendet.",
        "settings.hotkey.invalid": "Ung\u00fcltige Tastenkombination.",
        "settings.hotkey.error": "Tastenkombination konnte nicht registriert werden.",
        "capture.error.empty": "Es wurde kein Text ausgew\u00e4hlt.",
        "capture.error.protected": "Text kann aus diesem Feld nicht kopiert werden.",
        "capture.error.no_focus": "Kein fokussiertes Textfeld gefunden.",
        "capture.error.timeout": "Das Kopieren der Auswahl hat zu lange gedauert.",
        "capture.error.clipboard_unavailable": "Die Zwischenablage ist nicht verf\u00fcgbar.",
        "capture.error.clipboard_restore_failed": (
            "Der vorherige Inhalt der Zwischenablage konnte nicht wiederhergestellt werden."
        ),
        "capture.error.unknown": "Die Auswahl konnte nicht gelesen werden.",
        "capture.large.message": "Diese Auswahl ist l\u00e4nger als 100.000 Zeichen.",
        "capture.large.truncate": "Ersten Teil vorlesen",
        "capture.large.cancel": "Abbrechen",
        "provider.title": "Lokale Stimme",
        "provider.state.setup_required": "Einrichtung erforderlich",
        "provider.state.downloading": "Wird heruntergeladen",
        "provider.state.validating": "Wird geprüft",
        "provider.state.initializing": "Wird initialisiert",
        "provider.state.repair_required": "Reparatur erforderlich",
        "provider.state.ready": "Bereit",
        "provider.state.removing": "Wird entfernt",
        "provider.state.error": "Fehler",
        "provider.download": "Modell herunterladen",
        "provider.cancel_download": "Download abbrechen",
        "provider.repair": "Reparieren",
        "provider.retry": "Erneut versuchen",
        "provider.remove": "Modell entfernen",
        "provider.download_progress": "Fortschritt des Modelldownloads",
        "provider.local_size": "Installierte Größe",
        "provider.download_size": "Downloadgröße",
        "provider.voice": "Stimme",
        "provider.quality": "Qualität",
        "provider.custom_voice_path": "Pfad zu einer Voice-Builder-JSON-Datei",
        "provider.choose_voice": "Voice-Builder-Profil auswählen",
        "provider.import_voice": "Stimme importieren",
    },
}


class Translator:
    def __init__(self, language: str = "en") -> None:
        self._language = language if language in _TRANSLATIONS else "en"

    def set_language(self, language: str) -> None:
        self._language = language if language in _TRANSLATIONS else "en"

    @property
    def language(self) -> str:
        return self._language

    def tr(self, key: str) -> str:
        lang_dict = _TRANSLATIONS.get(self._language, _TRANSLATIONS["en"])
        return lang_dict.get(key, _TRANSLATIONS["en"].get(key, key))

    def tr_count(self, key: str, count: int) -> str:
        """Translate a key and substitute a {count} placeholder."""
        return self.tr(key).format(count=count)

    @staticmethod
    def available_languages() -> list[str]:
        return list(_TRANSLATIONS.keys())
