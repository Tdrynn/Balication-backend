"""Tes murni (tanpa jaringan) untuk itinerary di chatbot."""
import json
import sys
import types
import unittest

try:
    import httpx  # noqa: F401
except ImportError:  # uji murni: cukup stub bila httpx belum terpasang
    stub = types.ModuleType("httpx")
    stub.Timeout = lambda *a, **k: None
    stub.HTTPError = Exception
    sys.modules["httpx"] = stub

try:
    import pydantic_settings  # noqa: F401
except ImportError:
    cfg = types.ModuleType("app.config")
    cfg.get_settings = lambda: None
    sys.modules["app.config"] = cfg

try:
    import fastapi  # noqa: F401
except ImportError:
    err = types.ModuleType("app.errors")
    err.ApiError = type("ApiError", (Exception,), {})
    sys.modules["app.errors"] = err

from app.services.llm import mock_answer, parse_output, parse_reply, system_prompt
from app.services.retrieval import (
    describe_itinerary, itinerary_ids, pick_candidates, retrieve, validate_plan, wants_plan,
)


def dest(i, kind="Destination", rating=4.0, category="Beach", area="Kuta, Badung"):
    return {"id": i, "name": i.title(), "kind": kind, "rating": rating, "category": category, "area": area,
            "regency": "badung", "tags": [], "translations": {"id": {}}, "price": 0, "priceUnit": "person", "hours": "24 Hours"}


ALL = [dest(f"d{n}", rating=3 + n / 10) for n in range(1, 41)] + [dest("h1", "Accommodation"), dest("h2", "Accommodation"), dest("h3", "Accommodation")]


class PlanTests(unittest.TestCase):
    def test_wants_plan(self):
        self.assertTrue(wants_plan("buatkan itinerary 3 hari di ubud"))
        self.assertTrue(wants_plan("lanjut", "tolong susun rencana perjalanan"))
        self.assertFalse(wants_plan("pantai terbaik"))

    def test_validate_plan(self):
        allowed = {d["id"]: d for d in ALL}
        p = validate_plan({"days": 2, "travelers": "3", "placeIds": ["d1", "d1", "zzz", "h1", "h2", "d2"]}, allowed)
        self.assertEqual(p, {"days": 2, "travelers": 3, "placeIds": ["d1", "d2", "h1"]})
        self.assertEqual(validate_plan({"days": 99, "placeIds": ["d1"]}, allowed)["days"], 7)
        self.assertEqual(validate_plan({"days": 0, "placeIds": ["d1"]}, allowed)["days"], 1)
        self.assertIsNone(validate_plan({"days": 2, "placeIds": ["zzz"]}, allowed))     # id karangan
        self.assertIsNone(validate_plan({"days": 2, "placeIds": ["h1"]}, allowed))      # hanya penginapan
        self.assertIsNone(validate_plan({"days": "x", "placeIds": ["d1"]}, allowed))
        self.assertIsNone(validate_plan(None, allowed))
        many = validate_plan({"days": 1, "placeIds": [f"d{n}" for n in range(1, 12)]}, allowed)
        self.assertEqual(len(many["placeIds"]), 4)                                       # maks 4 tempat/hari
        self.assertEqual(validate_plan({"days": 1, "travelers": 500, "placeIds": ["d1"]}, allowed)["travelers"], 20)
        # tempat makan dihitung terpisah (maks 2/hari) dan tidak mengurangi jatah kunjungan
        allowed["m1"], allowed["m2"], allowed["m3"] = (dest(k, category="Culinary") for k in ("m1", "m2", "m3"))
        mixed = validate_plan({"days": 1, "placeIds": ["d1", "d2", "d3", "d4", "m1", "m2", "m3"]}, allowed)
        self.assertEqual(mixed["placeIds"], ["d1", "d2", "d3", "d4", "m1", "m2"])
        self.assertEqual(validate_plan({"days": 1, "placeIds": ["m1"]}, allowed)["placeIds"], ["m1"])

    def test_pick_candidates_planning(self):
        got = pick_candidates(ALL, "itinerary", [], planning=True, must_include=["d1"])
        ids = {d["id"] for d in got}
        self.assertGreaterEqual(len(got), 30)
        self.assertTrue({"h1", "h2"} <= ids or sum(d["kind"] == "Accommodation" for d in got) >= 2)
        self.assertIn("d1", ids)                                                         # dari wishlist/itinerary
        self.assertEqual(len(pick_candidates(ALL, "pantai", [], planning=False)), 12)

    def test_parse_output(self):
        out = parse_output('{"reply":"Hai","placeIds":["a"],"plan":{"days":2,"placeIds":["a"]}}')
        self.assertEqual(out["plan"]["days"], 2)
        self.assertEqual(parse_output('{"reply":"x","placeIds":[],"plan":null}')["plan"], None)
        cut = parse_output('{"reply": "Rencana 2 hari: Hari 1 pantai", "placeIds": ["a", "b')  # terpotong
        self.assertEqual(cut["reply"], "Rencana 2 hari: Hari 1 pantai")                   # reply terpotong tetap diselamatkan
        cut2 = parse_output('{"reply": "Halo dunia", "placeIds": ["a", "b')
        self.assertEqual(cut2["reply"], "Halo dunia")
        self.assertNotIn("{", parse_output("{ rusak")["reply"])                           # JSON mentah tidak bocor
        self.assertEqual(parse_reply('{"reply":"Hai","placeIds":["a","b"]}'), ("Hai", ["a", "b"]))

    def test_itinerary_text(self):
        it = {"travelers": 2, "totalCost": 1000, "stayDestinationId": "h1", "stay": dest("h1", "Accommodation"),
              "days": [{"title": "Kuta", "stops": [{"destinationId": "d1", "startMinutes": 540, "durationMinutes": 90, "destination": dest("d1")},
                                                   {"destinationId": "gone", "startMinutes": 700, "durationMinutes": 60, "destination": None}]}]}
        text = "\n".join(describe_itinerary(it))
        self.assertIn("Hari 1 - Kuta: 09.00 D1", text)
        self.assertNotIn("gone", text)
        self.assertEqual(itinerary_ids(it), ["d1", "gone", "h1"])
        self.assertEqual(describe_itinerary(None), ["(belum ada)"])

    def test_mock_and_prompt(self):
        m = json.loads(mock_answer("id", ALL[:10], planning=True))
        self.assertEqual(m["plan"]["days"], 2)
        self.assertIsNone(json.loads(mock_answer("id", ALL[:10]))["plan"])
        sp = system_prompt("id", [], [], ["- id=d1"], ["Hari 1 - Kuta: 09.00 D1"])
        self.assertIn("ITINERARY TERSIMPAN", sp)
        self.assertIn("Hari 1 - Kuta", sp)


if __name__ == "__main__":
    unittest.main()