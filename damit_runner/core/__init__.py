"""The Runner's core. Boann (the flood engine and the terrain conditioner) is vendored once, byte-
identical, at damit_runner/boann (pinned by damit_runner/BOANN.lock; core/metalflood and
core/metalterrain here are shims onto it). The one thing Boann used to reach up into this folder
for is lent to it here, imported only when used: the depression-fill oracle
(core/terrain.priority_flood). See damit_runner/boann/hydro/host.py. Boann 8.8.0 retired its
sub-grid channel solver, so the channel builder it borrowed from core/sgc is gone; core/sgc stays
for LISFLOOD-FP's own sub-grid channels (DamIT's default curve, Bieger 2015)."""


def _priority_flood(dem):
    from .terrain import priority_flood
    return priority_flood(dem)


def _lend_to_boann():
    try:
        from ..boann.hydro import host
    except ImportError:            # core/ loaded outside the plugin package: Boann runs without a host
        return
    host.register("priority_flood", _priority_flood)


_lend_to_boann()
