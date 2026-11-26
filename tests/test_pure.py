"""Uji logika murni (tanpa Supabase). Jalankan: python -m unittest discover -s tests -v
(app.mapping, app.services.planner, app.services.retrieval, dan llm.parse_reply tidak butuh jaringan)."""
import sys
import types
import unittest

# llm.py mengimpor httpx dan app.config (pydantic); untuk uji murni cukup mengganti keduanya dengan stub
for name in ("httpx",):
    if name not in sys.modules:
        try:
            __import__(name)
        except ImportError:
            stub = types.ModuleType(name)
            stub.Timeout = lambda *a, **k: None
            stub.HTTPError = Exception
            sys.modules[name] = stub

from app.mapping import matches_categories, parse_language, to_destination  # noqa: E402
from app.services import planner, retrieval  # noqa: E402

TERMS = {"beach": ["beach"], "temples": ["temple", "culture"], "culinary": ["culinary", "food"]}


def dest(id_, kind="Destination", category="Beach", area="Kuta, Badung", regency="badung", price=0,
         unit="person", rating=4.5, lat=-8.7, tags=None):
    return {
        "id": id_, "kind": kind, "name": id_.title(), "category": category, "area": area, "regency": regency.title(),
        "regencyId": regency, "rating": rating, "reviews": 1, "price": price, "priceUnit": unit, "hours": "-",
        "description": "", "tags": tags or [], "images": [], "latitude": lat, "longitude": 115.1,
    }


class MappingTests(unittest.TestCase):
    def test_to_destination_shape_and_language(self):
        row = {
            "id": "a", "kind": "Activity", "name": "A", "category": "Water Park", "area": "Kuta", "regency_id": "badung",
            "regencies": {"name": "Badung"}, "rating": "4.5", "reviews": 10, "price": 100, "price_unit": "person",
            "hours": "09.00", "description": "EN", "description_id": "ID", "latitude": 1.0, "longitude": 2.0,
            "destination_images": [{"url": "u2", "position": 1}, {"url": "u1", "position": 0}],
            "destination_tags": [{"tag": "x"}],
        }
        en = to_destination(row, "en")
        self.assertEqual(en["images"], ["u1", "u2"])
        self.assertEqual(en["regency"], "Badung")
        self.assertEqual(en["rating"], 4.5)
        self.assertEqual(en["description"], "EN")
        self.assertEqual(to_destination(row, "id")["description"], "ID")
        self.assertEqual(to_destination({**row, "description_id": None}, "id")["description"], "EN")

    def test_parse_language(self):
        self.assertEqual(parse_language("id-ID,id;q=0.9"), "id")
        self.assertEqual(parse_language("en-US"), "en")
        self.assertEqual(parse_language(None), "en")

    def test_matches_categories(self):
        d = dest("x", category="Temples & Culture")
        self.assertTrue(matches_categories(d, ["temples"], TERMS))
        self.assertFalse(matches_categories(d, ["beach"], TERMS))


class PlannerTests(unittest.TestCase):
    def test_stop_cost(self):
        self.assertEqual(planner.stop_cost(dest("a", price=100), 3, 2), 300)
        self.assertEqual(planner.stop_cost(dest("a", kind="Accommodation", price=500, unit="night"), 3, 2), 1000)

    def test_candidates_filters_and_falls_back(self):
        pool = [dest("b1"), dest("t1", category="Temples & Culture"), dest("g1", regency="gianyar")]
        got = planner.candidates(pool, ["temples"], [], TERMS)
        self.assertEqual([d["id"] for d in got], ["t1"])
        got = planner.candidates(pool, ["temples"], ["gianyar"], TERMS)  # tak cocok kategori -> longgarkan ke wilayah
        self.assertEqual([d["id"] for d in got], ["g1"])
        self.assertEqual(len(planner.candidates(pool, ["culinary"], ["jembrana"], TERMS)), 3)  # longgarkan semua

    def test_preselect_respects_budget_and_one_stay(self):
        pool = [
            dest("cheap", price=100, rating=5),
            dest("pricey", price=900, rating=4.9),
            dest("stay1", kind="Accommodation", price=200, unit="night", rating=4.8),
            dest("stay2", kind="Accommodation", price=200, unit="night", rating=4.7),
        ]
        ids = planner.preselect(pool, 500, days=2, travelers=1)
        self.assertIn("cheap", ids)
        self.assertNotIn("pricey", ids)
        self.assertEqual(sum(i.startswith("stay") for i in ids), 1)

    def test_build_distributes_days_and_times(self):
        sel = [dest(f"d{i}", lat=-8.0 - i / 10) for i in range(7)] + [
            dest("hotel", kind="Accommodation", price=1000, unit="night")
        ]
        out = planner.build(sel, days=3, travelers=2)
        self.assertEqual([len(d["stops"]) for d in out["days"]], [3, 2, 2])
        first = out["days"][0]["stops"]
        self.assertEqual(first[0]["startMinutes"], 540)
        self.assertEqual(first[1]["startMinutes"], 540 + 120 + 45)
        self.assertEqual(out["stayDestinationId"], "hotel")
        self.assertEqual(out["totalCost"], 1000 * 2)  # 2 malam x 1000, tempat lain gratis
        self.assertEqual(out["totalHours"], round(7 * 120 / 60))

    def test_build_fewer_places_than_days(self):
        out = planner.build([dest("only")], days=3, travelers=1)
        self.assertEqual(len(out["days"]), 1)


class RetrievalTests(unittest.TestCase):
    def test_retrieve_prefers_matching_words(self):
        pool = [
            dest("a", category="Beach", area="Sanur, Denpasar", rating=4.9),
            dest("b", category="Temples & Culture", area="Ubud, Gianyar", rating=4.0, regency="gianyar"),
        ]
        got = retrieval.retrieve(pool, "temples in ubud", [], limit=2)
        self.assertEqual(got[0]["id"], "b")

    def test_place_card_shape(self):
        card = retrieval.place_card({**dest("a", price=250000), "images": ["u"]})
        self.assertEqual(card["price"], "Est. IDR 250K")
        self.assertEqual(card["imageUrl"], "u")
        self.assertEqual(retrieval.place_card(dest("a"))["price"], "Free")


class LlmParseTests(unittest.TestCase):
    def setUp(self):
        try:
            from app.services import llm  # noqa: F401
        except Exception as exc:  # pydantic-settings tidak terpasang di lingkungan uji ini
            self.skipTest(f"llm tidak dapat diimpor: {exc}")

    def test_parse_reply(self):
        from app.services.llm import parse_reply
        self.assertEqual(parse_reply('{"reply":"Hai","placeIds":["a","b"]}'), ("Hai", ["a", "b"]))
        self.assertEqual(parse_reply('teks ```json {"reply":"x","placeIds":[1,"c"]} ```'), ("x", ["c"]))
        self.assertEqual(parse_reply("bukan json"), ("bukan json", []))


if __name__ == "__main__":
    unittest.main()
