import unittest

from verify_daily_completeness import verify_site_telegram_parity


def sample(label):
    ru = label == "RU"
    marker = "Главный вывод:" if ru else "Key takeaway:"
    title = "Итоги дня" if ru else "Conclusions"
    header = "Итоги дня за 27 декабря 2026" if ru else "AI daily — December 27, 2026"
    footer = "Полный разбор:" if ru else "Full analysis:"
    url = "https://news.carni.ltd/" + ("" if ru else "en/") + "daily/2026-12-27/"
    stories = [f"Story {n}: a concrete verified event and its consequences." for n in range(1, 7)]
    emoji = ["⚡", "🔐", "💸", "🇹🇷", "📊", "🏠"]
    takeaway = "A conclusion supported by all six events."
    site = (f'<div id="conclusions" class="conclusions" markdown="1">\n## {title}\n'
            + "\n".join(f"{n}. {story}" for n, story in enumerate(stories, 1))
            + f"\n\n{marker} {takeaway}\n</div>")
    telegram = (header + "\n\n"
                + "\n\n".join(f"{icon} {story}" for icon, story in zip(emoji, stories))
                + f"\n\n{marker} {takeaway}\n\n{footer} {url}\n")
    return site, telegram


class SiteTelegramParityTests(unittest.TestCase):
    def test_exact_six_and_main_takeaway_match_in_both_languages(self):
        for label in ("RU", "EN"):
            with self.subTest(label=label):
                errors = []
                verify_site_telegram_parity("2026-12-27", label, *sample(label), errors)
                self.assertEqual(errors, [])

    def test_changed_order_or_main_takeaway_is_rejected(self):
        for label in ("RU", "EN"):
            site, telegram = sample(label)
            for changed in (site.replace("1. Story 1", "1. Story 2"),
                            site.replace("supported by all six", "unrelated to all six")):
                with self.subTest(label=label, changed=changed):
                    errors = []
                    verify_site_telegram_parity("2026-12-27", label, changed, telegram, errors)
                    self.assertTrue(errors)


    def test_extra_text_and_missing_takeaway_are_rejected(self):
        for label in ("RU", "EN"):
            site, telegram = sample(label)
            for changed_site, changed_telegram in (
                (site.replace("\n</div>", "\n7. Extra conclusion\n</div>"), telegram),
                (site.replace("Story 1", "Story  1"), telegram),
                (site, "\n\n".join(p for p in telegram.strip().split("\n\n") if not p.startswith(("Главный вывод:", "Key takeaway:"))))
            ):
                errors = []
                verify_site_telegram_parity("2026-12-27", label, changed_site, changed_telegram, errors)
                self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
