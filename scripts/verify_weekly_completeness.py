from __future__ import annotations

from pathlib import Path
from datetime import date,timedelta
import html
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
START_WEEK = "2026-W40"
MIN_FACTUAL_SECTIONS = 4
MIN_FACTUAL_BLOCKS = 4
MIN_MONETIZATION_BLOCKS = 2
NO_BUSINESS_FROM = "2026-W45"
MIN_CONCLUSIONS = 3
MIN_BLOCK_CHARS = 520

def fail(errors: list[str], message: str) -> None:
    errors.append(message)

def front_matter_value(text: str, key: str) -> str | None:
    match = re.search(rf"(?m)^{re.escape(key)}:\s*(.+?)\s*$", text)
    return match.group(1).strip().strip('"').strip("'") if match else None

def section_blocks(text: str) -> list[tuple[str, str, str]]:
    matches = list(re.finditer(r"(?m)^##\s+(.+?)(?:\s+\{#([a-z0-9-]+)\})?\s*$", text))
    result = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        title = match.group(1).strip()
        section_id = (match.group(2) or ("conclusions" if title in {"Итоги недели", "Week in review"} else "")).strip()
        result.append((title, section_id, text[match.end():end].strip()))
    return result

def h3_blocks(text: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"(?m)^###\s+(.+?)\s*$", text))
    result = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        result.append((match.group(1).strip(), text[match.end():end].strip()))
    return result

def visible_text_len(text: str) -> int:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return len(text)

FROM='2026-W47'
EMOJI_FROM='2026-W49'
EMOJIS=frozenset('\U0001f9e0\U0001f512\U0001f916\U0001f9f1\U0001f3e6\U0001f9e9\U0001f539')
def emoji_prefixes(text):
    return [block.split(' ',1)[0] for block in text.split('\n\n')[1:-1]]
RU=('', '\u044f\u043d\u0432\u0430\u0440\u044f','\u0444\u0435\u0432\u0440\u0430\u043b\u044f','\u043c\u0430\u0440\u0442\u0430','\u0430\u043f\u0440\u0435\u043b\u044f','\u043c\u0430\u044f','\u0438\u044e\u043d\u044f','\u0438\u044e\u043b\u044f','\u0430\u0432\u0433\u0443\u0441\u0442\u0430','\u0441\u0435\u043d\u0442\u044f\u0431\u0440\u044f','\u043e\u043a\u0442\u044f\u0431\u0440\u044f','\u043d\u043e\u044f\u0431\u0440\u044f','\u0434\u0435\u043a\u0430\u0431\u0440\u044f')
EN=('','January','February','March','April','May','June','July','August','September','October','November','December')
def enabled(w):return w>=FROM
def header(w,lang):
    z=date.fromisocalendar(int(w[:4]),int(w[-2:]),4);a=z-timedelta(days=6);m=RU if lang=='ru' else EN
    title='\u0413\u043b\u0430\u0432\u043d\u043e\u0435 \u0437\u0430 \u043d\u0435\u0434\u0435\u043b\u044e:' if lang=='ru' else 'Weekly highlights:'
    suffix=' \u0433\u043e\u0434\u0430' if lang=='ru' else ''
    if a.month==z.month and a.year==z.year:period=f'{a.day:02d}-{z.day:02d} {m[z.month]} {z.year}{suffix}'
    elif a.year==z.year:period=f'{a.day:02d} {m[a.month]} - {z.day:02d} {m[z.month]} {z.year}{suffix}'
    else:period=f'{a.day:02d} {m[a.month]} {a.year}{suffix} - {z.day:02d} {m[z.month]} {z.year}{suffix}'
    return title,period

def plain_conclusion(week,t):
    if not t.strip() or t!=t.strip() or '\n' in t or '\r' in t:return False
    if re.search(r"https?://|\[[^\]]+\]\(|\*\*|\x60|__",t):return False
    if week<'2026-W49':return not re.search(r"[<>]",t)
    if t.startswith(('<','>')):return False
    return not re.search(r"[<>](?![ \t\u00a0\u202f]*[0-9])",t)
