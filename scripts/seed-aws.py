"""Seed the one lodge and assign roles to four existing Cognito users."""

import sys

from blanket_run.demo import seed
from blanket_run.storage import AwsStore


if len(sys.argv) != 1:
    raise SystemExit("Configure table names and COGNITO_SUB_* in the environment.")
seed(AwsStore(), fixtures=False)
print("Seeded the lodge, shelters, and four registered profiles.")
