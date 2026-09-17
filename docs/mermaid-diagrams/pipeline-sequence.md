# Current pipeline sequence

Based on the current implementation: GPS and orbit processing, stage skipping and `--from`, the
NodeODM engine with its feature-quality floor and failure handling, and the postprocess ground
trim that stands the ground at Y=0.

```mermaid
sequenceDiagram
    actor User
    participant CLI as main.py
    participant Settings as settings.py
    participant Pipeline as pipeline.py
    participant Stages as stages.py
    participant Photos as photos.py
    participant Geometry as orbit.py / geometry.py
    participant Ground as ground.py
    participant Engine as nodeodm.py NodeODMEngine
    participant Node as NodeODM node
    participant Disk as Filesystem

    User->>CLI: realityforge run SCAN [--from STAGE]
    CLI->>Settings: find_repo_root(cwd) and load_repo_settings(root)
    Settings-->>CLI: Repo settings (data, work, viewer assets, node URL)
    CLI->>Pipeline: run_pipeline(scan, repo, engine, from_stage)

    break --from names an unknown stage
        Pipeline-->>CLI: PipelineError listing the valid stages
        CLI-->>User: Error message and exit code 1
    end

    Pipeline->>Settings: load_scan_settings(scan_dir)
    Settings-->>Pipeline: Scan settings (clip_fraction, clipping, mesh_size, quality)

    opt --from STAGE supplied
        Pipeline->>Disk: Delete that stage's output folder and every later one
    end

    loop ingest → reconstruct → postprocess → export
        Pipeline->>Disk: Check the stage's done marker
        alt Marker exists
            Pipeline->>Pipeline: Log "done, skipped"
        else Stage pending
            Pipeline->>Disk: Delete any half-written output of the stage

            alt ingest
                Pipeline->>Stages: ingest(scan, scan_dir, settings, output)
                loop Each file in the scan folder
                    Stages->>Photos: read_photo(path)
                    Photos->>Disk: Verify JPEG/PNG, read EXIF GPS
                    Photos-->>Stages: Photo with optional position, or None
                end
                break No readable photos
                    Stages-->>CLI: PipelineError via the pipeline
                    CLI-->>User: Error message and exit code 1
                end
                opt At least 3 photos carry GPS
                    Stages->>Geometry: fit_orbit(positions)
                    Geometry->>Geometry: Project to a local metre plane, least-squares circle
                    Geometry-->>Stages: Orbit (centre in degrees, radius in metres)
                end
                alt Orbit exists and clipping enabled
                    Stages->>Geometry: boundary_geojson(orbit, clip_fraction)
                    Geometry-->>Stages: 64-vertex circle of radius × clip_fraction
                    Stages->>Disk: Write boundary.geojson
                else No GPS, too few GPS photos, or clipping disabled
                    Stages->>Stages: Log a warning that clipping is skipped
                end
                Stages->>Disk: Write manifest.json via manifest.py (photos, GPS count, orbit, boundary name)

            else reconstruct
                Pipeline->>Stages: reconstruct(engine, scan_dir, settings, ingest output, output)
                Stages->>Disk: Read manifest.json via manifest.py for the photo list and the boundary name
                Stages->>Engine: reconstruct(request(scan, photos, boundary_path, settings), output, progress)
                Engine->>Engine: task_options(settings, boundary)
                Note right of Engine: feature-quality = max(quality, high),<br/>pc-quality = quality, mesh-size,<br/>single material, no orthophoto/report,<br/>3D mesh, boundary inline (ADR 0001)
                break Unknown quality level
                    Engine-->>CLI: EngineError naming the valid levels
                    CLI-->>User: Error message and exit code 1
                end
                Engine->>Node: GET /info
                break Node unreachable
                    Engine-->>CLI: EngineError naming "docker compose up -d"
                    CLI-->>User: Error message and exit code 1
                end
                Engine->>Node: Upload photos, create task (progress at every 10%)
                Engine->>Disk: Write nodeodm_task.json (node URL, task uuid, options)
                loop Poll every 5 s until completed, failed or cancelled
                    Engine->>Node: Task status and progress
                    Engine->>Stages: Report on status change and every 60 s heartbeat
                end
                break Ctrl-C while waiting
                    Engine->>Node: Cancel the task
                    Engine-->>User: KeyboardInterrupt propagates
                end
                break Task failed on the node
                    Engine->>Node: Fetch the task's console output
                    Engine->>Disk: Write nodeodm_output.txt next to the task record
                    Engine-->>CLI: EngineError with the node's reason and the log path
                    CLI-->>User: Error message and exit code 1
                end
                Engine->>Node: Download all task assets (progress at every 10%)
                Engine->>Disk: Extract odm_texturing (OBJ, MTL, texture), odm_georeferencing, logs
                Engine-->>Stages: Output directory

            else postprocess
                Pipeline->>Stages: postprocess(reconstruct output, ingest output, glb path)
                Stages->>Disk: Read the orbit from manifest.json via manifest.py
                Stages->>Disk: Find the first *.obj via engine_output.py, load it with trimesh (materials and texture)
                Stages->>Stages: Keep the mesh geometries, concatenate if more than one
                Stages->>Ground: trim_to_ground(mesh)
                Ground->>Ground: ground_level: footprint-weighted mean height of the 0.5 m band holding the most horizontal footprint
                Ground->>Ground: Drop faces lying entirely 1 m or more below it (ADR 0002)
                Ground-->>Stages: Ground height in the engine frame
                alt Orbit exists
                    Stages->>Disk: Read odm_georeferencing_model_geo.txt via engine_output.py (UTM zone and offsets)
                    Stages->>Geometry: Georeference.local_position(orbit centre)
                    Geometry-->>Stages: East and north of the orbit centre in the engine frame
                else No orbit
                    Stages->>Stages: Use the bounding-box horizontal centre
                end
                Stages->>Stages: Translate so the centre is at X=0, Y=0 and the ground at Z=0
                Stages->>Stages: Rotate Z-up to Y-up
                Stages->>Disk: Write SCAN.glb with the texture embedded

            else export
                Pipeline->>Stages: export(glb path, viewer assets dir, output)
                Stages->>Disk: Copy SCAN.glb into godot/viewer/assets
                Stages->>Disk: Write export.json with the destination
            end

            Stages-->>Pipeline: Stage result
            Pipeline->>Disk: Write the stage's done marker with a UTC timestamp
        end
    end

    Pipeline-->>CLI: Path of the exported GLB
    CLI-->>User: Exit code 0
```