def verify_weekly_parity(week,label,site,text,errors):
    lang='en' if label=='EN' else 'ru';title,period=header(week,lang)
    if not re.search(r'(?m)^# '+re.escape(title)+r'\n\n\*\*'+re.escape(period)+r'\*\*$',site):
        fail(errors,f"{week}: {label} fixed Weekly heading/period mismatch")
    parts=[body for _,id,body in section_blocks(site) if id=='conclusions']
    lines=re.findall(r'(?m)^(\d+)\. (.+)$',parts[0]) if len(parts)==1 else []
    if len(lines)<3 or [int(n) for n,_ in lines]!=list(range(1,len(lines)+1)):
        fail(errors,f"{week}: {label} invalid ordered conclusions");return
    if any(not plain_conclusion(week,t) for _,t in lines):
        fail(errors,f"{week}: {label} conclusions must be plain safe text");return
    url='https://news.carni.ltd'+('/en' if lang=='en' else '')+'/weekly/'+week+'/'
    cta='Read the full weekly analysis' if lang=='en' else '\u0427\u0438\u0442\u0430\u0442\u044c \u043d\u0435\u0434\u0435\u043b\u044c\u043d\u044b\u0439 \u0440\u0430\u0437\u0431\u043e\u0440'
    if week>=EMOJI_FROM:
        emojis=emoji_prefixes(text)
        if len(emojis)!=len(lines) or any(e not in EMOJIS for e in emojis):
            fail(errors,f'{week}: {label} each conclusion must begin with one allowed emoji');return
        prefixes=[e+' ' for e in emojis]
    else:prefixes=[n+'. ' for n,_ in lines]
    expected='<b>'+html.escape(title,quote=False)+'</b>\n'+period+'\n\n'+'\n\n'.join(prefix+html.escape(t,quote=False) for prefix,(_,t) in zip(prefixes,lines))+f'\n\n<a href="{url}">{cta}</a>'
    if text!=expected or len(text.encode('utf-16-le'))//2>3500:
        fail(errors,f"{week}: {label} Telegram must equal site conclusions and fit 3500 UTF-16 units")

def verify_weekly_teaser(week: str, label: str, text: str, errors: list[str]) -> None:
    """W44+ public acceptance mirror of private Weekly Telegram contract."""
    lang = "en" if label == "EN" else "ru"
    text = text.strip()
    if len(text) < 1700:
        fail(errors, f"{week}: {label} teaser too short (<1700 characters)")
    if len(text) > 3500:
        fail(errors, f"{week}: {label} teaser too long (>3500 characters)")
    if re.search(r"В полном обзоре\s*:|In the full (?:report|analysis)\s*:", text, re.I):
        fail(errors, f"{week}: {label} teaser contains prohibited meta-inventory")
    if re.search(r"\[[^\]]+\]\(https?://[^)]+\)", text):
        fail(errors, f"{week}: {label} teaser contains raw Markdown link")
    url = f"https://news.carni.ltd{'/en' if lang == 'en' else ''}/weekly/{week}/"
    matches = list(re.finditer(r'<a href="([^"]+)">([^<>]+)</a>', text))
    label_expected = "Read the full weekly analysis" if lang == "en" else "Читать недельный разбор"
    if (len(matches) != 1 or matches[0].group(1) != url
            or matches[0].group(2) != label_expected or text.count(url) != 1):
        fail(errors, f"{week}: {label} teaser must have exactly one labeled HTML CTA")
    if not matches or not text.endswith(matches[0].group(0)):
        fail(errors, f"{week}: {label} teaser CTA must be last")
    tags = re.findall(r"<[^>]*>", text)
    expected_anchor = f'<a href="{url}">'
    depth = 0
    bold = 0
    invalid_tag = False
    for tag in tags:
        if tag == "<b>":
            depth += 1
            bold += 1
        elif tag == "</b>":
            depth -= 1
            if depth < 0:
                invalid_tag = True
        elif tag not in (expected_anchor, "</a>"):
            invalid_tag = True
    if invalid_tag or depth != 0 or bold < 7:
        fail(errors, f"{week}: {label} teaser invalid HTML or insufficient sections")
    plain = re.sub(r"<[^>]*>", "", text)
    if (re.search(r"[<>]", plain) or re.search(r"https?://\S+", plain, re.I)
            or re.search(r"&(?!amp;|lt;|gt;|quot;|#\d+;|#x[0-9a-f]+;)", plain, re.I)):
        fail(errors, f"{week}: {label} teaser contains raw URL or invalid HTML characters")
    if week < NO_BUSINESS_FROM and len(re.findall(r"(?m)^\s*•\s+\S", text)) < 3:
        fail(errors, f"{week}: {label} teaser missing three concrete business points")
    if week >= NO_BUSINESS_FROM and re.search(r"<b>\s*(?:Возможности для бизнеса|Идеи для бизнеса|Business opportunities|Business ideas)\s*</b>", text, re.I):
        fail(errors, f"{week}: {label} teaser contains prohibited business ideas section")

