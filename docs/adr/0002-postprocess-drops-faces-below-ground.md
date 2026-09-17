# Postprocess drops faces below the ground and stands the ground at Y=0

Clipping the point cloud to the boundary leaves the ground disc with an open rim, and the
engine's surface reconstruction closes it with a curtain hanging from the rim, here 6 to 13 m
down. Texturing keeps the curtain because the cameras outside the disc see it: the ground that
would occlude it was clipped away. Left in, the curtain is the asset's lowest point, so the
tower stood 6.5 m above the origin. Postprocess therefore finds the ground as the half-metre
height band holding the most horizontally projected surface, the largest flat thing in a
clipped scan, drops every face lying entirely a metre or more below it, and puts Y=0 at
that ground level rather than at the lowest vertex. The metre keeps ground that slopes across
the disc, and the ground level as origin means the structure's base stands on Y=0 while a
sloping disc and the sliver of curtain the cut leaves dip below it, by up to about a metre and
a half. The ground level is the footprint-weighted mean height of the faces in the winning
band, not the band's lower edge, so a ground anywhere inside the band comes out at its own
height. On the tower site the ground at the tower's base sits 0.1 m below Y=0, the disc as a
whole being that little higher than the patch the tower stands on.

Known limits, accepted for v1: the band width and the metre are fixed constants, not scan
settings, since one scan has not shown a need to tune them; a site falling more than a metre
across the disc loses ground on its downhill side; a flat roof wider than the clipped disc
would be taken for the ground; and the trim runs on unclipped scans too, where the engine's
surface has a rim just the same. Slicing the mesh exactly at the cut plane was rejected for
now: it would have to interpolate texture coordinates along the cut, and the sliver a
face-level cut leaves is under a metre and a half tall.
