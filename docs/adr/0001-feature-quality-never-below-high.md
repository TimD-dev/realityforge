# Feature extraction never runs below high quality

The scan's `quality` setting was meant to drive both feature extraction and the point cloud,
with `medium` as the default so a first run stays in the tens of minutes. On the tower scan
that default let the camera solution drift: features were extracted from photos downscaled to
1008 px, the structure-from-motion stage registered 103 of 104 cameras but placed only 28 of
them within 3 m of their recorded height (the worst 66 m off), and the mesh was a smeared
streak 142 m tall. With `feature-quality` at `high`, the node's own default, and everything else
unchanged, all 104 cameras landed within 0.6 m of their height, the sparse cloud went from
16 k to 62 k points, and the run took 50 minutes instead of 29. So the engine sends
`feature-quality` at the scan's quality or `high`, whichever is higher, and `pc-quality` at the
scan's quality. Lowering `quality` still makes the slow dense stage cheaper; it no longer
breaks the camera solution.
