import unittest

from branding_gap.models import Business
from branding_gap.scoring import classify_website, rank_businesses, score_business


def business(**overrides) -> Business:
    defaults = dict(
        name="Barbearia Teste",
        segment="barbearia",
        source="google",
        phone="+55 11 99999-0000",
        website="",
        rating=4.9,
        review_count=600,
        business_status="OPERATIONAL",
        has_opening_hours=True,
        photo_count=3,
    )
    defaults.update(overrides)
    return Business(**defaults)


class ClassifyWebsiteTest(unittest.TestCase):
    def test_none(self):
        self.assertEqual(classify_website(""), "nenhum")
        self.assertEqual(classify_website("   "), "nenhum")

    def test_instagram_with_and_without_scheme(self):
        self.assertEqual(classify_website("https://instagram.com/foo"), "instagram")
        self.assertEqual(classify_website("instagram.com/foo"), "instagram")
        self.assertEqual(classify_website("www.instagram.com/foo"), "instagram")

    def test_linktree_and_whatsapp(self):
        self.assertEqual(classify_website("https://linktr.ee/foo"), "linktree")
        self.assertEqual(classify_website("https://wa.me/5511999990000"), "whatsapp")
        self.assertEqual(classify_website("https://api.whatsapp.com/send?phone=1"), "whatsapp")

    def test_own_site_and_other(self):
        self.assertEqual(classify_website("https://www.minhaempresa.com.br"), "site próprio")
        self.assertEqual(classify_website("https://facebook.com/minhaempresa"), "outro")
        self.assertEqual(classify_website("não é url"), "outro")


class ScoreTest(unittest.TestCase):
    def test_ideal_lead_scores_high(self):
        lead = score_business(business())
        # potential: 24 (rating) + 18 (reviews) + 10 (phone) + 8 (operational)
        self.assertEqual(lead.potential, 60)
        # gap: 20 (no site) + 3 (3 photos) + 0 (hours) + 0 (phone present)
        self.assertEqual(lead.gap, 23)
        self.assertEqual(lead.score, 83)
        self.assertTrue(any("sem site" in reason for reason in lead.reasons))

    def test_own_site_reduces_gap(self):
        no_site = score_business(business())
        own_site = score_business(
            business(website="https://empresa.com.br", photo_count=20)
        )
        self.assertLess(own_site.gap, no_site.gap)
        self.assertEqual(own_site.website_type, "site próprio")

    def test_instagram_only_is_middle_gap(self):
        lead = score_business(business(website="https://instagram.com/foo"))
        self.assertEqual(lead.website_type, "instagram")
        self.assertIn("Instagram", lead.approach_angle)

    def test_unknown_rating_is_neutral_not_zero(self):
        lead = score_business(
            business(source="osm", rating=None, review_count=None, business_status="",
                     has_opening_hours=None, photo_count=None)
        )
        # 10 (rating unknown) + 6 (reviews unknown) + 10 (phone) + 6 (status unknown)
        self.assertEqual(lead.potential, 32)
        self.assertTrue(any("verificar" in reason for reason in lead.reasons))
        self.assertTrue(lead.approach_angle[:1].isupper())

    def test_permanently_closed_ranks_last(self):
        closed = business(name="Fechada", business_status="CLOSED_PERMANENTLY")
        open_ = business(name="Aberta", rating=3.0, review_count=1)
        ranked = rank_businesses([closed, open_])
        self.assertEqual(ranked[0].business.name, "Aberta")
        self.assertEqual(ranked[-1].business.name, "Fechada")

    def test_score_bounds(self):
        worst = score_business(
            business(rating=1.0, review_count=0, phone="", website="https://x.com.br",
                     business_status="CLOSED_PERMANENTLY", photo_count=50)
        )
        best = score_business(
            business(photo_count=0, has_opening_hours=False)
        )
        self.assertGreaterEqual(worst.score, 0)
        self.assertLessEqual(best.score, 100)


if __name__ == "__main__":
    unittest.main()
