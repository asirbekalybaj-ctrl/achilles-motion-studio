# What was actually exercised

The release candidate was run on macOS 26.2, Apple M1 Pro, Python 3.12.16 and Blender 5.3.0. The sample was generated and converted in a clean local clone using a new uv environment with the 26 pinned packages. A separate clone was used for the real dancer and another for npm ci and the browser. The public clip has exactly 144 H.264 frames at 24 fps and no audio stream. Run the all-inputs demo and tests in the README to reproduce the Pulse row. The Achilles inputs are private and are unnecessary for that test.

| Check | Pulse, original animated illustration | Achilles, private human dance |
| --- | --- | --- |
| Source and detections | 6 s at 24 fps, 144/144 | 10 s at 30 fps, 300/300 |
| Character inputs exercised | GLB, FBX, Blender | Blender |
| Bones and skinned meshes reopened | 22 and 1 | 126 and 4 |
| Supporting samples, anatomical L / R | 86 / 89 | 194 / 166 |
| Arm direction error, median / P95 | 0.81° / 2.73° | 1.37° / 5.45° |
| Leg direction error, median / P95 | 3.70° / 17.56° | 2.82° / 12.41° |
| Trunk direction error, median / P95 | 4.87° / 5.89° | 1.28° / 2.77° |
| Shoulder yaw error, median / P95 | 2.01° / 3.74° | 1.04° / 4.74° |
| Wrist / ankle height correlation | 0.999 / 0.960 | 0.987 / 0.989 |
| Best wrist / ankle offset in frames | 0 / 0 | 0 / 0 |
| Largest reopened joint discrepancy, Blender / GLB | <0.003 / <0.003 mm | <0.023 / <0.027 mm |

Pulse motion statistics use the GLB input. Lengths assume the metre-scale test characters. These numbers **compare a solved skeleton to the pose estimate**, or a reopened file to its solved skeleton. They cannot establish true human motion from a single camera. A detection can be wrong even when it exists. In particular, observed wrist height does not establish palm contact or finger rotation.

## Checks and observations

1. FFprobe supplies presentation timestamps. OpenCV reads the nearest image for each output tick. The two test shots had regular timing. Synthetic uneven timing and 30→24 fps selection have separate tests.
2. MediaPipe Pose Full estimates landmarks. The solver mixes hip-relative 3D estimates and image-plane displacement. It filters brief spikes, estimates stance from foot height and velocity and anchors ankles during stance. It solves fixed-length legs and dampens unreliable wrist directions. The original FK pose stays editable through individual action curves.
3. `metrics.json` uses 3D segment angles, projected shoulder-axis yaw and the time shift maximizing correlation of wrist/ankle heights relative to their parent body regions within ±0.2 s. Stance drift is horizontal distance from the first ankle sample in each estimated stance. The two solved rigs had less than 0.001 mm of drift in these windows. Wrongly classified steps can still look sticky. The free ankle and toe can deviate, especially on the illustrated step.
4. A separate Blender process opens the .blend and imports the GLB, checks animation duration and skinned meshes, then compares shoulders, elbows, wrists, hips, knees and ankles on **every frame**. Both files passed for each input. A further private mesh check measured less than 0.004 mm between consecutive supporting foot/toe samples on reimport. The deformed body's lowest vertex stayed within 0.015 mm of the floor in this shot. This is a separate measurement, not an automatic mesh collision test.
5. The visual check covered overhead reaches, alternating knee lifts, lateral weight shifts and partial turns. Hands sometimes cross when the source palms meet near the face or above the head. The garment follows raised thighs on the named Achilles rig. Tight poses can still intersect. Full spins and sustained occlusion have not been validated. A dark tail in an early render led to bounded render batches and a check for empty/unlit frames. All 300 final character frames passed this check.
6. In Chrome, **Load sample files → Transfer motion** exercised the same binary upload, detection, bake and verification as local selection. Both panes played, a lit Three.js robot was visible and the download links appeared. The sample generator supplied the file inputs. Manual OS file picking was not automated. Very large textured models were checked in Blender, not benchmarked in WebGL.

## Environment notes

On this Mac, `uv pip check` reports a platform mismatch for MediaPipe 0.10.21. The universal2 wheel contains an x86_64 tag in its WHEEL metadata. Its native framework contains **both arm64 and x86_64**. Native arm64 import, the sample and real tracking worked without modifying the package. Run a functional test on your own platform. On macOS an NSOpenGLPixelFormat failure means the process needs a graphics-capable desktop session.

The CLI requests integer output rates. Blender 5.3's glTF timing for non-unit fps bases is handled separately in the exporter and re-import checker. A 36-frame synthetic track at 29.97 fps was also checked at that lower-level interface.

## Scope

The lightweight suite covers frame selection, missing detections, spike smoothing, stance, lag, output refusal and upload boundaries. Two additional checks read the three pairs of files and probe the rendered movie. There is no quality score inferred for unrelated footage. No twenty-minute benchmark, public user activity or distribution rights for the private reference are claimed.
