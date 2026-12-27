from __future__ import annotations

from datetime import date as Date, timedelta
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
START_DATE = "2026-09-24"
STRICT_RADAR_START_DATE = "2026-09-27"
FULL_RUBRIC_START_DATE = "2026-09-28"
STORY_DEPTH_START_DATE = "2026-10-01"
RU_LANGUAGE_GUARD_START_DATE = "2026-10-01"
TELEGRAM_EDITORIAL_GUARD_START_DATE = "2026-10-03"
SITE_TELEGRAM_PARITY_START_DATE = "2026-12-27"

CANONICAL_NEWS_SECTIONS = ("fundamental", "risk", "applied", "stack", "finance", "finance-tools")
CANONICAL_SECTION_IDS = set(CANONICAL_NEWS_SECTIONS) | {"monetization", "conclusions"}
LEGACY_2026_09_27_MIN_NEWS_BLOCKS = 4
LEGACY_2026_09_27_MIN_NEWS_SECTIONS = 3

REQUIRED_RU_FRONT_MATTER = (
    "layout:",
    "report_type:",
    "report_date:",
    "report_date_display:",
    "card_title:",
    "summary:",
    "title:",
    "description:",
    "permalink:",
)

REQUIRED_EN_FRONT_MATTER = REQUIRED_RU_FRONT_MATTER + (
    "lang:",
    "translation_url:",
)

MIN_BLOCK_CHARS = 280
MIN_FACTUAL_DEPTH_CHARS = 700
MIN_FACTUAL_PROSE_PARAGRAPHS = 3
MIN_MONETIZATION_DEPTH_CHARS = 650
MIN_MONETIZATION_PROSE_PARAGRAPHS = 3

def h3_blocks(text: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"(?m)^###\s+(.+?)\s*$", text))
    blocks: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        blocks.append((match.group(1).strip(), text[match.end():end].strip()))
    return blocks

def h3_count(text: str) -> int:
    return len(h3_blocks(text))


def section_blocks(text: str) -> list[tuple[str, str, str]]:
    matches = list(re.finditer(r"(?m)^##\s+(.+?)(?:\s+\{#([a-z0-9-]+)\})?\s*$", text))
    sections: list[tuple[str, str, str]] = []
    for index, match in enumerate(matches):
        title = match.group(1).strip()
        section_id = (match.group(2) or ("conclusions" if title in {"Итоги дня", "Day in review"} else "")).strip()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append((title, section_id, text[match.end():end].strip()))
    return sections


def strict_news_coverage(text: str) -> tuple[int, set[str], set[str]]:
    news_blocks = 0
    news_sections: set[str] = set()
    unknown_sections: set[str] = set()
    for title, section_id, body in section_blocks(text):
        if section_id and section_id not in CANONICAL_SECTION_IDS:
            unknown_sections.add(section_id)
        if section_id in CANONICAL_NEWS_SECTIONS:
            count = h3_count(body)
            if count:
                news_sections.add(section_id)
                news_blocks += count
    return news_blocks, news_sections, unknown_sections


def section_h3_count(text: str, target_section_id: str) -> int:
    for _title, section_id, body in section_blocks(text):
        if section_id == target_section_id:
            return h3_count(body)
    return 0


def factual_headlines(text: str) -> set[str]:
    headlines: set[str] = set()
    for _title, section_id, body in section_blocks(text):
        if section_id not in CANONICAL_NEWS_SECTIONS:
            continue
        for title, _block in h3_blocks(body):
            normalized = re.sub(r"[^0-9a-zа-яё]+", " ", title.casefold(), flags=re.I).strip()
            if normalized:
                headlines.add(normalized)
    return headlines


def factual_source_urls(text: str) -> set[str]:
    urls: set[str] = set()
    for _title, section_id, body in section_blocks(text):
        if section_id not in CANONICAL_NEWS_SECTIONS:
            continue
        for _story_title, block in h3_blocks(body):
            for url in re.findall(r"https?://[^\s\)\]>]+", block):
                urls.add(url.rstrip(".,;:"))
    return urls


