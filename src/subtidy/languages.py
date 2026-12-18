"""Language identity: detect what a subtitle actually is, and what a translation should look like.

Zero dependencies. Two signals decide the answer:

  * the writing system (Latin, Cyrillic, Arabic, Hebrew, Greek, CJK, Hangul, Thai, Devanagari)
  * for Latin, the frequency of a small highly-frequent-word profile plus a diacritic fingerprint

That is enough to answer the two questions a library needs — "what language is this file really?"
and "did the translation actually happen?" — without shipping a model or calling a network service.
"""
from __future__ import annotations
import re
import unicodedata

from .text import decode

# writing systems, checked by code point range before any word scoring
SCRIPTS = [
    ("cyrillic", r"[\u0400-\u04FF]"),
    ("greek", r"[\u0370-\u03FF]"),
    ("arabic", r"[\u0600-\u06FF\u0750-\u077F]"),
    ("hebrew", r"[\u0590-\u05FF]"),
    ("hangul", r"[\uAC00-\uD7AF\u1100-\u11FF]"),
    ("kana", r"[\u3040-\u30FF]"),
    ("han", r"[\u4E00-\u9FFF\u3400-\u4DBF]"),
    ("thai", r"[\u0E00-\u0E7F]"),
    ("devanagari", r"[\u0900-\u097F]"),
]

