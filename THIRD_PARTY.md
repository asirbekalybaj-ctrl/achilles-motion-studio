# Distribution inventory

The [MIT license](LICENSE) covers original project code, documentation, the procedural Pulse design, the step-touch animation and the supplied silent [comparison](demo/comparison.mp4). The sample source was drawn by `demo/dancer.py`. The 3D robot was made with primitives in `demo/rig.py`. Neither requires outside art, fonts or music. The comparison is the only tracked media file.

The original Achilles master, reference footage, Blender scenes, rig exports, textures, private motion caches, credentials and audio are excluded. The code includes compatible bone names and procedural rig corrections. It carries no license for a user's character or video.

## External components

These are installed separately. No dependency libraries, model checkpoints, wheels, browser bundles or external executables are committed. The checks below use the tested distribution notices and upstream license files.

| Component | Role and terms |
| --- | --- |
| [Blender](https://www.blender.org/about/license/) | Background executable and bundled import/export tools. The installed 5.3 copyright notice specifies GPL-2.0-or-later, with additional component notices. Blender-facing Python files are supplied as source under permissive MIT terms. Keep Blender's GPL obligations if distributing Blender or a combined distribution. |
| [FFmpeg and ffprobe](https://ffmpeg.org/legal.html) | Separate tools. Terms depend on build configuration. The tested libx264-enabled build reports GPL-3.0-or-later via `ffmpeg -L`. No binary is shipped. |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) | Apache-2.0 package. The [0.10.21 wheel](https://pypi.org/project/mediapipe/0.10.21/) supplies the Pose Full graph and runtime model files. They stay in the local environment. |
| [OpenCV](https://opencv.org/license/) | OpenCV 4.11 under Apache-2.0. The opencv-contrib-python wheel includes the wrapper MIT notice and `cv2/LICENSE-3RD-PARTY.txt` for its own bundled libraries. |
| [Three.js](https://github.com/mrdoob/three.js/blob/r180/LICENSE) | MIT, including OrbitControls and GLTFLoader. Loaded from the local npm install. Retain the notice if redistributing those files. |
| [NumPy](https://numpy.org/doc/stable/license.html), [SciPy](https://github.com/scipy/scipy/blob/main/LICENSE.txt) | BSD-3-Clause with further bundled component notices in the installed wheels. |
| [Protocol Buffers](https://github.com/protocolbuffers/protobuf/blob/main/LICENSE), [JAX](https://github.com/jax-ml/jax/blob/main/LICENSE), [Matplotlib](https://matplotlib.org/stable/project/license.html) | BSD-3-Clause, Apache-2.0 for JAX/jaxlib, and the Matplotlib license respectively. |

The remaining entries of `requirements-macos-arm64.lock` were reviewed from installed metadata and notices. absl-py, flatbuffers, ml_dtypes, sentencepiece and tzdata list Apache-2.0. attrs, fonttools, opt_einsum, pyparsing and sounddevice list MIT. cffi lists MIT-0. contourpy, cycler, kiwisolver, pycparser and python-dateutil carry BSD-style notices. packaging lists Apache-2.0 or BSD-2-Clause and Pillow lists MIT-CMU. Wheels may contain additional subcomponent licenses. Inspect the exact distributions before bundling binaries or weights. This inventory applies to the source repository.
