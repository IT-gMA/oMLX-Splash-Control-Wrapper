import json
import stat
import tempfile
import time
import unittest
from pathlib import Path

from splash_control.state import (
    StateError,
    claim_pending,
    discard_pending,
    find_pending,
    list_pending,
    new_pending_launch,
    save_pending,
)


class StateTests(unittest.TestCase):
    def test_claims_exact_staged_model_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            checkpoint = Path(temporary) / "checkpoint"
            checkpoint.mkdir()
            record = new_pending_launch(
                model_id="Exact Model",
                checkpoint_path=checkpoint,
                checkpoint_fingerprint="fingerprint",
                argument_additions=("--expert-memory", "1234"),
                now=time.time(),
            )
            path = save_pending(root, record)

            found = find_pending(
                root, record.staged_model + ":split", now=record.created_at + 1
            )
            claimed = claim_pending(
                root,
                found,
                checkpoint_fingerprint="fingerprint",
                launcher_pid=123,
            )

            self.assertEqual(found, record)
            self.assertEqual(claimed.status, "claimed")
            self.assertEqual(claimed.launcher_pid, 123)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            with self.assertRaises(StateError):
                claim_pending(
                    root,
                    record,
                    checkpoint_fingerprint="fingerprint",
                    launcher_pid=124,
                )

    def test_rejects_expired_changed_and_ambiguous_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            checkpoint = Path(temporary) / "checkpoint"
            checkpoint.mkdir()
            record = new_pending_launch(
                model_id="Exact Model",
                checkpoint_path=checkpoint,
                checkpoint_fingerprint="fingerprint",
                argument_additions=(),
                now=100,
                ttl_seconds=10,
            )
            save_pending(root, record)
            with self.assertRaises(StateError):
                find_pending(root, record.staged_model, now=111)
            with self.assertRaises(StateError):
                claim_pending(
                    root,
                    record,
                    checkpoint_fingerprint="different",
                    launcher_pid=123,
                )

            first = new_pending_launch(
                model_id="Exact Model",
                checkpoint_path=checkpoint,
                checkpoint_fingerprint="fingerprint",
                argument_additions=(),
                now=time.time(),
            )
            second = new_pending_launch(
                model_id="Exact Model",
                checkpoint_path=checkpoint,
                checkpoint_fingerprint="fingerprint",
                argument_additions=(),
                now=time.time(),
            )
            save_pending(root, first)
            save_pending(root, second)
            with self.assertRaises(StateError):
                find_pending(root, first.staged_model)

            for pending in list_pending(root):
                discard_pending(root, pending)
            self.assertEqual(list_pending(root), ())

    def test_rejects_traversal_generation_in_record(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bad = {
                "schema_version": 1,
                "generation": "../../escape",
                "model_id": "Exact Model",
                "staged_model": "omlx/example-deadbeef",
                "checkpoint_path": str(root),
                "checkpoint_fingerprint": "fingerprint",
                "argument_additions": [],
                "created_at": 1,
                "expires_at": 100,
                "status": "pending",
                "launcher_pid": None,
            }
            (root / "pending-bad.json").write_text(json.dumps(bad))

            with self.assertRaises(StateError):
                list_pending(root, now=2)


if __name__ == "__main__":
    unittest.main()
