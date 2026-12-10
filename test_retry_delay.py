"""Retry delay for a rejected token-bucket request is truncated, not rounded up."""

import unittest
from unittest import mock

import rate_limiter
from rate_limiter import RateLimiter


class RetryDelayTests(unittest.TestCase):
    def test_rejected_request_reports_truncated_delay(self):
        """1000 / 3 truncates to 333 ms; rounding up would report 334."""
        clock = mock.Mock(return_value=1000.0)
        with mock.patch.object(rate_limiter.time, "monotonic", clock):
            limiter = RateLimiter("policy_b")
            accepted = limiter.check("alice", "/v1/chat", 0, 0, 1, 3.0)
            rejected = limiter.check("alice", "/v1/chat", 0, 0, 1, 3.0)

        self.assertEqual(accepted, (True, 0, 0))
        self.assertEqual(rejected, (False, 0, 333))


if __name__ == "__main__":
    unittest.main(verbosity=2)
