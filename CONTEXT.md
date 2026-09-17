# RealityForge

A personal command-line tool that turns the photos of one drone orbit around a structure into a
game-ready GLB of that structure, standing on the origin at real scale, inside a viewer Godot
project.

## Language

### The pipeline

**Scan**:
One capture of one subject, identified by the name of its folder under the data directory.
_Avoid_: Dataset, project, capture

**Stage**:
One step of the pipeline. Four in order: ingest, reconstruct, postprocess, export.
_Avoid_: Step, phase, task

**Work folder**:
The per-scan directory where every stage writes its output, one subfolder per stage.
_Avoid_: Cache, build folder, output folder

**Done marker**:
The file a stage leaves in its output subfolder when it has finished, so a half-written output from a crash is never mistaken for a finished one.
_Avoid_: Sentinel, completion file, lock

**Manifest**:
What ingest found in a scan: which photos it accepted, how many carried GPS, the orbit, and whether a boundary was written.
_Avoid_: Metadata, index

**Engine**:
The component that turns a scan's photos plus an optional boundary into a textured mesh. One implementation in v1, NodeODM.
_Avoid_: Backend, reconstructor, ODM

**Reconstruction request**:
What one scan asks the engine for: its photos, its boundary if it is clipped, and its scan settings.
_Avoid_: Job, task

**Task record**:
The note the NodeODM engine leaves in the reconstruct output naming the node and the task it ran there, with the options submitted.
_Avoid_: Job file, receipt

**Viewer project**:
The Godot project inside the repo that receives every exported asset.
_Avoid_: Sandbox, demo project

### The orbit and the clip

**Orbit**:
The circle fitted to the camera positions of a scan. Has a centre and a radius.
_Avoid_: Flight path, circle, ring

**Boundary**:
The polygon handed to the engine that limits what it reconstructs. Derived from the orbit and the clip fraction.
_Avoid_: Mask, crop, region of interest, clip polygon

**Clip fraction**:
The share of the orbit radius the boundary reaches out to. A scan's one number for how tight the clip is.
_Avoid_: Clip radius, crop factor

**Local plane**:
A flat east/north metre grid tangent to the earth at one latitude and longitude, on which the orbit is fitted.
_Avoid_: Projection, tangent plane, local frame

**Georeference**:
The engine's own local frame: the UTM zone and the easting and northing it subtracted so its mesh sits near zero.
_Avoid_: Offset, origin file, geo transform

### The ground

**Ground level**:
The height postprocess takes as the ground of a reconstructed surface: where the largest horizontal footprint lies. Y=0 in the exported asset.
_Avoid_: Floor, base, lowest point, zero

**Ground disc**:
The patch of terrain inside the boundary that the asset keeps standing on.
_Avoid_: Terrain, base plate, floor

**Curtain**:
The surface the engine hangs from the rim of the ground disc to close the clipped point cloud. Postprocess drops it.
_Avoid_: Skirt, wall, rim, apron
