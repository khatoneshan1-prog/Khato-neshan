import hashlib, hmac, json, sys, time, unittest
from pathlib import Path
from urllib.parse import urlencode
sys.path.insert(0, str(Path(__file__).parent.parent))
import game as g
from auth import verify


def world():
    s = g.new_state()
    g.join(s, "1", "a", 0)
    g.join(s, "2", "b", 0)
    s["cells"] = {"0": "1", "1": "2"}
    for p in s["players"].values():
        p["shield"] = 0
    return s


class Rules(unittest.TestCase):
    def test_conquer(self):
        s = world()
        s["players"]["2"]["soldiers"] = 2
        g.attack(s, "1", 1, 10, 0)
        g.resolve(s, g.TRAVEL)
        self.assertEqual(s["cells"]["1"], "1")
        self.assertEqual(s["players"]["1"]["soldiers"], 8)

    def test_defend(self):
        s = world()
        g.attack(s, "1", 1, 5, 0)
        g.resolve(s, g.TRAVEL)
        self.assertEqual(s["cells"]["1"], "2")

    def test_peace_and_break(self):
        s = world()
        g.offer_peace(s, "1", "2", 0)
        g.offer_peace(s, "2", "1", 0)
        with self.assertRaises(g.GameError):
            g.attack(s, "1", 1, 5, 0)
        g.break_peace(s, "1", "2", 0)
        with self.assertRaises(g.GameError):
            g.attack(s, "1", 1, 5, 0)
        g.attack(s, "1", 1, 5, g.PEACE_COOLDOWN + 1)

    def test_shield_neighbor_resources(self):
        s = world()
        s["players"]["2"]["shield"] = 100
        for cell, n in ((1, 5), (20, 5), (8, -1), (8, 999)):
            with self.assertRaises(g.GameError):
                g.attack(s, "1", cell, n, 0)
        with self.assertRaises(g.GameError):
            g.recruit(s, "1", 1000, 0)
        g.produce(s, "1", 2 * g.HOUR)
        self.assertEqual(s["players"]["1"]["food"], 50)

    def test_auth(self):
        data = {"auth_date": str(int(time.time())), "user": json.dumps({"id": 5})}
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        key = hmac.new(b"WebAppData", b"T", hashlib.sha256).digest()
        data["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(verify(urlencode(data), "T")["id"], 5)
        self.assertIsNone(verify(urlencode(data), "other"))


if __name__ == "__main__":
    unittest.main()
