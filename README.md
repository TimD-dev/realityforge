# RealityForge

RealityForge turns drone photos of a structure into a textured 3D model for Godot. It uses GPS from the photos to limit what NodeODM reconstructs and exports the result as a GLB at real-world scale.

```text
Drone photos → GPS boundary → NodeODM mesh → Trim and align → GLB in Godot
```

## The tower scan

I scanned a stone tower with 104 photos from a DJI Mini 4 Pro. The model keeps the path and trees around the tower. The tower measures 14.7 m in Godot and 15 m in real life.

![Four drone photos of the stone tower next to the reconstructed 3D model in Godot](docs/images/tower-scan.png)

Open `godot/viewer/project.godot` and run the main scene to see the bundled tower.

## Local run

From the repo root, with the photos in `data/tower_001/`:

```sh
docker compose up -d
uv run python -m realityforge tower_001
```

Exports go to `godot/viewer/assets/`. Add `--from postprocess` to redo the GLB without rebuilding the mesh.

## Dev checks

```sh
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest
```
