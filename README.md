# RealityForge

Drone photos of a structure in, a Godot-ready GLB out. A scan is a folder of photos from one
orbit around the structure; the pipeline fits the orbit, reconstructs a textured mesh on a
NodeODM node, stands the mesh Y-up on the orbit centre and drops the GLB into the Godot viewer.

## Setup

```
uv sync
```

Scans live under `data/<scan>/`, pipeline output under `work/<scan>/`. Both are ignored by git.
Per-scan settings go in `data/<scan>/scan.toml`; see `ScanSettings` in `src/realityforge/settings.py`
for the fields and their defaults.

## Starting the NodeODM node

Reconstruction runs on [NodeODM](https://github.com/OpenDroneMap/NodeODM) in Docker. With Docker
Desktop running, start the node from the repo root:

```
docker compose up -d
```

The first start pulls the image, which takes a while. The node listens on
http://localhost:3000, the default `nodeodm_url` in the repo settings; set `nodeodm_url` in a
`realityforge.toml` at the repo root to use a node elsewhere. Task data is kept in the named
volume `nodeodm-data`, so `docker compose down` followed by `up` keeps it. A run against a
stopped node fails before uploading anything and repeats the command above.

Docker Desktop caps the memory its Linux VM can use, and a large scan can exhaust that cap:
the task then fails with an out-of-memory error in its console output. Raise the limit under
Settings, Resources, Memory in Docker Desktop (or in `.wslconfig` on Windows) and restart it.

## Running a scan

```
uv run realityforge run tower_001
uv run realityforge status tower_001
uv run realityforge run tower_001 --from postprocess
```

`run` executes ingest, reconstruct, postprocess and export, skipping stages already done;
`--from` discards a stage's output and everything after it so those stages rerun. Progress is
printed while the node reconstructs, which takes minutes to hours depending on the scan and
the quality setting.

## Tests

```
uv run pytest
uv run pytest --nodeodm
```

The default run needs neither Docker nor the network. `--nodeodm` adds one integration test
that reconstructs a subset of the tower photos on the running node; it skips itself when the
tower photos are not on disk.
