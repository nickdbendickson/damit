"""Synthetic ground for the pond rule (core/ponds.py): valley dams with round to very long reservoirs.
From DamSafety Screening tests/_pond_shapes.py, without the shapes no dam holds. Used by test_ponds.py.

Every maker returns (dem, water, other): metres, `water` / `other` boolean (`other` may be None).
`az` turns the whole scene (degrees clockwise from north). Pure numpy / scipy, no QGIS."""
import math

import numpy as np
from scipy import ndimage as ndi

AZIMUTHS = (0.0, 11.0, 22.5, 34.0, 45.0, 101.0, 180.0, 236.0, 303.0)


def _axes(box, az, cell):
    """(u, v): metres along `az` and to its right, on a north-up grid that holds the turned box
    (u0, u1, v0, v1)."""
    a = math.radians(az)
    su, cu = math.sin(a), math.cos(a)
    cor = [(u * su + v * cu, u * cu - v * su) for u in box[:2] for v in box[2:]]
    x0, x1 = min(c[0] for c in cor), max(c[0] for c in cor)
    y0, y1 = min(c[1] for c in cor), max(c[1] for c in cor)
    x = np.arange(x0 + cell / 2, x1, cell)
    y = np.arange(y1 - cell / 2, y0, -cell)
    X, Y = np.meshgrid(x, y)
    return X * su + Y * cu, X * cu - Y * su


def _finish(z, water, noise, seed, other=None):
    if noise:                                           # LiDAR noise on the ground, not on flat water
        n = np.random.default_rng(seed).normal(0.0, noise, z.shape)
        wet = water if other is None else water | other
        z = np.where(wet, z, z + n)
    return z, water, other


def _body(z, pool, seed_mask):
    """The connected part of z < pool that touches seed_mask."""
    lab, _ = ndi.label(z < pool)
    ids = np.unique(lab[seed_mask & (z < pool)])
    return np.isin(lab, ids[ids > 0])


def width_at_dam(h, side, floor=10.0, fb=1.0):
    """Width of the pool along the dam of valley_dam."""
    return floor + 2.0 * (h - fb) / side


def valley_dam(h=4.0, aspect=5.0, side=0.15, az=0.0, cell=2.0, floor=10.0, fb=1.0, face=2.5, crest_w=4.0,
               bend=0.0, noise=0.0, seed=1, pad=80.0):
    """A dam `h` m high across a valley with sides rising `side` m per m; freeboard `fb`; the pool is
    `aspect` times longer than it is wide at the dam. `face`: run per 1 of rise of the dam's faces.
    `bend`: sideways swing of the valley (m) over the pool's length. az = the way the valley falls."""
    w = width_at_dam(h, side, floor, fb)
    length = aspect * w
    reach = w / 2 + fb / side + abs(bend) + pad
    u, v = _axes((-length - pad, pad + h * face + 20.0, -reach, reach), az, cell)
    v = v - bend * np.sin(np.pi * np.clip(-u / length, 0.0, 1.2))      # straight at the dam's own line
    bed = 100.0 - u * (h - fb) / length
    ground = bed + side * np.maximum(np.abs(v) - floor / 2, 0.0)
    pool, crest = 100.0 + h - fb, 100.0 + h
    dam = crest - np.maximum(np.abs(u) - crest_w / 2, 0.0) / face
    z = np.maximum(ground, dam)
    water = _body(z, pool, (np.abs(v) < floor / 2 + cell) & (u < 0) & (u > -length / 2))
    z = np.where(water, pool, z)
    return _finish(z, water, noise, seed)
