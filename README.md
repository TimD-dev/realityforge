# RealityForge

Drone photos of a structure in, a Godot-ready GLB out. A scan is a folder of photos from one
orbit around the structure; the pipeline fits the orbit, reconstructs a textured mesh on a
NodeODM node, stands the mesh Y-up on the orbit centre and drops the GLB into the Godot viewer.

## Setup

Needs Python 3.11 or later with [uv](https://docs.astral.sh/uv/), Docker Desktop for the
reconstruction node, and Godot 4.6 for the viewer.

```
uv sync
```

## From SD card to Godot

### 1. Folder layout

```
RealityForge/
├── realityforge.toml        optional repo settings, see below
├── data/
│   └── tower_001/           one scan: the photos of one orbit
│       ├── DJI_0061.JPG
│       ├── ...
│       └── scan.toml        optional per-scan settings, see below
├── work/
│   └── tower_001/           pipeline output, one folder per stage
│       ├── ingest/          manifest.json, boundary.geojson
│       ├── reconstruct/     the full NodeODM task output
│       ├── postprocess/     tower_001.glb
│       └── export/          export.json, where the GLB went
└── godot/viewer/
    └── assets/              every exported GLB lands here
```

Copy the JPEGs of one orbit from the SD card into `data/<scan>/`. The folder name is the scan
name and names the GLB. Only JPEG and PNG files are read; anything else in the folder is
ignored. `data/` and `work/` are gitignored, as is the viewer's assets folder.

### 2. Start the node

Reconstruction runs on [NodeODM](https://github.com/OpenDroneMap/NodeODM) in Docker. With Docker
Desktop running, start the node from the repo root:

```
docker compose up -d
```

The first start pulls the image, which takes a while. The node listens on
http://localhost:3000, the default `nodeodm_url` in the repo settings. Task data is kept in the
named volume `nodeodm-data`, so `docker compose down` followed by `up` keeps it. A run against a
stopped node fails before uploading anything and repeats the command above.

Docker Desktop caps the memory its Linux VM can use, and a large scan can exhaust that cap:
the task then fails with an out-of-memory error in its console output. Raise the limit under
Settings, Resources, Memory in Docker Desktop (or in `.wslconfig` on Windows) and restart it.

### 3. Run the scan

```
uv run realityforge run tower_001
```

This runs the four stages in order and prints progress while the node reconstructs:

| Stage | What it does | Output in `work/<scan>/` |
| --- | --- | --- |
| ingest | Checks the photos, reads the camera GPS from their EXIF, fits the orbit, writes the clip boundary | `ingest/manifest.json`, `ingest/boundary.geojson` |
| reconstruct | Uploads the photos and the boundary to the node, waits, downloads everything the node produced | `reconstruct/odm_texturing/*.obj` and the rest of the task output |
| postprocess | Drops the curtain the engine hangs below the ground disc, stands the textured OBJ on the origin, Y-up, and writes one GLB with the texture embedded | `postprocess/<scan>.glb` |
| export | Copies the GLB into the viewer's assets folder | `export/export.json` |

Reconstruction is the slow stage: on a 16-core CPU-only machine the 104-photo tower scan takes
about 50 minutes at the default settings. Progress lines report the upload, the node's status
with the time elapsed, and the download. If the task fails on the node, the
node's console output is saved to `work/<scan>/reconstruct/nodeodm_output.txt` and the error
names it.

Without GPS in the photos (phone photos, say) the run still produces a GLB, but logs a warning
that clipping was skipped, and the asset keeps its surroundings with the origin at the bottom
centre of its bounding box.

### 4. Rerun from a stage

Every stage writes a `done` marker when it finishes, and a later `run` skips stages that have
one. To see what a run would do:

```
uv run realityforge status tower_001
```

To redo a stage and everything after it, for example after changing the post-processing or a
setting that only affects it:

```
uv run realityforge run tower_001 --from postprocess
```

That discards the output of `postprocess` and `export` and reruns them, reusing the
reconstruction. A change to `clip_fraction`, `mesh_size` or `quality` changes what the node is
asked to do, so it needs `--from ingest` (or `--from reconstruct`) and a fresh reconstruction.
The full NodeODM output stays in `work/<scan>/reconstruct/`, including the point cloud under
`odm_georeferencing/`, for when a clip radius looks wrong and you want to see why.

### 5. Open the viewer

Open `godot/viewer/project.godot` in Godot 4.6. Godot imports every GLB it finds under
`assets/`; the first import of a big asset takes a moment, and Godot writes the extracted
texture next to the GLB as `assets/<scan>_0.png`. Then, with the main scene open, drag
`assets/<scan>.glb` from the FileSystem dock into the 3D viewport or onto the scene root.

The asset arrives standing at the origin: the ground is at Y=0, the orbit centre is at X=0,
Z=0, and one unit is one metre, so a five-metre tower is five metres tall. Where the ground
slopes away from the structure, the disc dips below Y=0 on its downhill side, and the rim
may carry a short sliver of the curtain postprocess trims off (see `docs/adr/0002`). The
scene has
a directional light, a sky environment and a free-fly camera: hold the left or right mouse
button to look, WASD to move, Space up, Ctrl down, Shift to move faster, scroll to change the
speed, Escape to release the mouse.

When you rerun a scan, Godot picks up the replaced GLB on its next focus and reimports it; an
asset already placed in the scene updates in place.

## Settings reference

Both files are optional, and so is every field in them: an absent file or field means the
default. Parsing is standard TOML.

### Scan settings: `data/<scan>/scan.toml`

| Field | Default | Meaning |
| --- | --- | --- |
| `clip_fraction` | `0.5` | Radius of the clip boundary as a fraction of the fitted orbit radius. The boundary is a circle around the orbit centre; only what lies inside it is reconstructed, which is how the sparse scenery behind the structure is dropped and the ground disc under it is kept. A drone orbiting at 45 m reconstructs a 22.5 m disc. |
| `clipping` | `true` | Set to `false` to reconstruct everything the photos cover, even when the orbit fit would allow a boundary. |
| `mesh_size` | `200000` | Face budget of the reconstructed mesh, passed to the node as `mesh-size`. Lower for a scattered prop, higher for a hero asset. |
| `quality` | `"medium"` | Point cloud quality on the node: `lowest`, `low`, `medium`, `high` or `ultra`. Higher is slower and needs more memory. Feature extraction runs at this level too, but never below `high`: lower feature levels let the camera solution drift on the tower scan, see `docs/adr/0001`. |

Example:

```toml
clip_fraction = 0.4
mesh_size = 100000
quality = "high"
```

### Repo settings: `realityforge.toml` at the repo root

| Field | Default | Meaning |
| --- | --- | --- |
| `nodeodm_url` | `"http://localhost:3000"` | The NodeODM node reconstruct talks to. Point it at another machine's node to reconstruct there. |
| `data_dir` | `"data"` | Where scans live. Relative paths resolve against the repo root. |
| `work_dir` | `"work"` | Where stage output goes. |
| `viewer_assets_dir` | `"godot/viewer/assets"` | Where export copies the GLB. |

The repo root is the nearest folder above the current one holding `realityforge.toml`,
`pyproject.toml` or `.git`, so the commands work from any folder inside the repo.

Defaults that changed after a run on the tower scan, and why, are recorded in `docs/adr/`.

## The tower scan

`tower_001` is 104 photos of a stone tower from a DJI Mini 4 Pro at 35 m, gimbal 45° down. The
flight is four straight legs through the tower with a fixed heading rather than a circle, so
half the photos show only the field beyond it. The circle fit still puts its centre on the
tower, since the legs are symmetric about it, but the fitted radius (45 m) is the mean camera
distance rather than an orbit radius; the default clip fraction gives a 22 m disc around the
tower that holds the tower, its path and the trees beside it. The reconstructed tower stands
14.7 m from the ground at its base to its top. The real tower's height is not recorded here
yet; fill it in from a survey or a tape to close the height check of the v1 definition of done.

## Tests

```
uv run pytest
uv run pytest --nodeodm
```

The default run needs neither Docker nor the network. It includes headless checks of the
viewer project when a Godot binary is found (`GODOT_BIN`, `godot` on `PATH`, or a default
Windows install), and skips them otherwise. `--nodeodm` adds one integration test that
reconstructs a subset of the tower photos on the running node; it skips itself when the tower
photos are not on disk.
