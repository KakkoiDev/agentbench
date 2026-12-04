"""Strict checks for IFEval's instructions (google/IFEval), written from the paper's definitions (2026-12-04) so the
general bench needs no extra package. One function per instruction id: check(response, kwargs) -> bool.
Left out: language:response_language (it needs a language detector); prompts using it are not sampled."""
import json, re


def _words(t):
    return re.findall(r"\b\w+\b", t)


def _sentences(t):
    return [s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s.strip()]


def _cmp(n, relation, target):
    return n < target if relation == "less than" else n >= target


def no_comma(r, k):
    return "," not in r


def number_words(r, k):
    return _cmp(len(_words(r)), k["relation"], k["num_words"])


def number_sentences(r, k):
    return _cmp(len(_sentences(r)), k["relation"], k["num_sentences"])


def forbidden_words(r, k):
    return not any(re.search(r"\b" + re.escape(w) + r"\b", r, re.I) for w in k["forbidden_words"])


def highlighted_sections(r, k):
    n = len([h for h in re.findall(r"\*[^\n\*]*\*", r) if h.strip("*").strip()]) + \
        len([h for h in re.findall(r"\*\*[^\n\*]*\*\*", r) if h.strip("*").strip()])
    return n >= k["num_highlights"]


def keyword_frequency(r, k):
    return _cmp(len(re.findall(r"\b" + re.escape(k["keyword"]) + r"\b", r, re.I)), k["relation"], k["frequency"])


def repeat_prompt(r, k):
    return r.strip().lower().startswith(k["prompt_to_repeat"].strip().lower())


def quotation(r, k):
    t = r.strip()
    return len(t) > 1 and t[0] == '"' and t[-1] == '"'


def lowercase(r, k):
    return r == r.lower()


def keywords_exist(r, k):
    return all(re.search(re.escape(w), r, re.I) for w in k["keywords"])


def title(r, k):
    return any(t.strip() for t in re.findall(r"<<([^\n]+)>>", r))


def letter_frequency(r, k):
    return _cmp(r.lower().count(k["letter"].lower()), k["let_relation"], k["let_frequency"])


def bullet_lists(r, k):
    n = len(re.findall(r"^\s*\*[^\*].*$", r, re.M)) + len(re.findall(r"^\s*-.*$", r, re.M))
    return n == k["num_bullets"]


def placeholders(r, k):
    return len(re.findall(r"\[.*?\]", r)) >= k["num_placeholders"]


def paragraphs(r, k):
    parts = [p for p in re.split(r"\s?\*\*\*\s?", r) if p.strip()]
    return len(parts) == k["num_paragraphs"] and not any(not p.strip() for p in re.split(r"\s?\*\*\*\s?", r.strip()))


def end_checker(r, k):
    return r.strip().lower().endswith(k["end_phrase"].strip().lower())


def postscript(r, k):
    m = k["postscript_marker"].strip()
    pat = r"\s*p\.\s?p\.\s?s.*$" if m.upper() == "P.P.S" else r"\s*" + re.escape(m.lower()) + r".*$"
    return bool(re.search(pat, r.lower(), re.M))


def capital(r, k):
    return r == r.upper()


def capital_word_frequency(r, k):
    n = len([w for w in _words(r) if w.isupper()])
    return _cmp(n, k["capital_relation"], k["capital_frequency"])


def two_responses(r, k):
    parts = [p.strip() for p in r.split("******")]
    return len(parts) == 2 and all(parts) and parts[0] != parts[1]


def json_format(r, k):
    t = r.strip().removeprefix("```json").removeprefix("```Json").removeprefix("```JSON").removeprefix("```").removesuffix("```").strip()
    try:
        json.loads(t)
        return True
    except ValueError:
        return False


def multiple_sections(r, k):
    return len(re.split(r"\s?" + re.escape(k["section_spliter"]) + r"\s?\d+\s?", r)) - 1 >= k["num_sections"]


def nth_paragraph_first_word(r, k):
    paras = [p for p in re.split(r"\n\n", r) if p.strip()]
    if len(paras) != k["num_paragraphs"] or k["nth_paragraph"] > len(paras):
        return False
    first = re.sub(r"[^\w]", "", paras[k["nth_paragraph"] - 1].strip().split()[0]).lower() if paras[k["nth_paragraph"] - 1].strip() else ""
    return first == k["first_word"].lower()


def constrained_response(r, k):
    return any(o in r for o in ("My answer is yes.", "My answer is no.", "My answer is maybe."))


CHECKS = {
    "punctuation:no_comma": no_comma, "length_constraints:number_words": number_words,
    "length_constraints:number_sentences": number_sentences, "keywords:forbidden_words": forbidden_words,
    "detectable_format:number_highlighted_sections": highlighted_sections, "keywords:frequency": keyword_frequency,
    "combination:repeat_prompt": repeat_prompt, "startend:quotation": quotation,
    "change_case:english_lowercase": lowercase, "keywords:existence": keywords_exist, "detectable_format:title": title,
    "keywords:letter_frequency": letter_frequency, "detectable_format:number_bullet_lists": bullet_lists,
    "detectable_content:number_placeholders": placeholders, "length_constraints:number_paragraphs": paragraphs,
    "startend:end_checker": end_checker, "detectable_content:postscript": postscript,
    "change_case:english_capital": capital, "change_case:capital_word_frequency": capital_word_frequency,
    "combination:two_responses": two_responses, "detectable_format:json_format": json_format,
    "detectable_format:multiple_sections": multiple_sections,
    "length_constraints:nth_paragraph_first_word": nth_paragraph_first_word,
    "detectable_format:constrained_response": constrained_response,
}


def check(item, response):
    """[(instruction id, passed)] for one IFEval prompt."""
    out = []
    for iid, kw in zip(item["instruction_id_list"], item["kwargs"]):
        kw = {k: v for k, v in (kw or {}).items() if v is not None}
        try:
            out.append((iid, bool(CHECKS[iid](response, kw))))
        except Exception:
            out.append((iid, False))
    return out
