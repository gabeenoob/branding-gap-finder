import os
import unittest
from unittest import mock

from branding_gap.providers import (
    ProviderError,
    build_overpass_query,
    demo_businesses,
    google_businesses,
    normalize_segment,
    parse_google_places,
    parse_nominatim,
    parse_osm_elements,
)

OSM_FIXTURE = {
    "elements": [
        {
            "type": "node",
            "id": 123,
            "lat": -23.56,
            "lon": -46.66,
            "tags": {
                "name": "Barbearia Central",
                "shop": "hairdresser",
                "addr:street": "Rua Exemplo",
                "addr:housenumber": "100",
                "addr:suburb": "Moema",
                "addr:city": "São Paulo",
                "contact:phone": "+55 11 3333-0000",
                "contact:instagram": "@barbeariacentral",
                "opening_hours": "Mo-Sa 09:00-19:00",
            },
        },
        {
            "type": "way",
            "id": 456,
            "center": {"lat": -23.57, "lon": -46.67},
            "tags": {"name": "Sem Site Barber", "shop": "hairdresser"},
        },
        {"type": "node", "id": 789, "tags": {"shop": "hairdresser"}},  # unnamed: skipped
        {  # duplicate of the first: skipped
            "type": "node",
            "id": 999,
            "tags": {
                "name": "Barbearia Central",
                "addr:street": "Rua Exemplo",
                "addr:housenumber": "100",
                "addr:suburb": "Moema",
                "addr:city": "São Paulo",
            },
        },
    ]
}

GOOGLE_FIXTURE = {
    "places": [
        {
            "id": "abc123",
            "displayName": {"text": "Barbearia Google", "languageCode": "pt-BR"},
            "formattedAddress": "Av. Exemplo, 200 - Moema, São Paulo - SP",
            "nationalPhoneNumber": "(11) 99999-0000",
            "websiteUri": "https://instagram.com/barbeariagoogle",
            "rating": 4.8,
            "userRatingCount": 432,
            "businessStatus": "OPERATIONAL",
            "regularOpeningHours": {"weekdayDescriptions": ["segunda-feira: 09:00–19:00"]},
            "photos": [{"name": "places/abc/photos/1"}, {"name": "places/abc/photos/2"}],
            "googleMapsUri": "https://maps.google.com/?cid=123",
            "location": {"latitude": -23.56, "longitude": -46.66},
        },
        {"id": "sem-nome"},  # skipped
    ]
}


class DemoProviderTest(unittest.TestCase):
    def test_demo_is_clearly_fictional(self):
        businesses = demo_businesses("barbearia", "Moema, São Paulo", 20)
        self.assertTrue(businesses)
        self.assertTrue(all(b.source == "demo" for b in businesses))
        self.assertTrue(all("fictício" in b.name for b in businesses))


class OsmParsingTest(unittest.TestCase):
    def test_parse_elements(self):
        businesses = parse_osm_elements(OSM_FIXTURE, "barbearia")
        self.assertEqual(len(businesses), 2)
        first = businesses[0]
        self.assertEqual(first.name, "Barbearia Central")
        self.assertEqual(first.website, "https://instagram.com/barbeariacentral")
        self.assertEqual(first.phone, "+55 11 3333-0000")
        self.assertIn("Rua Exemplo, 100", first.address)
        self.assertTrue(first.has_opening_hours)
        self.assertIsNone(first.rating)  # unknown, not zero
        self.assertEqual(first.map_url, "https://www.openstreetmap.org/node/123")
        second = businesses[1]
        self.assertEqual(second.website, "")
        self.assertIsNone(second.has_opening_hours)

    def test_parse_nominatim(self):
        lat, lon = parse_nominatim([{"lat": "-23.56", "lon": "-46.66"}], "Moema")
        self.assertAlmostEqual(lat, -23.56)
        with self.assertRaises(ProviderError):
            parse_nominatim([], "lugar que não existe")

    def test_segment_mapping_and_fallback(self):
        self.assertEqual(normalize_segment("Salão de Beleza"), "salao de beleza")
        query = build_overpass_query("barbearia", -23.56, -46.66, 3000, 60)
        self.assertIn('"shop"="hairdresser"', query)
        self.assertIn("around:3000", query)
        fallback = build_overpass_query("chaveiro", -23.56, -46.66, 1000, 10)
        self.assertIn('"name"~"chaveiro",i', fallback)


class GoogleParsingTest(unittest.TestCase):
    def test_parse_places(self):
        businesses = parse_google_places(GOOGLE_FIXTURE, "barbearia")
        self.assertEqual(len(businesses), 1)
        b = businesses[0]
        self.assertEqual(b.rating, 4.8)
        self.assertEqual(b.review_count, 432)
        self.assertEqual(b.photo_count, 2)
        self.assertTrue(b.has_opening_hours)
        self.assertEqual(b.source, "google")

    def test_missing_key_is_a_clear_error(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ProviderError) as ctx:
                google_businesses("barbearia", "Moema, São Paulo", 20)
        self.assertIn("GOOGLE_PLACES_API_KEY", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
