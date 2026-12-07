import unittest

from cv_profile.masking import mask_personal_data


class TestMaskPersonalData(unittest.TestCase):
    def test_email_addresses_are_replaced(self):
        masked = mask_personal_data("Contact: ada.lovelace+jobs@example.co.uk or ada@example.com")
        self.assertEqual(masked.text, "Contact: [EMAIL] or [EMAIL]")
        self.assertEqual(masked.summary.emails, 2)

    def test_phone_numbers_in_common_formats_are_replaced(self):
        for phone_number in ("+49 170 1234567", "0170 1234567", "030/1234567", "+49 (0) 30 1234 5678"):
            with self.subTest(phone_number=phone_number):
                masked = mask_personal_data(f"Phone: {phone_number}")
                self.assertEqual(masked.text, "Phone: [PHONE]")
                self.assertEqual(masked.summary.phone_numbers, 1)

    def test_links_are_replaced_and_a_link_with_an_email_counts_once(self):
        masked = mask_personal_data(
            "https://github.com/ada www.example.com/me linkedin.com/in/ada https://example.com/?mail=a@b.de"
        )
        self.assertEqual(masked.text, "[LINK] [LINK] [LINK] [LINK]")
        self.assertEqual((masked.summary.links, masked.summary.emails), (4, 0))

    def test_date_ranges_are_kept_because_they_show_the_work_experience(self):
        text = "01/2019 - 12/2021 Developer\n2019 - 2021 Student\n06.2022 - 03.2024 Intern"
        masked = mask_personal_data(text)
        self.assertEqual(masked.text, text)
        self.assertEqual(masked.summary.phone_numbers, 0)

    def test_technology_names_and_numbers_are_kept(self):
        text = "Python 3.12, C++, node.js, .NET 8, Postgres 16, 10115 Berlin"
        self.assertEqual(mask_personal_data(text).text, text)

    def test_the_summary_counts_every_kind(self):
        masked = mask_personal_data("a@b.de +49 170 1234567 https://github.com/a")
        self.assertEqual(
            (masked.summary.emails, masked.summary.phone_numbers, masked.summary.links), (1, 1, 1),
        )


if __name__ == "__main__":
    unittest.main()

