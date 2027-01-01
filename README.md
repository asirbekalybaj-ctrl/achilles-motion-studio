# Achilles Motion Studio

[Русский](README.ru.md) · [Watch the six-second dance comparison](demo/comparison.mp4) · [Measured results](docs/VALIDATION.md)

Turn one dancer's MP4 into editable keyframes on a skinned humanoid. Compare the source and character at the same time in a local Three.js viewer. Open the result in Blender or use the animated GLB. This is an experimental, single-camera workflow for short dances.

The project grew out of the Achilles workout films. It reuses their timestamp inspector, motion conventions, limb and foot-contact work, shoulder correctives and garment controls. The original hero and reference shots stay private. The included sample makes a new dancer and **Pulse**, a 22-bone robot, entirely from code.

## Tested setup

- Apple Silicon, macOS 26.2, CPython 3.12.16 and uv 0.13.16.
- Blender 5.3.0 with its standard glTF and FBX importers. Set `BLENDER` to the executable if it is outside PATH or the usual macOS app location.
- FFmpeg and ffprobe 9.0.2 on PATH, with H.264 decoding and libx264 encoding for the demo.
- For the UI, Node 26.13.0, npm 11.20.0 and a WebGL 2 browser. Python does the processing. Node is only needed to install Three.js.
- A desktop login with graphics access on macOS. MediaPipe can fail to initialize OpenGL in restricted background sessions. Allow space for both exports, local inputs and PNGs when rendering. A textured character can use hundreds of MB.

Other systems and Blender releases are unverified. Run from the repository root in a terminal. The first install needs internet access.

```sh
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements-macos-arm64.lock
npm ci --ignore-scripts --no-audit --no-fund
python -m studio serve
```

Open [127.0.0.1:8756](http://127.0.0.1:8756). Click **Load sample files**, then **Transfer motion**. The first button generates the source MP4 and the unanimated rig locally. The second runs actual pose detection. Try dragging to orbit, scrolling to zoom and scrubbing both views. Download **Blender**, **GLB** or **Metrics**. For your own shot, select both files instead. The web UI accepts up to 1 GiB combined and one job at a time. Stop with Ctrl+C.

The lock records the tested 26 Python packages. `requirements.txt` pins the main stack for experiments on other platforms. See the [wheel metadata caveat](docs/VALIDATION.md). No account, external model downloads or cloud inference are required at runtime.

## Command line

Choose a **new output directory** on each run. These commands do not require npm.

```sh
python -m demo.run runs/demo --all-inputs
AMS_DEMO=runs/demo python -m unittest discover -s tests -v
python -m studio.reference --video runs/demo/step.mp4 --out runs/inspection
python -m studio convert --video runs/demo/step.mp4 --model runs/demo/pulse.glb \
  --fps 24 --smooth 0.038 --out runs/take-01 --preview
```

- `--all-inputs` also exercises FBX and .blend. The sample movie is `runs/demo/glb/comparison.mp4`. Use `--skip-render` for a faster demo without the movie. Run `python -m unittest discover -s tests -v` without AMS_DEMO for the lightweight suite.
- `--fps` is the output sample rate, an integer from 1 to 60. The duration follows video presentation timestamps. `--smooth` sets the symmetric filter width in seconds, 0 to 0.2. Zero bypasses capture smoothing. Limb stabilization remains active.
- `--crop 0.25 0 0.5 1` restricts detection to the middle half of the image. Values are x, y, width, height as fractions measured from the top left. The comparison keeps the full original shot.
- `--map bones.json` overrides names using a JSON object such as `{"LeftArm":"upper_arm.L","RightArm":"upper_arm.R"}`. Supply every role that does not match automatically.
- `--preview` renders a silent comparison with Cycles. It is optional and slower than the web preview. `--blender /path/to/blender` overrides executable detection.

## Character contract

Supply a trusted, self-contained GLB, FBX with embedded materials or packed Blender file. Use **one** upright humanoid armature with a bound mesh, uniform positive scale and conventional FK bone inheritance. The hips must translate. Use a neutral A/T rest pose, Z up, facing −Y in Blender, anatomical left at +X. Exact names or unambiguous suffixes such as `mixamorig:LeftArm` are recognized.

| Required | Recommended |
| --- | --- |
| Hips | Spine, Spine1, Spine2, Neck, Head |
| LeftArm, LeftForeArm, LeftHand | LeftShoulder |
| LeftUpLeg, LeftLeg, LeftFoot | LeftToeBase |
| RightArm, RightForeArm, RightHand | RightShoulder |
| RightUpLeg, RightLeg, RightFoot | RightToeBase |

The converter works in a new background Blender process. It removes existing animation and constraints on the working rig and bakes a fresh FK action. Keep your original control rig. Export a deformation skeleton first if it relies on drivers, constraints or a separate controller armature.

## Results and privacy

`dance.blend` and `dance.glb` include the skinned character. The last pose is at (N−1)/fps. `motion.npz` stores 33 estimated landmarks per pose, source indices, visibility and contact flags. `target.npz` stores the comparable solved joints. `capture.json`, `metrics.json` and `verified.json` separate detection, motion diagnostics and file integrity. The verifier reopens both files and compares 12 joint positions at every frame. See [validation](docs/VALIDATION.md) for what the numbers mean.

Run only on trusted local inputs. The server binds to 127.0.0.1. Uploaded files, generated samples and results persist under `runs/` or `--runs PATH` until you remove them. Do not expose the server on a network. Inspect exports for embedded assets and permissions before sharing. Neither original sound nor music is included in comparisons.

## Limits and next steps

Use a fixed camera with one visible full-body dancer. Depth, fast turns, crossed hands, motion blur and floor contact remain estimates. Brief gaps are interpolated. Longer losses abort the job. No independent finger tracking, facial performance, guaranteed claps, collision-free cloth or automatic multi-person selection. The Achilles tunic correction needs its matching bones. Long recordings are unbenchmarked. Start with a short clip.

[Roadmap and contributions](docs/ROADMAP.md) · [MIT for project code and sample](LICENSE) · [Third-party notices](THIRD_PARTY.md)
