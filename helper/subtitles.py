import re

def language_text(Subtitle):
    return f"{Subtitle.get('DisplayTitle') or ''} {Subtitle.get('language') or ''}".lower()

def has_foreign_language_hint(Subtitle):
    Title = str(Subtitle.get('DisplayTitle') or '').lower()

    if not Title:
        return False

    LatinMarkers = {"eng", "english", "jpn", "japanese", "kor", "korean", "fre", "fra", "french", "ger", "deu", "german", "spa", "spanish", "ita", "italian", "rus", "russian", "por", "portuguese", "tha", "thai", "vie", "vietnamese", "hin", "hindi"}

    if any(Token in LatinMarkers for Token in re.split(r"[^a-z0-9]+", Title)):
        return True

    return any(Marker in Title for Marker in ("英文", "英语", "日文", "日语", "日語", "韩文", "韩语", "韓文", "韓語", "法语", "法語", "德语", "德文", "西班牙", "俄语", "俄文", "意大利", "葡萄牙", "泰语", "泰文", "越南"))

def is_foreign_only(Subtitle):
    # An untagged track whose title names a foreign language (and carries no
    # Chinese marker) is evidence enough not to gamble on it being Chinese.
    # Bilingual titles like "简体&English" keep the Chinese hint and stay eligible.
    return has_foreign_language_hint(Subtitle) and not (is_chinese(Subtitle) or is_simplified_chinese(Subtitle) or is_traditional_chinese(Subtitle))

def is_default(Subtitle):
    return Subtitle.get('Default', False) or Subtitle.get('default', False) or "(default" in str(Subtitle.get('DisplayTitle') or '').lower()

def is_default_ass(Subtitle):
    return is_default(Subtitle) and str(Subtitle.get('Codec', '') or '').lower() in ("ass", "ssa")

def is_forced(Subtitle):
    return Subtitle.get('Forced', False) or "forced" in str(Subtitle.get('DisplayTitle') or '').lower()

def is_chinese(Subtitle):
    Text = language_text(Subtitle)
    Language = str(Subtitle.get('language') or '').lower()

    if Language in ("chi", "zho", "zh", "chs", "cht", "zh-cn", "zh_cn", "zh-tw", "zh_tw", "zh-hans", "zh-hant"):
        return True

    return any(Marker in Text for Marker in ("chinese", "中文", "汉语", "漢語", "mandarin", "zho", "chs", "cht")) or Text.startswith("zh") or " zh" in Text or "zh-" in Text or "zh_" in Text or Text.endswith(" chi") or "chi-" in Text or "chi_" in Text

def is_simplified_chinese(Subtitle):
    Text = language_text(Subtitle)
    return any(Marker in Text for Marker in ("simplified", "简体", "简中", "简体中文", "chs", "zh-cn", "zh_cn", "zh-hans", "zhhans"))

def is_traditional_chinese(Subtitle):
    Text = language_text(Subtitle)
    return any(Marker in Text for Marker in ("traditional", "繁體", "繁体", "繁體中文", "繁体中文", "cht", "zh-tw", "zh_tw", "zh-hant", "zhhant"))

def matches_preference(Subtitle, SubtitlesLanguageDefault):
    Title = str(Subtitle.get('DisplayTitle') or '').lower()
    Language = str(Subtitle.get('language') or '').lower()
    return bool(SubtitlesLanguageDefault) and (SubtitlesLanguageDefault in Title or SubtitlesLanguageDefault in Language or (SubtitlesLanguageDefault == "forced_only" and is_forced(Subtitle)))

def get_PreferredSubtitle(SubtitleStreams, SubtitlesLanguageDefault):
    Preference = (SubtitlesLanguageDefault or "").lower()
    ChinesePreference = any(Marker in Preference for Marker in ("chinese", "中文", "汉语", "漢語", "mandarin", "zho")) or Preference.startswith("zh") or Preference.startswith("chi ") or Preference.startswith("chi-") or Preference.startswith("chi_") or "zh-" in Preference or "zh_" in Preference or Preference == "chi"
    TraditionalPreference = any(Marker in Preference for Marker in ("traditional", "繁體", "繁体", "cht", "zh-tw", "zh_tw", "zh-hant", "zhhant"))
    Defaults = [Subtitle for Subtitle in SubtitleStreams if is_default(Subtitle)]
    PreferredSubtitle = None

    # Highest priority: CoreELEC/Kodi preferred subtitle language.
    if Preference and Preference not in ("original", "none"):
        if ChinesePreference:
            FirstChinese = is_traditional_chinese if TraditionalPreference else is_simplified_chinese
            PreferredSubtitle = next((Subtitle for Subtitle in SubtitleStreams if Subtitle.get('external', False) and FirstChinese(Subtitle)), None)
            PreferredSubtitle = PreferredSubtitle or next((Subtitle for Subtitle in SubtitleStreams if not Subtitle.get('external', False) and FirstChinese(Subtitle)), None)
            PreferredSubtitle = PreferredSubtitle or next((Subtitle for Subtitle in SubtitleStreams if Subtitle.get('external', False) and is_chinese(Subtitle)), None)
            PreferredSubtitle = PreferredSubtitle or next((Subtitle for Subtitle in SubtitleStreams if not Subtitle.get('external', False) and is_chinese(Subtitle)), None)
        else:
            PreferredSubtitle = next((Subtitle for Subtitle in SubtitleStreams if Subtitle.get('external', False) and matches_preference(Subtitle, SubtitlesLanguageDefault)), None)
            PreferredSubtitle = PreferredSubtitle or next((Subtitle for Subtitle in SubtitleStreams if not Subtitle.get('external', False) and matches_preference(Subtitle, SubtitlesLanguageDefault)), None)

    # Second priority: Emby's default subtitle.
    if not PreferredSubtitle and Defaults:
        PreferredSubtitle = next((Subtitle for Subtitle in Defaults if Subtitle.get('external', False)), Defaults[0])

    # Last resort: an external subtitle without any language tag
    # (e.g. mkv tracks with Language=null and DisplayTitle like "(ASS)"),
    # which is common for Chinese fansubs. Only used when a Chinese
    # language preference is set, so other preferences are unaffected.
    UnknownLanguages = ("", "undefined", "und", "misc")

    if not PreferredSubtitle and ChinesePreference:
        PreferredSubtitle = next((Subtitle for Subtitle in SubtitleStreams if Subtitle.get('external', False) and not is_forced(Subtitle) and not is_foreign_only(Subtitle) and str(Subtitle.get('language') or '').strip().lower() in UnknownLanguages), None)

    return PreferredSubtitle, ChinesePreference

def is_LanguagePreferred(PreferredSubtitle, SubtitlesLanguageDefault, ChinesePreference):
    if not PreferredSubtitle or not SubtitlesLanguageDefault:
        return False

    return matches_preference(PreferredSubtitle, SubtitlesLanguageDefault) or (ChinesePreference and is_chinese(PreferredSubtitle))
