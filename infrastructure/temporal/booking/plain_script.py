"""Walt's booking, the way it was before: one long script, with its progress kept only in memory.

    LEDGER=ledger.db python -m booking.plain_script B-1 [crash]
"""
import os
import sys

from . import ledger

booking, crash = sys.argv[1], len(sys.argv) > 2
print("taking the deposit")
ledger.charge(booking, "deposit", 300.0)
if crash:
    print("...and the server restarts")
    os._exit(1)
print("reserving the kitchen")
ledger.reserve(booking, "2026-06-20")
print("sending the reminder")
ledger.email(booking, "Reminder: your event")
print("charging the balance")
ledger.charge(booking, "balance", 1500.0)
print("done")
