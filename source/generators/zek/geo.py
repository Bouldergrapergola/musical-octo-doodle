"""Hard-surface geometry primitives built on bmesh.

Every primitive returns a standalone BMesh with outward-facing winding. Pieces are
appended to a Part, which becomes one Blender object with a meaningful pivot.
Faces that would be hidden against a mounting surface are omitted or carved away,
so assets carry no internal geometry.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

BIG = 1.0e3

_BOX_FACES = {
    "x-": ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)),
    "x+": ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)),
    "y-": ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)),
    "y+": ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),
    "z-": ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)),
    "z+": ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
}


def _edge_axis(edge):
    delta = edge.verts[1].co - edge.verts[0].co
    return "xyz"[max(range(3), key=lambda i: abs(delta[i]))]


def _perpendicular_basis(axis):
    axis = axis.normalized()
    helper = Vector((1, 0, 0)) if abs(axis.x) < 0.9 else Vector((0, 1, 0))
    b1 = (helper - axis * helper.dot(axis)).normalized()
    b2 = axis.cross(b1)
    return axis, b1, b2


def _as_vector(axis):
    if isinstance(axis, str):
        return Vector({"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis])
    return Vector(axis)


def box(lo, hi, mat, chamfer=0.0, omit=(), chamfer_axes="xyz"):
    """Axis-aligned box. `omit` lists faces ("x-", "z+", ...) hidden against a surface.

    Only edges between two existing faces and parallel to `chamfer_axes` are chamfered.
    """
    lo, hi = [min(a, b) for a, b in zip(lo, hi)], [max(a, b) for a, b in zip(lo, hi)]
    bm = bmesh.new()
    span = (lo, hi)
    corners = {
        (ix, iy, iz): bm.verts.new((span[ix][0], span[iy][1], span[iz][2]))
        for ix in (0, 1) for iy in (0, 1) for iz in (0, 1)
    }
    for key, indices in _BOX_FACES.items():
        if key in omit:
            continue
        face = bm.faces.new([corners[i] for i in indices])
        face.material_index = mat
    if chamfer > 0.0:
        edges = [e for e in bm.edges if len(e.link_faces) == 2 and _edge_axis(e) in chamfer_axes]
        bmesh.ops.bevel(bm, geom=edges, offset=chamfer, offset_type="OFFSET", segments=1,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
        # The bevel operator does not reliably inherit materials for the faces it creates.
        for face in bm.faces:
            face.material_index = mat
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    return bm


def band_profile(z0, z1, thickness, chamfer):
    """Flat-bar cross-section for sweep_rect: (outward offset, height) pairs."""
    return [(0.0, z0), (thickness - chamfer, z0), (thickness, z0 + chamfer),
            (thickness, z1 - chamfer), (thickness - chamfer, z1), (0.0, z1)]


def sweep_rect(hx, hy, profile, mat, mats=None, cap_start=None, cap_end=None, center=(0.0, 0.0)):
    """Sweep a (radial offset, z) profile around a rectangle of half extents hx, hy.

    A profile running out, up, then back in produces outward-facing walls. Corners are
    mitred. cap_start / cap_end close the first / last ring with a face pointing "up" or "down".
    """
    bm = bmesh.new()
    signs = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    rings = [[bm.verts.new((center[0] + sx * (hx + r), center[1] + sy * (hy + r), z))
              for sx, sy in signs] for r, z in profile]
    for i in range(len(rings) - 1):
        for k in range(4):
            face = bm.faces.new((rings[i][k], rings[i][(k + 1) % 4],
                                 rings[i + 1][(k + 1) % 4], rings[i + 1][k]))
            face.material_index = mats[i] if mats else mat
    for ring, direction in ((rings[0], cap_start), (rings[-1], cap_end)):
        if direction:
            face = bm.faces.new(ring if direction == "up" else ring[::-1])
            face.material_index = mat
    return bm


def pressed_panel(origin, u, v, width, height, mat, pans=(), slope=0.014, depth=0.008):
    """Sheet-metal rectangle with stamped recessed pans.

    origin is the lower-left corner, u and v are unit vectors and u x v is the outward
    normal. Each pan is (u0, v0, u1, v1) in metres. The sheet is split on the pan grid
    lines so there are no T-junctions.
    """
    origin, u, v = Vector(origin), Vector(u).normalized(), Vector(v).normalized()
    normal = u.cross(v)
    bm = bmesh.new()

    def point(a, b, d=0.0):
        return origin + u * a + v * b - normal * d

    def quad(points):
        face = bm.faces.new([bm.verts.new(p) for p in points])
        face.material_index = mat

    us = sorted({0.0, width, *[p[0] for p in pans], *[p[2] for p in pans]})
    vs = sorted({0.0, height, *[p[1] for p in pans], *[p[3] for p in pans]})
    for i in range(len(us) - 1):
        for j in range(len(vs) - 1):
            cu, cv = (us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2
            if any(p[0] < cu < p[2] and p[1] < cv < p[3] for p in pans):
                continue
            quad([point(us[i], vs[j]), point(us[i + 1], vs[j]),
                  point(us[i + 1], vs[j + 1]), point(us[i], vs[j + 1])])
    for u0, v0, u1, v1 in pans:
        outer = [point(u0, v0), point(u1, v0), point(u1, v1), point(u0, v1)]
        inner = [point(u0 + slope, v0 + slope, depth), point(u1 - slope, v0 + slope, depth),
                 point(u1 - slope, v1 - slope, depth), point(u0 + slope, v1 - slope, depth)]
        for k in range(4):
            quad([outer[k], outer[(k + 1) % 4], inner[(k + 1) % 4], inner[k]])
        quad(inner)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    return bm


def _ring(bm, center, b1, b2, radius, sides, phase):
    return [bm.verts.new(center + radius * (math.cos(phase + 2 * math.pi * k / sides) * b1
                                            + math.sin(phase + 2 * math.pi * k / sides) * b2))
            for k in range(sides)]


def _skin(bm, rings, mat, smooth, cap_start, cap_end):
    sides = len(rings[0])
    for i in range(len(rings) - 1):
        for k in range(sides):
            face = bm.faces.new((rings[i][k], rings[i][(k + 1) % sides],
                                 rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
            face.material_index = mat
            face.smooth = smooth
    caps = []
    if cap_start:
        caps.append(bm.faces.new(rings[0][::-1]))
    if cap_end:
        caps.append(bm.faces.new(rings[-1]))
    for cap in caps:
        cap.material_index = mat
        for edge in cap.edges:
            edge.smooth = False


def prism(center, axis, radius, length, sides, mat, smooth=False, cap_start=True, cap_end=True,
          phase=0.0):
    """N-sided cylinder centred on `center`, extruded along `axis` ("x"/"y"/"z" or a vector)."""
    axis, b1, b2 = _perpendicular_basis(_as_vector(axis))
    center = Vector(center)
    bm = bmesh.new()
    rings = [_ring(bm, center + axis * (sign * length / 2), b1, b2, radius, sides, phase)
             for sign in (-1, 1)]
    _skin(bm, rings, mat, smooth, cap_start, cap_end)
    return bm


def tube(points, radius, sides, mat, smooth=True, cap_ends=True, phase=0.0):
    """Round bar swept along a polyline. Split each bend into two 45 degree turns."""
    pts = [Vector(p) for p in points]
    tangents = []
    for i in range(len(pts)):
        if i == 0:
            tangent = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tangent = pts[-1] - pts[-2]
        else:
            tangent = (pts[i] - pts[i - 1]).normalized() + (pts[i + 1] - pts[i]).normalized()
        tangents.append(tangent.normalized())
    _, b1, _ = _perpendicular_basis(tangents[0])
    bm = bmesh.new()
    rings = []
    for i, (point, tangent) in enumerate(zip(pts, tangents)):
        if i > 0:
            # Parallel transport keeps the cross-section from twisting along the path.
            b1 = tangents[i - 1].rotation_difference(tangent) @ b1
        rings.append(_ring(bm, point, b1, tangent.cross(b1), radius, sides, phase))
    _skin(bm, rings, mat, smooth, cap_ends, cap_ends)
    return bm


def carve(bm, lo, hi, eps=1e-5):
    """Remove everything inside the box lo..hi (use +-BIG for open sides).

    Used to turn an overlapping solid into a wrap plate that hugs a shell without
    leaving hidden faces inside it.
    """
    for axis in range(3):
        for value in (lo[axis], hi[axis]):
            if abs(value) >= BIG:
                continue
            plane_co, plane_no = Vector((0, 0, 0)), Vector((0, 0, 0))
            plane_co[axis], plane_no[axis] = value, 1.0
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-7,
                                   plane_co=plane_co, plane_no=plane_no)
    doomed = []
    for face in bm.faces:
        c = face.calc_center_median()
        if all(lo[i] - eps <= c[i] <= hi[i] + eps for i in range(3)):
            doomed.append(face)
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.0), verts=bm.verts[:],
                             edges=bm.edges[:], delimit={"MATERIAL"})
    return bm


def merge(*pieces):
    """Combine pieces into one BMesh and weld coincident vertices (shared shell corners)."""
    out = bmesh.new()
    for piece in pieces:
        _append(out, piece)
    bmesh.ops.remove_doubles(out, verts=out.verts[:], dist=1e-6)
    return out


def transform(bm, matrix):
    if matrix.to_3x3().determinant() <= 0:
        raise ValueError("mirroring transforms would flip face winding")
    bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts[:])
    return bm


def rotate_about(bm, axis, angle, pivot):
    pivot = Vector(pivot)
    matrix = Matrix.Translation(pivot) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-pivot)
    return transform(bm, matrix)


def side_frame(side, half_x, half_y, along=0.0, standoff=0.0):
    """Matrix placing hardware authored in a mount frame onto one side of a box shell.

    Mount frame: x runs along the surface, +y points outward, z is world up (absolute).
    """
    angle = {"back": 0.0, "front": math.pi, "right": -math.pi / 2, "left": math.pi / 2}[side]
    offset = {
        "back": (along, half_y + standoff, 0.0),
        "front": (along, -half_y - standoff, 0.0),
        "right": (half_x + standoff, along, 0.0),
        "left": (-half_x - standoff, along, 0.0),
    }[side]
    return Matrix.Translation(offset) @ Matrix.Rotation(angle, 4, "Z")


def _append(target, piece):
    mesh = bpy.data.meshes.new("_zek_piece")
    piece.to_mesh(mesh)
    piece.free()
    target.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)


class Part:
    """One object of an asset: static body, or a moving part with its pivot as origin."""

    def __init__(self, name, pivot=(0.0, 0.0, 0.0)):
        self.name = name
        self.pivot = Vector(pivot)
        self.bm = bmesh.new()

    def add(self, piece, matrix=None):
        if matrix is not None:
            transform(piece, matrix)
        _append(self.bm, piece)
        return self

    def to_object(self, name, materials, collection):
        bmesh.ops.translate(self.bm, verts=self.bm.verts[:], vec=-self.pivot)
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for material in materials:
            mesh.materials.append(material)
        obj = bpy.data.objects.new(name, mesh)
        obj.location = self.pivot
        collection.objects.link(obj)
        return obj