def report_nav_targets(text: str) -> set[str]:
    match = re.search(r'<div class="report-nav">(.*?)</div>', text, flags=re.S)
    if not match:
        return set()
    return set(re.findall(r'href="#([a-z0-9-]+)"', match.group(1)))

def conclusions_numbered(text: str) -> bool:
    match = re.search(r'<div id="conclusions"[^>]*>(.*?)</div>', text, flags=re.S)
    if not match:
        return False
    numbered = re.findall(r"(?m)^\s*\d+\.\s+\S", match.group(1))
    return len(numbered) >= 2


def verify_site_telegram_parity(date: str, label: str, site: str, telegram: str, errors: list[str]) -> None:
    block = re.search(r'<div id="conclusions"[^>]*>(.*?)</div>', site, flags=re.S)
    marker = "Главный вывод:" if label == "RU" else "Key takeaway:"
    if not block or f"\n{marker}" not in telegram:
        fail(errors, f"{date}: {label} site/Telegram conclusions missing")
        return
    site_items = re.findall(r"(?m)^\s*([1-6])\.\s+([^\n]+)$", block.group(1))
    telegram_body = telegram.split(f"\n{marker}", 1)[0].split("\n", 1)[-1].strip()
    telegram_items = [p.strip() for p in re.split(r"\n\s*\n", telegram_body) if p.strip()]
    if len(site_items) != 6 or [int(n) for n, _ in site_items] != list(range(1, 7)) or len(telegram_items) != 6:
        fail(errors, f"{date}: {label} site/Telegram must contain the same six ordered conclusions")
        return
    for n, ((_, site_item), paragraph) in enumerate(zip(site_items, telegram_items), 1):
        # The emoji is the first whitespace-delimited grapheme; the assembler
        # requires a space after it before copying the prose to the site.
        parts = paragraph.split(maxsplit=1)
        if len(parts) != 2 or " ".join(site_item.split()) != " ".join(parts[1].split()):
            fail(errors, f"{date}: {label} site/Telegram conclusion {n} differs")
    site_takeaway = re.search(rf"(?m)^({re.escape(marker)})\s+([^\n]+)$", block.group(1))
    telegram_takeaway = re.search(rf"(?m)^({re.escape(marker)})\s+([^\n]+)$", telegram)
    if not site_takeaway or not telegram_takeaway or \
       " ".join(site_takeaway.group(2).split()) != " ".join(telegram_takeaway.group(2).split()):
        fail(errors, f"{date}: {label} site/Telegram main takeaway differs")


