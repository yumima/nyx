# SPDX-License-Identifier: AGPL-3.0-only
"""A renewal answered 429 spends nothing (docs/DESIGN.md), but when the body of that answer breaks off, renewal.asked drops the status it has read, and the sign-in is lost."""
import http.client, io, pathlib, sys, types, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import renewal
import test_renewal

Fixture = type("Fixture", (test_renewal.Fixture,), {name: value for name, value in vars(test_renewal.Renewal).items() if not name.startswith("test_")})   # its set-up, without its tests

BROKEN = b'HTTP/1.1 429 Too Many Requests\r\nTransfer-Encoding: chunked\r\n\r\n20\r\n{"error'   # a part of 32 bytes is named, and 7 come


def answered():
    """The answer as http.client reads it: its status is whole, its body is not."""
    answer = http.client.HTTPResponse(types.SimpleNamespace(makefile=lambda mode: io.BytesIO(BROKEN)), method="POST")
    answer.begin()
    return answer


class BrokenBody(Fixture):
    def test_a_429_whose_body_breaks_off_leaves_the_sign_in_as_it_was(self):
        before = self.kept()
        line = unittest.mock.Mock(getresponse=answered)
        with unittest.mock.patch.object(renewal, "connection", lambda host: line):
            said = self.refused()
        line.request.assert_called_once()
        self.assertEqual(self.kept(), before, "the service answered 429, so the refresh token is not spent and the sign-in stays")
        self.assertNotIn("sign in again", said)


if __name__ == "__main__":
    unittest.main()
