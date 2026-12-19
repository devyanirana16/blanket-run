"""Create a single-use local shelter invitation for a coordinator."""

import argparse
from pathlib import Path

from blanket_run.demo import seed
from blanket_run.local_auth import LocalAuth
from blanket_run.service import Problem
from blanket_run.storage import LocalStore

parser = argparse.ArgumentParser()
parser.add_argument("shelter", choices=["seva", "umeed"])
parser.add_argument("--data", default=Path(".blanket-run"), type=Path)
args = parser.parse_args()
args.data.mkdir(parents=True, exist_ok=True)
store = LocalStore(args.data / "demo.sqlite3")
seed(store, include_fixture_profiles=False)
try:
    print(LocalAuth(store).invite(args.shelter))
except Problem as error:
    raise SystemExit(str(error))
