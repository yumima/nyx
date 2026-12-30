# SPDX-License-Identifier: AGPL-3.0-only
"""The chief is told how many addresses of its application are down, but `chief.stands_now` counts the applications that have one down: two addresses that are down are told as 1."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import chief, run, service
import test_goal

ADDRESSES = ["https://shop.example.com/a", "https://shop.example.com/b"]


class AddressesDown(test_goal.Goal):
    def test_the_chief_is_told_of_every_address_that_is_down(self):
        for address in ADDRESSES:   # kept as the monitor keeps them
            content = {"title": f"{address} is down", "what": "down", "address": address, "since": "2026-01-02 03:04", "cause": "answered 503"}
            self.record(lambda st: run.raised(self.home, st, "example", f"down/{address}", content, lambda kept: "it does not answer"))
        fallen = service.status(self.home, "example")["down"]
        self.assertEqual({app: sorted(found) for app, found in fallen.items()}, {"example": ADDRESSES})   # the record holds both
        self.assertEqual(chief.stands_now(self.home, "example")["addresses that are down"], len(ADDRESSES))


for name in [name for name in dir(test_goal.Goal) if name.startswith("test_")]:
    setattr(AddressesDown, name, None)   # its set-up, without its tests


if __name__ == "__main__":
    unittest.main()
