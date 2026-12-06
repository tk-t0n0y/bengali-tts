import unittest

from key_pool import ApiKeyPool, load_api_keys, mask_api_key


class FakeClock:
    def __init__(self, initial: float = 100.0) -> None:
        self.now = initial
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class TestKeyPool(unittest.TestCase):
    def test_mask_api_key(self) -> None:
        self.assertEqual(mask_api_key("AIzaSyDummyKey1234"), "***1234")
        self.assertEqual(mask_api_key("abc"), "***")

    def test_load_api_keys_merges_and_deduplicates(self) -> None:
        env = {
            "GEMINI_API_KEYS": "key-a, key-b\nkey-c",
            "GEMINI_API_KEY_2": "key-d",
            "GEMINI_API_KEY_1": "key-b",
            "GEMINI_API_KEY": "key-e",
        }
        loaded = load_api_keys(explicit_keys="key-x,key-a", env=env)
        self.assertEqual(loaded, ["key-x", "key-a", "key-b", "key-c", "key-d", "key-e"])

    def test_multi_key_rotation_avoids_sleep_when_other_key_ready(self) -> None:
        clock = FakeClock()
        pool = ApiKeyPool(
            ["key-1", "key-2", "key-3"],
            cooldown_seconds=65.0,
            chunk_delay_seconds=62.0,
            time_fn=clock.time,
            sleep_fn=clock.sleep,
            log_fn=lambda _msg: None,
        )

        s1 = pool.acquire()
        self.assertEqual(s1.api_key, "key-1")
        pool.mark_success(s1)

        s2 = pool.acquire()
        self.assertEqual(s2.api_key, "key-2")
        pool.mark_rate_limited(s2)

        s3 = pool.acquire()
        self.assertEqual(s3.api_key, "key-3")
        pool.mark_success(s3)

        self.assertEqual(clock.sleeps, [])

    def test_sleeps_exact_minimum_remaining_cooldown_when_all_keys_busy(self) -> None:
        clock = FakeClock(initial=100.0)
        pool = ApiKeyPool(
            ["key-1", "key-2"],
            cooldown_seconds=65.0,
            chunk_delay_seconds=62.0,
            time_fn=clock.time,
            sleep_fn=clock.sleep,
            log_fn=lambda _msg: None,
        )

        s1 = pool.acquire()
        pool.mark_success(s1)  # key-1 ready at 162.0

        clock.now = 110.0
        s2 = pool.acquire()
        pool.mark_rate_limited(s2)  # key-2 ready at 175.0

        # Both keys busy; earliest is key-1 at 162.0 (52.0s remaining from 110.0)
        next_state = pool.acquire()
        self.assertEqual(next_state.api_key, "key-1")
        self.assertEqual(clock.sleeps, [52.0])
        self.assertEqual(clock.now, 162.0)

    def test_empty_pool_raises(self) -> None:
        with self.assertRaises(ValueError):
            ApiKeyPool([])


if __name__ == "__main__":
    unittest.main()
