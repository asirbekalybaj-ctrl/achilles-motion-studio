# Roadmap

## Next motion tests

- Add original clips with turns, foot pivots, squats and hands crossing under a lifted knee. Check elbow trajectories, palm distances, toe roll and joint limits. Add an editor for uncertain contact intervals.
- Expose the crop rectangle, bone mapping and visibility warnings in the viewer. Keep one selected dancer through overlap and camera cuts.
- Study long sequences using chunked capture and continuous anchors. Measure throughput, memory, timing and contact at chunk boundaries before advertising long-form support.
- Test more deformation rigs, coordinate conventions and Blender versions. Add a path for authoring IK controllers from the baked action. Evaluate dedicated face and finger tracking separately.
- Evaluate cloth contacts, per-character corrections and animation-only export. Check Windows and Linux with a reproducible fixture.

## Research features

Photo-to-3D and automatic rigging are proposals. They need a separately reviewed model license, reproducible input rights, usable topology, correct joint axes, skin weights and independent deformation tests on unseen dances before inclusion.

## Contributing

Start with the included synthetic dancer. Document versions, the exact command and a short description of the failure. Run the lightweight tests and the all-inputs demo before submitting a solver change. Include before/after metrics and inspect contact visually. Keep generated runs outside git. Do not send private motion traces, models, unlicensed footage or credentials in issues or pull requests.