## Status command

```mermaid
sequenceDiagram
    actor User
    participant CLI as main.py
    participant Settings as settings.py
    participant Pipeline as pipeline.py
    participant Disk as Filesystem

    User->>CLI: realityforge status SCAN
    CLI->>Settings: find_repo_root(cwd) and load_repo_settings(root)
    Settings-->>CLI: Repo settings
    CLI->>Pipeline: stage_status(scan, repo)
    loop ingest → reconstruct → postprocess → export
        Pipeline->>Disk: Is work/SCAN/STAGE/done a file?
    end
    Pipeline-->>CLI: (stage, "done" or "pending") for each stage
    CLI-->>User: One line per stage, exit code 0
```

## Notes

- `NodeODMEngine` needs a running NodeODM node; tests use `FakeEngine`, which copies a fixture
  mesh into the reconstruct output and records the photos, settings and boundary it was handed.
- The engine is built only for `run`, and pyodm and trimesh are imported inside the functions
  that need them, so `status` and a run that skips every stage stay fast.
- The postprocess ground trim runs on every scan, clipped or not, and the ground level found
  there is the vertical origin: the structure's base stands on Y=0 while a sloping disc dips
  below it. See ADR 0002 for the limits of the heuristic.
- The diagram shows the error paths that have their own handling. Any other `PipelineError`
  or `EngineError` is caught by the CLI the same way: an error message on stderr and exit
  code 1. A failed stage receives no `done` marker, so the next `run` redoes it.
