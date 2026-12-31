"""Geodesic distances on the WGS84 ellipsoid for lon/lat data (pure Python + shapely; no database, no network).

 * `vincenty_inverse_m`: Vincenty's inverse formula (WGS84). Raises GeodesyError if it does not converge: there is NO silent fallback.
 * `distance_to_geometry_m(lat, lon, geom)`: distance from a point to a lon/lat geometry. The NEAREST POINT is searched in a local scaled plane
   (x = (lon - lon0) * cos(lat0), y = lat - lat0), then the distance to that point is computed on the ellipsoid. Consequences, documented, not hidden:
     - polygon edges are treated as straight lines in lon/lat (the convention of GeoJSON / the source files), not as geodesics;
     - the choice of the nearest point can be wrong only when two candidate points are within a few percent of each other in distance (anisotropy of the local plane
       is below 1/cos(lat) - 1 = 2% for |lat| <= 11 degrees, the extent of Indonesia); the REPORTED distance is always a true ellipsoidal distance to a real point of the geometry,
       so it can only over-estimate the minimum, by at most that few percent.
 * Geometries crossing the antimeridian are NOT supported (Indonesia has none)."""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import Point
from shapely.ops import nearest_points

A = 6378137.0
F = 1 / 298.257223563
B = A * (1 - F)


class GeodesyError(RuntimeError):
    pass


def vincenty_inverse_m(lat1: float, lon1: float, lat2: float, lon2: float, *, max_iter: int = 200, tol: float = 1e-12) -> float:
    if lat1 == lat2 and lon1 == lon2:
        return 0.0
    u1 = math.atan((1 - F) * math.tan(math.radians(lat1)))
    u2 = math.atan((1 - F) * math.tan(math.radians(lat2)))
    L = math.radians(lon2 - lon1)
    lam = L
    sin_u1, cos_u1, sin_u2, cos_u2 = math.sin(u1), math.cos(u1), math.sin(u2), math.cos(u2)
    for _ in range(max_iter):
        sin_lam, cos_lam = math.sin(lam), math.cos(lam)
        sin_sigma = math.hypot(cos_u2 * sin_lam, cos_u1 * sin_u2 - sin_u1 * cos_u2 * cos_lam)
        if sin_sigma == 0.0:
            return 0.0
        cos_sigma = sin_u1 * sin_u2 + cos_u1 * cos_u2 * cos_lam
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = cos_u1 * cos_u2 * sin_lam / sin_sigma
        cos_sq_alpha = 1 - sin_alpha ** 2
        cos_2sm = cos_sigma - 2 * sin_u1 * sin_u2 / cos_sq_alpha if cos_sq_alpha != 0 else 0.0
        c = F / 16 * cos_sq_alpha * (4 + F * (4 - 3 * cos_sq_alpha))
        lam_prev = lam
        lam = L + (1 - c) * F * sin_alpha * (sigma + c * sin_sigma * (cos_2sm + c * cos_sigma * (-1 + 2 * cos_2sm ** 2)))
        if abs(lam - lam_prev) < tol:
            break
    else:
        raise GeodesyError("Vincenty inverse did not converge (nearly antipodal points?)")
    u_sq = cos_sq_alpha * (A ** 2 - B ** 2) / B ** 2
    k1 = (math.sqrt(1 + u_sq) - 1) / (math.sqrt(1 + u_sq) + 1)
    big_a = (1 + k1 ** 2 / 4) / (1 - k1)
    big_b = k1 * (1 - 3 * k1 ** 2 / 8)
    d_sigma = big_b * sin_sigma * (cos_2sm + big_b / 4 * (cos_sigma * (-1 + 2 * cos_2sm ** 2) - big_b / 6 * cos_2sm * (-3 + 4 * sin_sigma ** 2) * (-3 + 4 * cos_2sm ** 2)))
    return B * big_a * (sigma - d_sigma)


def planar_distance_deg(lat: float, lon: float, geom) -> float:
    """Plain lon/lat degree distance (cheap, used only to rank candidates, never reported)."""
    return float(shapely.distance(geom, Point(lon, lat)))


def distance_to_geometry_m(lat: float, lon: float, geom) -> float:
    """Metres from the point to the nearest point of `geom` (0.0 when the point is covered). See the module docstring for the method and its limits."""
    pt = Point(lon, lat)
    if geom.is_empty:
        return math.inf
    if geom.covers(pt):
        return 0.0
    k = math.cos(math.radians(lat))

    def fwd(c):
        out = np.array(c, dtype=float, copy=True)
        out[:, 0] = (out[:, 0] - lon) * k
        out[:, 1] = out[:, 1] - lat
        return out

    g = shapely.transform(geom, fwd)
    _, near = nearest_points(Point(0.0, 0.0), g)
    nlon = near.x / k + lon
    nlat = near.y + lat
    return vincenty_inverse_m(lat, lon, nlat, nlon)
