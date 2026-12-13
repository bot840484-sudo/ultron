"""Language detection for Uzbek, Russian, and English."""

from __future__ import annotations

from typing import Optional


# ---------------------------------------------------------------------------
# Language codes
# ---------------------------------------------------------------------------

LANG_UZ = "uz"  # Uzbek
LANG_RU = "ru"  # Russian
LANG_EN = "en"  # English
LANG_NONE = None  # Undetected / mixed


# ---------------------------------------------------------------------------
# Helper sets ( Uzbek / Russian / English word lists )
# ---------------------------------------------------------------------------

# A small but practical set of high-frequency Uzbek words.
_UZ_SET = {
    "salom", "siz", "men", "sizga", "mening", "bu", "bu yerda", "bu ishlaydi",
    "bot", "admin", "foydalanuvchi", "xabar", "o'zgartirish", "yuklab",
    "telegram", "gruppa", "kanal", "xabarlar", "javob", "tugatish",
    "o'rnatish", "install", "kachatish", "yuklash", "yuklantiq",
}

# A small but practical set of high-frequency Russian words.
_RU_SET = {
    "привет", "здравствуйте", "меня", "тебя", "моё", "тебе", "мой",
    "бот", "админ", "сообщение", "изменить", "работает",
    "телеграм", "группа", "канал", "сообщения", "ответ",
    "завершить", "установить", "скачать", "загрузить", "отправка",
    "пользователь", "администратор",
}

# A small but practical set of high-frequency English words.
_EN_SET = {
    "hello", "hi", "hey", "bot", "admin", "message", "change",
    "works", "telegram", "group", "channel", "messages",
    "reply", "finish", "install", "download", "upload",
    "user", "owner", "send",
}


def _count_words(text: str, word_set: set[str]) -> int:
    """Count how many words from *text* appear in *word_set*."""

    # Normalise: lower‑case, split on non‑alphanumeric chars
    import re
    words = set(re.findall(r"[a-zа-яё\\u0600-\\u06FF]+", text.lower()))
    return len(words & word_set)


def detect_language(text: str) -> Optional[str]:
    """Detect the dominant language of *text*.

    Returns one of ``"uz"``, ``"ru"``, ``"en"``, or ``None`` if the
    text is too short / mixed / undetectable.

    The algorithm counts matches against small high‑frequency word sets
    for each language and picks the highest count — but only if that
    count is at least 1 *and* more than 50 % of the tokens in the text
    belong to that set.
    """

    if not text or not text.strip():
        return LANG_NONE

    # Tokenise: split on whitespace + punctuation, keep only meaningful tokens
    import re
    tokens = [t for t in re.findall(r"[a-zA-Zа-яёЎъәгіңқшчзһюяії№]+", text) if t.strip()]

    if not tokens:
        return LANG_NONE

    total = len(tokens)
    uz_count = _count_words(text, _UZ_SET)
    ru_count = _count_words(text, _RU_SET)
    en_count = _count_words(text, _EN_SET)

    # Determine the best match
    best: Optional[tuple[int, str]] = None
    for count, code in ((uz_count, LANG_UZ), (ru_count, LANG_RU), (en_count, LANG_EN)):
        if count > 0 and count / total > 0.5:
            best = (count, code)
            break  # first one that passes the threshold wins

    # If none passed the 50 % threshold, pick the highest count if > 0
    if best is None and max(uz_count, ru_count, en_count) > 0:
        # Fallback: just return the most frequent language
        mx = max(uz_count, ru_count, en_count)
        if mx == uz_count:
            best = (uz_count, LANG_UZ)
        elif mx == ru_count:
            best = (ru_count, LANG_RU)
        else:
            best = (en_count, LANG_EN)

    if best is None:
        return LANG_NONE

    return best[1]