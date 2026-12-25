# SPDX-License-Identifier: AGPL-3.0-only
"""A job's label, as the service gives it with the jobs that can be asked."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service
from test_one_application import Two


class Labels(Two):
    def test_askable_gives_each_jobs_label_and_none_as_empty(self):
        self.settings(lambda text: text.replace('reads = ["code"]', 'reads = ["code", "owner"]').replace('purpose = "note what changed"', 'label = "engineering"\npurpose = "note what changed"'))
        self.assertEqual(service.askable(self.home, app="another"), [{"app": "another", "job": "notes", "purpose": "note what changed", "makes": ["item"], "label": "engineering"},
                                                                     {"app": "another", "job": "post", "purpose": "announce what changed", "makes": ["outbox"], "label": ""}])


if __name__ == "__main__":
    unittest.main()