# One profile per language: stop words, plus letters that are characteristic of it.
PROFILES: dict[str, dict] = {
    "en": {"words": {"the", "and", "you", "that", "with", "have", "this", "what", "from", "your",
                     "they", "would", "there", "about", "which", "when", "them", "were", "been",
                     "don't", "isn't", "wasn't", "could", "should", "into", "just", "like"},
           "letters": ""},
    "hr": {"words": {"je", "sam", "nije", "što", "kako", "sve", "sada", "ali", "smo", "će",
                     "nema", "ima", "ovo", "toga", "koji", "koja", "gdje", "jer", "bio", "bila", "zašto",
                     "nisi", "nemaš", "želim", "znaš", "misliš", "govoriš", "gledaj", "ovdje", "tamo",
                     "samo", "više", "možda", "molim", "hvala", "dobro", "loše", "ljudi", "vrijeme",
                     "zdravo", "prijatelju", "prijatelj", "dobar", "dan", "noć", "volim", "želim",
                     "možeš", "nemoj", "stvarno", "naravno", "naravno", "uopće", "zaista"},
           "letters": "čćžšđ"},
    "sr": {"words": {"je", "sam", "nije", "šta", "kako", "sve", "sada", "ali", "smo", "će",
                     "nema", "ima", "ovo", "toga", "koji", "koja", "gde", "jer", "bio", "bila", "zašto",
                     "zdravo", "prijatelju", "hvala", "dobro", "molim", "takođe", "uopšte", "zaista"},
           "letters": "čćžšđђћџљњ"},
    "bs": {"words": {"je", "sam", "nije", "šta", "kako", "sve", "sada", "ali", "smo", "će",
                     "nema", "ima", "ovo", "toga", "koji", "koja", "gdje", "jer", "bio", "bila"},
           "letters": "čćžšđ"},
    "sl": {"words": {"je", "sem", "ni", "kaj", "vse", "zdaj", "ampak", "smo", "bo", "tudi",
                     "lahko", "tako", "ko", "ki", "kje"},
           "letters": "čšž"},
    "de": {"words": {"der", "die", "das", "und", "ist", "nicht", "ich", "du", "wir", "sie",
                     "mit", "für", "auf", "ein", "eine", "auch", "aber", "dass", "wie", "wenn"},
           "letters": "äöüß"},
    "fr": {"words": {"le", "la", "les", "et", "est", "que", "qui", "dans", "pour", "pas",
                     "vous", "nous", "avec", "sur", "mais", "comme", "tout", "plus", "je", "il"},
           "letters": "àâçéèêëîïôùûüÿœ"},
    "es": {"words": {"el", "la", "los", "las", "que", "de", "en", "y", "es", "un", "una",
                     "por", "con", "para", "no", "se", "su", "al", "como", "más", "pero"},
           "letters": "ñáéíóúü"},
    "it": {"words": {"il", "la", "che", "di", "e", "un", "una", "per", "con", "non", "sono",
                     "mi", "si", "come", "più", "ma", "questo", "quella", "anche", "della"},
           "letters": "àèéìòù"},
    "pt": {"words": {"o", "a", "os", "as", "que", "de", "em", "e", "é", "um", "uma", "para",
                     "com", "não", "se", "por", "mais", "como", "mas", "muito"},
           "letters": "ãõçáâéêíóôú"},
    "nl": {"words": {"de", "het", "een", "en", "van", "ik", "je", "niet", "dat", "is",
                     "op", "met", "voor", "zijn", "maar", "ook", "als", "wat", "we", "hier"},
           "letters": "", "digraphs": ("ij",),
           "words2": set()},
    "pl": {"words": {"nie", "jest", "się", "tak", "jak", "ale", "co", "ja", "ty", "my",
                     "na", "do", "z", "w", "że", "to", "dla", "już", "bardzo", "może",
                     "wiem", "chcę", "masz", "jestem", "jesteś", "tutaj", "teraz", "proszę",
                     "dziękuję", "dobrze", "ludzie", "czas", "nic", "tylko", "jeszcze"},
           "letters": "ąćęłńóśźż"},
    "cs": {"words": {"je", "se", "na", "to", "že", "jak", "ale", "co", "jsem", "jsi",
                     "není", "tak", "pro", "který", "kde", "když", "už", "tady", "dobře",
                     "nevím", "mluvíš", "příteli", "dělat", "teď", "prosím", "děkuji", "čem"},
           "letters": "ěščřžýáíéůúťďň"},
    "hu": {"words": {"a", "az", "és", "hogy", "nem", "is", "de", "van", "még", "csak",
                     "mint", "aki", "ami", "itt", "most", "nagyon", "kell", "lesz"},
           "letters": "áéíóöőúüű"},
    "ro": {"words": {"și", "să", "nu", "este", "un", "o", "care", "de", "la", "cu",
                     "în", "pe", "pentru", "dar", "mai", "din", "că", "sunt"},
           "letters": "ăâîșț"},
    "da": {"words": {"og", "er", "ikke", "jeg", "det", "at", "en", "et", "du", "vi", "med",
                     "for", "på", "har", "som", "men", "kan", "der", "til", "hvad",
                     "om", "af", "jeg", "ikke", "når", "også", "meget", "godt", "den"},
           "letters": "æøå"},
    "sv": {"words": {"och", "är", "inte", "jag", "det", "att", "en", "ett", "du", "vi", "med",
                     "för", "på", "har", "som", "men", "kan", "där", "till", "vad"},
           "letters": "åäö"},
    "fi": {"words": {"ja", "on", "ei", "että", "se", "minä", "sinä", "me", "te", "kanssa",
                     "mutta", "kun", "niin", "ole", "olen", "mitä", "tämä", "hyvä"},
           "letters": "äö"},
    "id": {"words": {"yang", "dan", "di", "ini", "itu", "dengan", "untuk", "tidak", "dari",
                     "saya", "kamu", "kami", "ada", "akan", "bisa", "apa", "sudah", "kita",
                     "adalah", "bahasa", "orang", "tahu", "sini", "sana", "kalimat"},
           "letters": ""},
    "tr": {"words": {"ve", "bir", "bu", "ne", "için", "ama", "çok", "daha", "gibi", "kadar",
                     "ben", "sen", "biz", "onlar", "değil", "var", "yok"},
           "letters": "ğışçöüİ"},
    "ru": {"words": {"и", "в", "не", "на", "что", "это", "ты", "мы", "он", "она",
                     "как", "но", "же", "для", "всё", "если", "уже", "там"},
           "letters": "", "script": "cyrillic"},
    "uk": {"words": {"і", "в", "не", "на", "що", "це", "ти", "ми", "він", "вона",
                     "як", "але", "для", "все", "якщо", "вже", "там", "є"},
           "letters": "іїєґ", "script": "cyrillic"},
    "bg": {"words": {"и", "в", "не", "на", "че", "това", "ти", "ние", "той", "тя",
                     "как", "но", "за", "всичко", "ако", "вече", "там"},
           "letters": "ъщ", "script": "cyrillic"},
    "el": {"words": {"και", "το", "να", "είναι", "που", "δεν", "με", "για", "αυτό", "αλλά"},
           "letters": "", "script": "greek"},
    "ar": {"words": {"و", "في", "من", "على", "أن", "هو", "هي", "لا", "ما", "هذا", "مع"},
           "letters": "", "script": "arabic"},
    "he": {"words": {"של", "את", "זה", "לא", "עם", "הוא", "היא", "אני", "על", "כל"},
           "letters": "", "script": "hebrew"},
    "ja": {"words": set(), "letters": "", "script": "kana"},
    "zh": {"words": set(), "letters": "", "script": "han"},
    "ko": {"words": set(), "letters": "", "script": "hangul"},
    "th": {"words": set(), "letters": "", "script": "thai"},
    "hi": {"words": set(), "letters": "", "script": "devanagari"},
}