def verify_week(week: str, errors: list[str]) -> None:
    ru_path = ROOT / "weekly" / f"{week}.md"
    en_path = ROOT / "en" / "weekly" / f"{week}.md"
    ru_t_path = ROOT / "_telegram" / "weekly" / f"{week}.txt"
    en_t_path = ROOT / "_telegram" / "en" / "weekly" / f"{week}.txt"

    for path in (ru_path, en_path, ru_t_path, en_t_path):
        if not path.exists():
            fail(errors, f"{week}: missing bundle artifact {path.relative_to(ROOT)}")
    if any(not p.exists() for p in (ru_path, en_path, ru_t_path, en_t_path)):
        return

    ru = ru_path.read_text(encoding="utf-8")
    en = en_path.read_text(encoding="utf-8")
    ru_t = ru_t_path.read_text(encoding="utf-8").strip()
    en_t = en_t_path.read_text(encoding="utf-8").strip()

    if week >= NO_BUSINESS_FROM:
        try:
            report_date = date.fromisocalendar(int(week[:4]), int(week[-2:]), 4).isoformat()
        except ValueError:
            fail(errors, f"{week}: invalid ISO week")
            return
        if front_matter_value(ru, "report_date") != report_date or front_matter_value(en, "report_date") != report_date:
            fail(errors, f"{week}: RU/EN report_date must match ISO Thursday")

    expected_ru_permalink = f"/weekly/{week}/"
    expected_en_permalink = f"/en/weekly/{week}/"
    if front_matter_value(ru, "report_type") != "weekly":
        fail(errors, f"{week}: RU report_type must be weekly")
    if front_matter_value(en, "report_type") != "weekly_en":
        fail(errors, f"{week}: EN report_type must be weekly_en")
    if front_matter_value(en, "lang") != "en":
        fail(errors, f"{week}: EN lang must be en")
    if front_matter_value(ru, "permalink") != expected_ru_permalink:
        fail(errors, f"{week}: RU permalink must be {expected_ru_permalink}")
    if front_matter_value(en, "permalink") != expected_en_permalink:
        fail(errors, f"{week}: EN permalink must be {expected_en_permalink}")
    if front_matter_value(en, "translation_url") != expected_ru_permalink:
        fail(errors, f"{week}: EN translation_url must point to RU Weekly")

    for label, text in (("RU", ru), ("EN", en)):
        sections = section_blocks(text)
        factual_sections = 0
        factual_blocks = 0
        monetization_blocks = 0
        monetization_sections = 0
        conclusions_body = ""
        for title, section_id, body in sections:
            count = len(h3_blocks(body))
            if section_id == "monetization" or title.casefold() in {"возможности для бизнеса", "идеи для бизнеса", "business opportunities", "business ideas"}:
                monetization_sections += 1
                monetization_blocks += count
            elif section_id == "conclusions":
                conclusions_body = body
            elif section_id:
                if count:
                    factual_sections += 1
                    factual_blocks += count

        if factual_sections < MIN_FACTUAL_SECTIONS:
            fail(errors, f"{week}: {label} Weekly has {factual_sections} factual sections; expected at least {MIN_FACTUAL_SECTIONS}")
        if factual_blocks < MIN_FACTUAL_BLOCKS:
            fail(errors, f"{week}: {label} Weekly has {factual_blocks} factual story blocks; expected at least {MIN_FACTUAL_BLOCKS}")
        if week < NO_BUSINESS_FROM and monetization_blocks < MIN_MONETIZATION_BLOCKS:
            fail(errors, f"{week}: {label} Weekly has {monetization_blocks} business opportunities; expected at least {MIN_MONETIZATION_BLOCKS}")

        if week >= NO_BUSINESS_FROM and (monetization_sections or 'href="#monetization"' in text):
            fail(errors, f"{week}: {label} Weekly contains prohibited business ideas section or navigation")

        conclusion_count = len(re.findall(r"(?m)^\s*(?:\d+\.|-)\s+\S", conclusions_body))
        if conclusion_count < MIN_CONCLUSIONS:
            fail(errors, f"{week}: {label} Weekly has {conclusion_count} conclusions; expected at least {MIN_CONCLUSIONS}")

        for title, block in h3_blocks(text):
            if '<div class="score">' not in block:
                fail(errors, f"{week}: {label} block '{title}' missing score card")
            pills = len(re.findall(r'<span class="pill(?:\s+[^"]*)?">', block))
            if pills != 3:
                fail(errors, f"{week}: {label} block '{title}' has {pills} score pills; expected 3")
            if visible_text_len(block.split('<div class="score">', 1)[0]) < MIN_BLOCK_CHARS:
                fail(errors, f"{week}: {label} block '{title}' is suspiciously thin")
            if not re.search(r"(?m)^(?:Источник|Источники|Source|Sources):\s+.+", block):
                fail(errors, f"{week}: {label} block '{title}' missing source line")

    if len(h3_blocks(ru)) != len(h3_blocks(en)):
        fail(errors, f"{week}: RU/EN Weekly story counts differ ({len(h3_blocks(ru))} vs {len(h3_blocks(en))})")

    ru_url = f"https://news.carni.ltd/weekly/{week}/"
    en_url = f"https://news.carni.ltd/en/weekly/{week}/"
    if ru_url not in ru_t:
        fail(errors, f"{week}: RU teaser missing exact Weekly URL")
    if en_url not in en_t:
        fail(errors, f"{week}: EN teaser missing exact Weekly URL")
    if enabled(week):
        verify_weekly_parity(week,"RU",ru,ru_t,errors)
        verify_weekly_parity(week,"EN",en,en_t,errors)
        if week>=EMOJI_FROM and emoji_prefixes(ru_t)!=emoji_prefixes(en_t):
            fail(errors,f"{week}: RU/EN Weekly conclusion emojis differ")
    elif week >= "2026-W44":
        verify_weekly_teaser(week, "RU", ru_t, errors)
        verify_weekly_teaser(week, "EN", en_t, errors)
    elif len(ru_t) < 300 or len(en_t) < 300:
        fail(errors, f"{week}: Weekly teaser is suspiciously short")

def main() -> int:
    errors: list[str] = []
    weeks = sorted(
        p.stem for p in (ROOT / "weekly").glob("20??-W*.md")
        if re.fullmatch(r"20\d{2}-W\d{2}", p.stem) and p.stem >= START_WEEK
    )
    if not weeks:
        fail(errors, f"No Weekly files found from {START_WEEK}")

    for week in weeks:
        verify_week(week, errors)

    if errors:
        print("WEEKLY COMPLETENESS: FAIL")
        for error in errors:
            print(f"- {error}")
        return 1

    print("WEEKLY COMPLETENESS: PASS")
    print("Verified:", ", ".join(weeks))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
