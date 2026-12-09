import sys
import types
import unittest

try:
    import httpx  # noqa: F401
except ImportError:
    stub = types.ModuleType("httpx")
    stub.Timeout = lambda *a, **k: None
    stub.HTTPError = type("HTTPError", (Exception,), {})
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

from app.services.chat_history import referenced_ids, to_messages  # noqa: E402


def d(i):
    return {"id": i, "name": i.title(), "area": "Kuta", "rating": 4.5, "hours": "24 Hours", "price": 50000, "images": []}


BY_ID = {"a": d("a"), "b": d("b")}
ROWS = [
    {"id": 1, "role": "user", "content": "buat itinerary 2 hari", "place_ids": [], "plan": None, "created_at": "t"},
    {"id": 2, "role": "assistant", "content": "Ini rencananya", "place_ids": ["a", "gone"],
     "plan": {"days": 2, "travelers": None, "placeIds": ["a", "b", "gone"]}, "created_at": "t"},
    {"id": 3, "role": "system", "content": "diabaikan", "place_ids": [], "plan": None, "created_at": "t"},
]


class HistoryTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(referenced_ids(ROWS), ["a", "gone", "b"])

    def test_messages(self):
        m = to_messages(ROWS, BY_ID)
        self.assertEqual([x["role"] for x in m], ["user", "ai"])               # assistant -> ai, role lain dibuang
        self.assertEqual(m[0]["id"], "h1")
        self.assertNotIn("places", m[0])
        self.assertEqual([p["id"] for p in m[1]["places"]], ["a"])             # tempat yang dihapus dilewati
        self.assertEqual(m[1]["plan"]["placeIds"], ["a", "b"])
        self.assertEqual(m[1]["plan"]["days"], 2)

    def test_plan_with_no_surviving_places_is_dropped(self):
        rows = [{"id": 9, "role": "assistant", "content": "x", "place_ids": [], "created_at": "t",
                 "plan": {"days": 1, "placeIds": ["gone"]}}]
        self.assertNotIn("plan", to_messages(rows, BY_ID)[0])


if __name__ == "__main__":
    unittest.main()