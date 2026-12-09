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
    cfg.get_settings = lambda: types.SimpleNamespace(osrm_url="http://x")
    sys.modules["app.config"] = cfg

from app.services import routing  # noqa: E402

OK = {"code": "Ok", "routes": [{"legs": [{"distance": 12345, "duration": 1500}, {"distance": 800, "duration": 90}]}]}
PTS = [(-8.69, 115.18), (-8.50, 115.26), (-8.51, 115.27)]


class RoutingTests(unittest.TestCase):
    def setUp(self):
        routing._cache.clear()

    def test_parse(self):
        self.assertEqual(routing.parse_osrm(OK, 2), [{"km": 12.3, "driveMinutes": 25.0}, {"km": 0.8, "driveMinutes": 1.5}])
        self.assertIsNone(routing.parse_osrm(OK, 3))                                   # jumlah leg tidak cocok
        self.assertIsNone(routing.parse_osrm({"code": "NoRoute"}, 2))
        self.assertIsNone(routing.parse_osrm({"code": "Ok", "routes": [{"legs": [{"distance": "x"}]}]}, 1))

    def test_fetch_called_once_then_cached(self):
        calls = []
        fake = lambda pts: calls.append(pts) or OK
        a = routing.road_legs(PTS, fetch=fake)
        b = routing.road_legs([(-8.690001, 115.180001), *PTS[1:]], fetch=fake)         # dibulatkan -> kunci sama
        self.assertEqual(a, b)
        self.assertEqual(len(calls), 1)

    def test_failures_return_none_and_are_not_cached(self):
        def boom(_):
            raise routing.httpx.HTTPError("down")
        self.assertIsNone(routing.road_legs(PTS, fetch=boom))
        self.assertEqual(routing.road_legs(PTS, fetch=lambda p: OK)[0]["km"], 12.3)    # pulih setelah gagal

    def test_bad_sizes(self):
        self.assertIsNone(routing.road_legs([PTS[0]], fetch=lambda p: OK))
        self.assertIsNone(routing.road_legs(PTS * 10, fetch=lambda p: OK))

    def test_url_uses_lng_lat_order(self):
        self.assertTrue(routing.cache_key([(-8.5, 115.2)]).startswith("115.20000,-8.50000"))


if __name__ == "__main__":
    unittest.main()