# Languages close enough that a mislabel between them is not worth reporting.
FAMILIES = {"hr": "south-slavic", "bs": "south-slavic", "sr": "south-slavic",
            "no": "nordic", "da": "nordic", "sv": "nordic"}

SCRIPT_LANG = {"kana": "ja", "han": "zh", "hangul": "ko", "thai": "th",
               "devanagari": "hi", "hebrew": "he", "arabic": "ar", "greek": "el"}

WORD = re.compile(r"[^\W\d_']+", re.UNICODE)


def script_of(text: str) -> str:
    """Dominant writing system: a script must own half the letters, not merely appear."""
    counts = {name: len(re.findall(pat, text)) for name, pat in SCRIPTS}
    letters = sum(ch.isalpha() for ch in text)
    if letters == 0:
        return "latin"
    cjk = counts["kana"] + counts["han"]
    if cjk and cjk / letters >= 0.5:
        # a Chinese file with a handful of kana is still Chinese: han must dominate to win
        kana, han = counts["kana"], counts["han"]
        return "kana" if (kana >= han or kana >= 2) and kana * 3 >= max(han, 1) else "han"
    best = max((k for k in counts if k not in ("kana", "han")), key=lambda k: counts[k], default=None)
    if best and counts[best] / letters >= 0.5:
        return best
    return "latin"


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text.lower())


def detect(text: str, hint: str | None = None) -> tuple[str, float]:
    """Return (language, confidence 0..1).

    `hint` is the language a filename claims (".hr.srt" -> "hr"). It only breaks ties inside a
    family: it can never turn German text into Croatian.
    """
    if not text.strip():
        return ("unknown", 0.0)
    sample = _normalise(text)
    script = script_of(sample)
    if script in SCRIPT_LANG:
        return (SCRIPT_LANG[script], 0.9)
    tokens = WORD.findall(sample)
    if not tokens:
        return ("unknown", 0.0)
    token_set = set(tokens)
    if script == "cyrillic":
        cyr = _cyrillic_family(sample)
        if cyr:
            return (cyr, 0.85)
    scores: dict[str, float] = {}
    for lang, prof in PROFILES.items():
        # score only profiles written in the script we actually found: comparing a Latin profile
        # against Cyrillic text can only produce noise
        if (prof.get("script") or "latin") != script:
            continue
        matched = token_set & prof["words"]
        # length-weighted: "und" or "the" is evidence, a bare "i" or "o" is not.
        # MIN_EVIDENCE: two one-letter particles ("o", "a") used to make Czech text score as
        # Portuguese; a language needs either five characters of stop words or one 4+ letter word.
        weight = sum(len(w) ** 1.5 for w in matched)
        if not matched:
            continue
        chars = sum(len(w) for w in matched)
        longest = max(len(w) for w in matched)
        if not (chars >= 4 and (len(matched) >= 2 or longest >= 4)):
            continue
        score = weight / max(sum(len(w) ** 1.5 for w in prof["words"]), 1.0)
        # a letter fingerprint needs to actually repeat: "i" alone made Dutch win English text
        own = [ch for ch in prof.get("letters", "") if not ch.isascii()]
        if own and sum(sample.count(ch) for ch in own) >= 2:
            score += 0.15
        if any(dg in sample for dg in prof.get("digraphs", ())):
            score += 0.10
        scores[lang] = score
    scores = {k: v for k, v in scores.items() if v > 0}
    if not scores:
        return ("latin-unknown", 0.1)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    if hint and hint in scores:
        family = FAMILIES.get(hint)
        same = [l for l, sc in ranked if l == hint or (family and FAMILIES.get(l) == family)]
        if same and ranked[0][1] - scores[same[0]] < 0.15 * max(ranked[0][1], 1e-6):
            ranked = [(same[0], scores[same[0]])] + [kv for kv in ranked if kv[0] != same[0]]
    best, best_score = ranked[0]
    runner = ranked[1][1] if len(ranked) > 1 else 0.0
    confidence = min(1.0, (best_score - runner) / max(best_score, 1e-6) + min(best_score, 1))
    return (best, round(confidence, 3))


def _cyrillic_family(sample: str) -> str | None:
    """ru / uk / bg / sr share one alphabet; their distinctive letters decide."""
    if any(ch in sample for ch in "ђћџљњјѕѓќ"):
        return "sr"
    if any(ch in sample for ch in "іїєґ"):
        return "uk"
    if any(ch in sample for ch in "ыэё"):
        return "ru"
    if sample.count("ъ") >= 2 or "ъ" in sample.split():
        return "bg"
    return None


