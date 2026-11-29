# Fixture provenance

All symbols, orders, execution IDs, quantities and prices here are hand-authored synthetic examples for this repository. There is one simulated USD account with zero opening balances. The scenario uses no market feed, licensing entitlement, random seed or trading calendar. Input order in commands.json defines the logical timeline. Runtime audit timestamps use the host UTC clock and are excluded from golden comparisons.

The independent mock statement is cut at event 5. Buying 40 XYZ at 12,525 cents costs 501,000 cents plus 40 cents in fees. Canceling the other 60 changes neither cash nor positions. The expected demo summary includes one deliberately repeated publication and one redelivery after a lost consumer acknowledgement.