def visible_text_len(block: str) -> int:
    cleaned = re.sub(r"<[^>]+>", " ", block)
    cleaned = re.sub(r"\[[^\]]+\]\([^\)]+\)", " ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return len(cleaned)

def factual_prose_paragraphs(block: str) -> list[str]:
    analysis = block.split('<div class="score">', 1)[0].strip()
    paragraphs: list[str] = []
    for raw in re.split(r"\n\s*\n", analysis):
        paragraph = raw.strip()
        if not paragraph:
            continue
        if paragraph.startswith(("<", "Источник:", "Источники:", "Source:", "Sources:")):
            continue
        paragraphs.append(paragraph)
    return paragraphs


def verify_story_depth(date: str, label: str, text: str, errors: list[str]) -> None:
    if date < STORY_DEPTH_START_DATE:
        return
    for _section_title, section_id, body in section_blocks(text):
        if section_id in CANONICAL_NEWS_SECTIONS:
            min_paragraphs = MIN_FACTUAL_PROSE_PARAGRAPHS
            min_chars = MIN_FACTUAL_DEPTH_CHARS
            kind = "factual"
        elif section_id == "monetization":
            min_paragraphs = MIN_MONETIZATION_PROSE_PARAGRAPHS
            min_chars = MIN_MONETIZATION_DEPTH_CHARS
            kind = "monetization"
        else:
            continue

        for title, block in h3_blocks(body):
            paragraphs = factual_prose_paragraphs(block)
            analysis = block.split('<div class="score">', 1)[0].strip()
            if len(paragraphs) < min_paragraphs:
                fail(
                    errors,
                    f"{date}: {label} {kind} block '{title}' has only "
                    f"{len(paragraphs)} prose paragraphs; expected at least "
                    f"{min_paragraphs} for site-depth coverage",
                )
            if visible_text_len(analysis) < min_chars:
                fail(
                    errors,
                    f"{date}: {label} {kind} block '{title}' is too thin for "
                    f"site-depth coverage ({visible_text_len(analysis)} visible chars < "
                    f"{min_chars})",
                )


RU_AVOIDABLE_ENGLISH_PATTERNS = (
    (r"\bpermissions?\b", "права доступа"),
    (r"\btool calls?\b", "вызов инструмента"),
    (r"\baudit log\b", "журнал аудита"),
    (r"\bpolicy enforcement\b", "контроль/применение правил доступа"),
    (r"\bcoding agents?\b", "агенты для программирования"),
    (r"\binfra agents?\b", "инфраструктурные агенты"),
    (r"\bfinancial assistants?\b", "финансовые помощники"),
    (r"\bmodel-agnostic\b", "независимый от конкретной модели"),
    (r"\btool layer\b", "слой инструментов"),
    (r"\bsandboxed\b", "изолирован в песочнице"),
    (r"\bread-only-first\b", "сначала только чтение"),
    (r"\bhuman approval\b", "подтверждение человеком"),
    (r"\bsecret redaction\b", "сокрытие секретов"),
    (r"\bspend/rate limits\b", "лимиты расходов и частоты вызовов"),
    (r"\bincident replay\b", "восстановление хода инцидента"),
    (r"\bcontrolled availability\b", "ограниченный доступ"),
    (r"\bconsumption-model\b", "оплата по потреблению"),
    (r"\bcustomer support\b", "поддержка клиентов"),
    (r"\bend-to-end\b", "сквозной"),
    (r"\brealtime\b", "в реальном времени"),
)


def is_official_ossi_coding_agent(prose: str, match: re.Match[str]) -> bool:
    """Allow the M42 Ossi agent's official name, not generic English."""
    if match.group(0) != "Coding Agent":
        return False
    # M42's 21 Oct 2026 announcement names its component Coding Agent
    # alongside Clinical Q&A Agent. Generic English still fails validation.
    # Source: mediaoffice.abudhabi/en/health/m42-launches-ossi-an-ai-platform-transforming-clinician-patient-connections/
    nearby = prose[max(0, match.start() - 1800):match.end() + 1000]
    return all(re.search(pattern, nearby, flags=re.I) for pattern in (
        r"\bM42\b",
        r"\bOssi\b",
        r"\bClinical Q&A Agent\b",
    ))


def verify_ru_readability(date: str, text: str, errors: list[str]) -> None:
    if date < RU_LANGUAGE_GUARD_START_DATE:
        return

    prose = re.sub(r"https?://\S+", " ", text)
    prose = re.sub(r"(?m)^(?:Источник|Источники):.*$", " ", prose)
    prose = re.sub(r"`[^`]+`", " ", prose)

    for pattern, russian_hint in RU_AVOIDABLE_ENGLISH_PATTERNS:
        for match in re.finditer(pattern, prose, flags=re.I):
            if pattern == r"\bcoding agents?\b" and is_official_ossi_coding_agent(prose, match):
                continue
            fail(
                errors,
                f"{date}: RU Daily contains avoidable English '{match.group(0)}'; "
                f"use natural Russian such as '{russian_hint}' unless it is an exact official identifier",
            )
            break


def verify_content_blocks(date: str, label: str, text: str, errors: list[str]) -> None:
    for title, block in h3_blocks(text):
        if '<div class="score">' not in block:
            fail(errors, f"{date}: {label} block '{title}' missing score card")
        pill_count = len(re.findall(r'<span class="pill(?:\s+[^"]*)?">', block))
        if pill_count != 3:
            fail(errors, f"{date}: {label} block '{title}' has {pill_count} score pills, expected 3")
        if "http://" not in block and "https://" not in block:
            fail(errors, f"{date}: {label} block '{title}' missing direct source URL")
        if visible_text_len(block) < MIN_BLOCK_CHARS:
            fail(
                errors,
                f"{date}: {label} block '{title}' is suspiciously thin "
                f"({visible_text_len(block)} visible chars < {MIN_BLOCK_CHARS})",
            )

def telegram_story_count(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(("Итоги дня", "Главный вывод", "Полный разбор")):
            continue
        first = line[0]
        if unicodedata.category(first) in {"So", "Sk"}:
            count += 1
    return count

def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def front_matter_value(text: str, key: str) -> str | None:
    match = re.search(rf"(?m)^{re.escape(key)}:\s*(.+?)\s*$", text)
    return match.group(1).strip().strip('"').strip("'") if match else None


def verify_language_metadata(errors: list[str]) -> None:
    checks = (
        (ROOT / "daily", "daily", None, "RU Daily"),
        (ROOT / "en" / "daily", "daily_en", "en", "EN Daily"),
        (ROOT / "weekly", "weekly", None, "RU Weekly"),
        (ROOT / "en" / "weekly", "weekly_en", "en", "EN Weekly"),
    )
    for folder, expected_type, expected_lang, label in checks:
        for path in sorted(folder.glob("*.md")):
            if path.name == "index.md":
                continue
            text = path.read_text(encoding="utf-8")
            report_type = front_matter_value(text, "report_type")
            lang = front_matter_value(text, "lang")
            if report_type != expected_type:
                fail(errors, f"{path.relative_to(ROOT)}: {label} report_type={report_type!r}, expected {expected_type!r}")
            if expected_lang is not None and lang != expected_lang:
                fail(errors, f"{path.relative_to(ROOT)}: {label} lang={lang!r}, expected {expected_lang!r}")
            if expected_lang is None and lang == "en":
                fail(errors, f"{path.relative_to(ROOT)}: {label} must not be tagged lang=en")


def verify_date(date: str, errors: list[str]) -> None:
    ru_path = ROOT / "daily" / f"{date}.md"
    en_path = ROOT / "en" / "daily" / f"{date}.md"
    tg_path = ROOT / "_telegram" / "daily" / f"{date}.txt"
    tg_en_path = ROOT / "_telegram" / "en" / "daily" / f"{date}.txt"

    if not ru_path.exists():
        fail(errors, f"{date}: missing RU Daily")
        return
    if not en_path.exists():
        fail(errors, f"{date}: missing EN Daily")
        return
    if not tg_path.exists():
        fail(errors, f"{date}: missing RU Telegram teaser")
    if not tg_en_path.exists():
        fail(errors, f"{date}: missing EN Telegram teaser")

    ru = ru_path.read_text(encoding="utf-8")
    en = en_path.read_text(encoding="utf-8")

    for marker in REQUIRED_RU_FRONT_MATTER:
        if marker not in ru:
            fail(errors, f"{date}: RU Daily missing front-matter field {marker}")
    for marker in REQUIRED_EN_FRONT_MATTER:
        if marker not in en:
            fail(errors, f"{date}: EN Daily missing front-matter field {marker}")

    for label, text in (("RU", ru), ("EN", en)):
        if '<div class="report-nav">' not in text:
            fail(errors, f"{date}: {label} Daily missing report navigation")
        if 'id="conclusions"' not in text:
            fail(errors, f"{date}: {label} Daily missing conclusions block")
        if h3_count(text) < 3:
            fail(errors, f"{date}: {label} Daily has only {h3_count(text)} story/opportunity blocks")
        verify_content_blocks(date, label, text, errors)
        verify_story_depth(date, label, text, errors)

    verify_ru_readability(date, ru, errors)

    ru_h3 = h3_count(ru)
    en_h3 = h3_count(en)
    if ru_h3 != en_h3:
        fail(errors, f"{date}: RU/EN block count mismatch ({ru_h3} vs {en_h3})")

    if date >= STRICT_RADAR_START_DATE:
        for label, text in (("RU", ru), ("EN", en)):
            news_blocks, news_sections, unknown_sections = strict_news_coverage(text)
            if unknown_sections:
                fail(errors, f"{date}: {label} Daily uses non-canonical section ids: {', '.join(sorted(unknown_sections))}")

            if date >= FULL_RUBRIC_START_DATE:
                missing_sections = [section for section in CANONICAL_NEWS_SECTIONS if section not in news_sections]
                if missing_sections:
                    fail(errors, f"{date}: {label} Daily is missing mandatory factual rubrics: {', '.join(missing_sections)}")
                if news_blocks < len(CANONICAL_NEWS_SECTIONS):
                    fail(errors, f"{date}: {label} Daily has only {news_blocks} factual news blocks; expected at least one story in each of {len(CANONICAL_NEWS_SECTIONS)} factual rubrics")
                if section_h3_count(text, "monetization") < 1:
                    fail(errors, f"{date}: {label} Daily is missing mandatory business-opportunity analysis")
                required_nav = set(CANONICAL_NEWS_SECTIONS) | {"monetization", "conclusions"}
                missing_nav = sorted(required_nav - report_nav_targets(text))
                if missing_nav:
                    fail(errors, f"{date}: {label} Daily report-nav is missing mandatory anchors: {', '.join(missing_nav)}")
            else:
                if news_blocks < LEGACY_2026_09_27_MIN_NEWS_BLOCKS:
                    fail(errors, f"{date}: {label} Daily has only {news_blocks} factual news blocks; expected at least {LEGACY_2026_09_27_MIN_NEWS_BLOCKS}")
                if len(news_sections) < LEGACY_2026_09_27_MIN_NEWS_SECTIONS:
                    fail(errors, f"{date}: {label} Daily covers only {len(news_sections)} factual rubrics; expected at least {LEGACY_2026_09_27_MIN_NEWS_SECTIONS}")

            if not conclusions_numbered(text):
                fail(errors, f"{date}: {label} Daily conclusions must contain at least 2 numbered takeaways")

        if date >= FULL_RUBRIC_START_DATE:
            current_headlines = factual_headlines(ru)
            current_urls = factual_source_urls(ru)
            for days_back in range(1, 8):
                previous_date = str(Date.fromisoformat(date) - timedelta(days=days_back))
                previous_ru_path = ROOT / "daily" / f"{previous_date}.md"
                if not previous_ru_path.exists():
                    continue
                previous_ru = previous_ru_path.read_text(encoding="utf-8")

                duplicate_headlines = current_headlines & factual_headlines(previous_ru)
                if duplicate_headlines:
                    fail(
                        errors,
                        f"{date}: RU Daily repeats factual headline(s) from {previous_date}: "
                        f"{', '.join(sorted(duplicate_headlines))}",
                    )

                duplicate_urls = current_urls & factual_source_urls(previous_ru)
                if duplicate_urls:
                    fail(
                        errors,
                        f"{date}: RU Daily reuses factual source URL(s) from {previous_date}: "
                        f"{', '.join(sorted(duplicate_urls))}",
                    )

    if date >= TELEGRAM_EDITORIAL_GUARD_START_DATE and tg_path.exists() and tg_en_path.exists():
        actual_ru_teaser = tg_path.read_text(encoding="utf-8")
        actual_en_teaser = tg_en_path.read_text(encoding="utf-8")

        def verify_reader_teaser(label: str, teaser: str, header: str, takeaway_marker: str, full_marker: str, expected_url: str) -> None:
            stripped = teaser.strip()
            # New Daily Telegram format is prospective from the first unpublished
            # issue; all archived dates retain their previous editorial rules.
            if date >= "2026-11-06":
                def size(value: str) -> int:
                    return len(value.encode("utf-16-le")) // 2

                blocks = re.split(r"\n\s*\n", stripped)
                if not 750 <= size(stripped) <= 3500:
                    fail(errors, f"{date}: {label} Telegram teaser outside 750–3500 characters")
                if (not blocks or blocks[0] != header or not stripped.startswith(header + "\n")
                        or blocks[-1] != full_marker + " " + expected_url):
                    fail(errors, f"{date}: {label} Telegram teaser has wrong header or footer")
                if len(re.findall(r"https?://[^\s]+", stripped, re.I)) != 1:
                    fail(errors, f"{date}: {label} Telegram teaser must have exactly one URL")
                if re.search(r"[<>\x00\r]|\*\*|\[[^\n]*\]\(|^\s*#{1,6}\s", stripped, re.M):
                    fail(errors, f"{date}: {label} Telegram teaser must be plain text")
                forbidden = ("неполного выпуска", "шесть сигналов вместо", "6/6", "missingrubrics", "watchdog",
                             "staging", "recovery", "research_pending", "pipeline")
                # From the 18 November editorial issue, natural English news terminology is allowed.
                # Only explicit internal markers/context are rejected; RU retains its original rules.
                internal_process = re.search(r"missingrubrics|research_pending|editorial_(?:reserve|result|assembly)|wrapup_replay|editorial-telegram-format-v2|(?:carni2|our editorial|our daily editorial|this editorial)\s+(?:pipeline|recovery(?: gate)?|staging|watchdog|process|workflow)|(?:six|6)\s+(?:signals|rubrics)\s+instead|6/6\s+(?:rubrics|editorial checks)|(?:our|the)\s+editorial\s+(?:checks|selection process)", stripped, re.I)
                if (date >= "2026-11-18" and internal_process) or (
                        not (label == "EN" and date >= "2026-11-18")
                        and any(term in stripped.casefold() for term in forbidden)):
                    fail(errors, f"{date}: {label} Telegram teaser leaks internal process language")
                stories = blocks[1:-1]
                if len(stories) == 7:
                    tail = stories.pop()
                    if (not tail.startswith(takeaway_marker + " ") or not tail[len(takeaway_marker):].strip()
                            or "\n" in tail):
                        fail(errors, f"{date}: {label} Telegram optional takeaway has wrong format")
                if len(stories) != 6:
                    fail(errors, f"{date}: {label} Telegram must contain exactly six news paragraphs")
                for idx, paragraph in enumerate(stories, 1):
                    first = ord(paragraph[0]) if paragraph else 0
                    # Extra Unicode Emoji_Presentation ranges used by the local Wrapup
                    # validator. Keep the separate, date-scoped two-indicator flag rule.
                    extra_emoji_presentation = (
                        0x231A <= first <= 0x231B
                        or 0x23E9 <= first <= 0x23EC
                        or first == 0x23F0
                        or first == 0x23F3
                        or 0x25FD <= first <= 0x25FE
                        or 0x2B1B <= first <= 0x2B1C
                        or first == 0x2B50
                        or first == 0x2B55
                        or first == 0x1F004
                        or first == 0x1F0CF
                        or first == 0x1F18E
                        or 0x1F191 <= first <= 0x1F19A
                        or first == 0x1F201
                        or first == 0x1F21A
                        or first == 0x1F22F
                        or 0x1F232 <= first <= 0x1F236
                        or 0x1F238 <= first <= 0x1F23A
                        or 0x1F250 <= first <= 0x1F251
                    )
                    if (not paragraph or paragraph != paragraph.strip() or not 70 <= size(paragraph) <= 520
                            or "\n" in paragraph or paragraph.count(";") > 2
                            or not (0x1F300 <= first <= 0x1FAFF or 0x2600 <= first <= 0x27BF
                                    or extra_emoji_presentation
                                    or (date >= "2026-12-13" and len(paragraph) >= 2
                                        and 0x1F1E6 <= first <= 0x1F1FF
                                        and 0x1F1E6 <= ord(paragraph[1]) <= 0x1F1FF))
                            or re.search(r"Главный вывод:|Key takeaway:|Полный разбор:|Full analysis:|Где есть потенциал для продукта:|Where there.s product potential:", paragraph, re.I)):
                        fail(errors, f"{date}: {label} Telegram story paragraph {idx} violates format")
                return
            if not stripped.startswith(header):
                fail(errors, f"{date}: {label} Telegram teaser has wrong header")

            if takeaway_marker not in stripped:
                fail(errors, f"{date}: {label} Telegram teaser missing {takeaway_marker}")
            if full_marker not in stripped:
                fail(errors, f"{date}: {label} Telegram teaser missing {full_marker}")
            if expected_url not in stripped:
                fail(errors, f"{date}: {label} Telegram teaser missing exact Daily URL")

            if len(stripped) > 3500:
                fail(errors, f"{date}: {label} Telegram teaser is too long ({len(stripped)} chars > 3500)")

            lowered = stripped.casefold()
            forbidden = (
                "неполного выпуска",
                "шесть сигналов вместо",
                "6/6",
                "missingrubrics",
                "watchdog",
                "staging",
                "recovery",
                "research_pending",
                "pipeline",
            )
            bad = [term for term in forbidden if term in lowered]
            if bad:
                fail(errors, f"{date}: {label} Telegram teaser leaks internal process language: {', '.join(bad)}")

            if takeaway_marker in stripped:
                before_takeaway = stripped.split(takeaway_marker, 1)[0]
                body = before_takeaway[len(header):].strip()
                story_paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
                if len(story_paragraphs) != 6:
                    fail(errors, f"{date}: {label} Telegram teaser has {len(story_paragraphs)} story paragraphs; expected exactly 6")
                for idx, paragraph in enumerate(story_paragraphs, start=1):
                    if len(paragraph) < 70:
                        fail(errors, f"{date}: {label} Telegram story paragraph {idx} is too short ({len(paragraph)} chars)")
                    if len(paragraph) > 520:
                        fail(errors, f"{date}: {label} Telegram story paragraph {idx} is too long ({len(paragraph)} chars)")
                    if paragraph.count(";") >= 3:
                        fail(errors, f"{date}: {label} Telegram story paragraph {idx} looks like a semicolon dump")

        verify_reader_teaser(
            "RU",
            actual_ru_teaser,
            f"Итоги дня за {front_matter_value(ru, 'report_date_display')}",
            "Главный вывод:",
            "Полный разбор:",
            f"https://news.carni.ltd/daily/{date}/",
        )
        verify_reader_teaser(
            "EN",
            actual_en_teaser,
            f"AI daily — {front_matter_value(en, 'report_date_display')}",
            "Key takeaway:",
            "Full analysis:",
            f"https://news.carni.ltd/en/daily/{date}/",
        )
        if date >= SITE_TELEGRAM_PARITY_START_DATE:
            verify_site_telegram_parity(date, "RU", ru, actual_ru_teaser, errors)
            verify_site_telegram_parity(date, "EN", en, actual_en_teaser, errors)

    teaser_count = telegram_story_count(tg_path)
    if teaser_count and ru_h3 < teaser_count:
        fail(
            errors,
            f"{date}: Daily has {ru_h3} blocks but Telegram teaser contains {teaser_count} news items",
        )

def main() -> int:
    errors: list[str] = []
    verify_language_metadata(errors)
    dates = sorted(
        p.stem
        for p in (ROOT / "daily").glob("20??-??-??.md")
        if p.stem >= START_DATE
    )
    if not dates:
        print("No Daily reports found in guarded range")
        return 1

    for date in dates:
        verify_date(date, errors)

    if errors:
        print("Daily completeness verification FAILED:")
        for error in errors:
            print(f" - {error}")
        return 1

    print(f"Daily completeness verification passed for {len(dates)} report(s): {', '.join(dates)}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