def expected_script(lang: str) -> str:
    return PROFILES.get(lang, {}).get("script") or "latin"


def looks_like(text: str, lang: str, threshold: float = 0.0) -> bool:
    """Is this line plausibly in `lang`? Used to spot lines a translation never touched."""
    prof = PROFILES.get(lang)
    if not prof:
        return False
    sample = _normalise(text)
    if prof.get("script") and script_of(sample) != prof["script"]:
        return False
    tokens = WORD.findall(sample)
    if not tokens:
        return False
    # SHORT_LINE: a short line used to be accepted on a single matched word, which flagged good
    # Croatian lines such as "Ne vidim je!" as French because both languages use "je". One hit is
    # coincidence; two hits in a line are evidence.
    hits = len(set(tokens) & prof["words"])
    return hits >= 2


# Human-readable names, because a prompt says "Translate from English to Croatian", not "en to hr".
NAMES = {
    "en": "English", "hr": "Croatian", "sr": "Serbian", "bs": "Bosnian", "sl": "Slovenian",
    "de": "German", "fr": "French", "es": "Spanish", "it": "Italian", "pt": "Portuguese",
    "nl": "Dutch", "pl": "Polish", "cs": "Czech", "sk": "Slovak", "hu": "Hungarian",
    "ro": "Romanian", "tr": "Turkish", "ru": "Russian", "uk": "Ukrainian", "bg": "Bulgarian",
    "da": "Danish", "fi": "Finnish", "id": "Indonesian", "sv": "Swedish",
    "el": "Greek", "ar": "Arabic", "he": "Hebrew", "ja": "Japanese", "zh": "Chinese",
    "ko": "Korean", "th": "Thai", "hi": "Hindi",
}


# Subtitle tooling writes three-letter codes (eng, hrv, cze); detection answers in two letters.
ISO3 = {
    "eng": "en", "hrv": "hr", "srp": "sr", "bos": "bs", "slv": "sl", "deu": "de", "ger": "de",
    "fra": "fr", "fre": "fr", "spa": "es", "ita": "it", "por": "pt", "nld": "nl", "dut": "nl",
    "pol": "pl", "ces": "cs", "cze": "cs", "slk": "sk", "slo": "sk", "hun": "hu", "ron": "ro",
    "rum": "ro", "tur": "tr", "rus": "ru", "ukr": "uk", "bul": "bg", "ell": "el", "gre": "el",
    "ara": "ar", "heb": "he", "jpn": "ja", "zho": "zh", "chi": "zh", "kor": "ko", "tha": "th",
    "hin": "hi", "ind": "id", "msa": "ms", "may": "ms", "swe": "sv", "nor": "no", "dan": "da",
    "fin": "fi", "isl": "is", "ice": "is", "cat": "ca", "eus": "eu", "baq": "eu", "glg": "gl",
    "lit": "lt", "lav": "lv", "est": "et", "vie": "vi", "fas": "fa", "per": "fa", "urd": "ur",
}


def canonical(code: str) -> str:
    """Normalise a language label to the two-letter form this package uses."""
    low = (code or "").lower()
    if low in NAMES:
        return low
    if low in ISO3:
        return ISO3[low]
    base = low.split("-")[0]
    return ISO3.get(base, base)


def name(code: str) -> str:
    """ISO code or a label -> a name safe to put in a prompt ("hr" -> "Croatian")."""
    if not code:
        return code
    low = canonical(code)
    return NAMES.get(low, code)


def same_language(a: str, b: str) -> bool:
    """True when two labels mean the same language, allowing for families and unknown values."""
    if not a or not b:
        return False
    if a == b:
        return True
    fa, fb = FAMILIES.get(a), FAMILIES.get(b)
    return bool(fa and fa == fb)


def inventory(sidecars: dict, cache: dict | None = None) -> dict[str, list[str]]:
    """{filename: path} -> {detected language: [filenames]}, using content, not the filename.

    The filename is passed as a hint so "movie.hr.srt" that is really Serbian lands in the
    south-slavic family instead of being reported as a mismatch.
    """
    out: dict[str, list[str]] = {}
    for label, path in sidecars.items():
        try:
            stat = path.stat()
        except OSError:
            continue
        key = str(path)
        lang = None
        if cache is not None:
            hit = cache.get(key)
            if hit and hit[0] == stat.st_mtime and hit[1] == stat.st_size:
                lang = hit[2]
        if lang is None:
            try:
                text = decode(path.read_bytes())
            except OSError:
                continue
            lang, _conf = detect(text, hint=label)
            if cache is not None:
                cache[key] = (stat.st_mtime, stat.st_size, lang)
        out.setdefault(lang, []).append(label)
    return out
