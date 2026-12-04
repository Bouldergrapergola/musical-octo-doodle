"""Deterministic lattice noise evaluated at 3D positions.

Noise is sampled in object space, so patterns run continuously across UV seams.
"""
import numpy as np


def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.uint32) * np.uint32(374761393)
         + iy.astype(np.uint32) * np.uint32(668265263)
         + iz.astype(np.uint32) * np.uint32(2246822519)
         + np.uint32((seed * 3266489917) & 0xFFFFFFFF))
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    h = h ^ (h >> np.uint32(16))
    return h.astype(np.float64) / 4294967295.0


def value_noise(points, frequency, seed=0):
    """Trilinear value noise in 0..1. `frequency` is cells per metre, scalar or per axis."""
    p = np.asarray(points, dtype=np.float64) * np.asarray(frequency, dtype=np.float64) + 1000.0
    cell = np.floor(p).astype(np.int64)
    f = p - cell
    f = f * f * (3.0 - 2.0 * f)
    x, y, z = cell[:, 0], cell[:, 1], cell[:, 2]
    fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]

    def corner(dx, dy, dz):
        return _hash(x + dx, y + dy, z + dz, seed)

    x00 = corner(0, 0, 0) * (1 - fx) + corner(1, 0, 0) * fx
    x10 = corner(0, 1, 0) * (1 - fx) + corner(1, 1, 0) * fx
    x01 = corner(0, 0, 1) * (1 - fx) + corner(1, 0, 1) * fx
    x11 = corner(0, 1, 1) * (1 - fx) + corner(1, 1, 1) * fx
    return (x00 * (1 - fy) + x10 * fy) * (1 - fz) + (x01 * (1 - fy) + x11 * fy) * fz


def fbm(points, frequency, octaves=4, seed=0, gain=0.5):
    """Fractal sum of value noise, normalised to 0..1 with a mean near 0.5."""
    total, amplitude, norm = 0.0, 1.0, 0.0
    frequency = np.asarray(frequency, dtype=np.float64)
    for octave in range(octaves):
        total = total + amplitude * value_noise(points, frequency * (2.0 ** octave), seed + octave * 17)
        norm += amplitude
        amplitude *= gain
    return total / norm


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)
