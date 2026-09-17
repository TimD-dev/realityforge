# Current pipeline sequence

Based on the current implementation, including GPS/orbit processing, stage skipping, and `--from`.

```mermaid
sequenceDiagram
    actor User
    participant CLI as main.py
    participant Settings as settings.py
    participant Pipeline as pipeline.py
    participant Stages as stages.py
    participant Photos as photos.py
    participant Geometry as orbit.py / geometry.py
    participant Engine as NodeODMEngine
    participant Node as NodeODM node
    participant Disk as Filesystem

    User->>CLI: realityforge run SCAN [--from STAGE]
    CLI->>Settings: Find repository and load settings
    Settings-->>CLI: Repository settings
    CLI->>Pipeline: run_pipeline(scan, repo, engine, from_stage)
    Pipeline->>Settings: Load scan settings
    Settings-->>Pipeline: Scan settings with defaults

    opt --from STAGE supplied
        Pipeline->>Disk: Delete selected stage output and all later stage outputs
    end

    loop ingest → reconstruct → postprocess → export
        Pipeline->>Disk: Check stage's done marker
        alt Marker exists
            Pipeline->>Pipeline: Log and skip stage
        else Stage pending
            Pipeline->>Disk: Delete any incomplete stage output

            alt ingest
                Pipeline->>Stages: ingest(...)
                loop Each item in scan folder
                    Stages->>Photos: read_photo(path)
                    Photos->>Disk: Verify image and read EXIF GPS
                    Photos-->>Stages: Photo with optional GPS, or None
                end

                break No readable photos
                    Stages-->>CLI: PipelineError via pipeline
                    CLI-->>User: Error message and exit code 1
                end

                opt At least 3 photos with GPS
                    Stages->>Geometry: fit_orbit(positions)
                    Geometry->>Geometry: Project to metres and fit circle
                    Geometry-->>Stages: Orbit centre and radius
                end

                alt Orbit exists and clipping enabled
                    Stages->>Geometry: boundary_geojson(orbit, clip_fraction)
                    Geometry-->>Stages: Circular polygon
                    Stages->>Disk: Write boundary.geojson
                else No orbit or clipping disabled
                    Stages->>Stages: Log clipping-skipped warning
                end
                Stages->>Disk: Write manifest.json

            else reconstruct
                Pipeline->>Stages: Find optional boundary and reconstruct(...)
                Stages->>Engine: reconstruct(photos, boundary, settings, output, callback)
                Engine->>Node: Check the node answers
                break Node unreachable
                    Engine-->>CLI: EngineError naming docker compose up -d
                    CLI-->>User: Error message and exit code 1
                end
                Engine->>Node: Upload photos and create task with options and boundary
                Engine->>Disk: Write nodeodm_task.json
                loop Until the task completes or fails
                    Engine->>Node: Poll task status
                    Engine->>Stages: Report progress on change and heartbeat
                end
                Engine->>Node: Download task output
                Engine->>Disk: Extract OBJ, materials, textures and georeference
                Engine-->>Stages: Output directory

            else postprocess
                Pipeline->>Stages: Read orbit from manifest and postprocess(...)
                Stages->>Disk: Load OBJ with trimesh
                Stages->>Stages: Combine geometries if necessary
                alt Orbit exists
                    Stages->>Disk: Read georeferencing offsets
                    Stages->>Geometry: Convert orbit centre to engine coordinates
                    Geometry-->>Stages: Local east and north
                else No orbit
                    Stages->>Stages: Use bounding-box horizontal centre
                end
                Stages->>Stages: Centre horizontally and place bottom at zero
                Stages->>Stages: Rotate Z-up to Y-up
                Stages->>Disk: Write SCAN.glb

            else export
                Pipeline->>Stages: export(...)
                Stages->>Disk: Copy GLB into viewer assets
                Stages->>Disk: Write export.json
            end

            Stages-->>Pipeline: Stage result
            Pipeline->>Disk: Write done marker after success
        end
    end

    Pipeline-->>CLI: Exported GLB path
    CLI-->>User: Exit code 0
```

## Notes

- `NodeODMEngine` needs a running NodeODM node; tests use `FakeEngine`, which copies a fixture mesh instead.
- `realityforge status SCAN` only checks each stage's `done` marker and prints done/pending; it does not run the pipeline.
- The diagram illustrates one error path. Other `PipelineError` and `EngineError` exceptions during the pipeline are also caught by the CLI, which prints an error and returns exit code 1. A failed stage receives no new `done` marker.
