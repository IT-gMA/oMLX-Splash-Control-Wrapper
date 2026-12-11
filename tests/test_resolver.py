import unittest

from splash_control.resolver import parse_residency, resolve_expert_memory


class ResidencyTests(unittest.TestCase):
    def test_binary_and_decimal_units_are_distinct(self):
        self.assertEqual(parse_residency("12G"), ("bytes", 12 * 1024**3))
        self.assertEqual(parse_residency("12GiB"), ("bytes", 12 * 1024**3))
        self.assertEqual(parse_residency("12GB"), ("bytes", 12 * 10**9))

    def test_percent_residency_is_strictly_bounded(self):
        for value in ("4%", "96%"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_residency(value)
        self.assertEqual(parse_residency("95%"), ("percent", 95))

    def test_fixed_size_only_crosses_to_fully_resident_above_95_percent(self):
        expert_bytes = 100 * 1024**3
        below = 94_470_000_000
        equal = expert_bytes * 95 // 100
        above = equal + 1

        self.assertEqual(resolve_expert_memory(below, expert_bytes), ("stream", below))
        self.assertEqual(resolve_expert_memory(equal, expert_bytes), ("stream", equal))
        self.assertEqual(resolve_expert_memory(above, expert_bytes), ("off", None))


if __name__ == "__main__":
    unittest.main()
