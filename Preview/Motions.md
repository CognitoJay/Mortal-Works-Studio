# Mortal Works motion library 1

Use **Body** or **Both** and build a rig. Select a category, then a performance. Drag the timeline to check individual frames. **Export GLB** includes the selected clip. Check **Export all 137 clips** for the complete set on the same fitted rig. **Reset** clears the selection. Face-only rigs retain their custom take controls.

| Category | Clips |
| --- | ---: |
| Locomotion | 20 |
| Traversal | 12 |
| Fantasy | 27 |
| Everyday | 27 |
| Acting | 19 |
| Cinematic | 15 |
| In place | 17 |

The preview follows the performer horizontally. Original clips export with travel relative to frame zero. The 17 in-place alternatives preserve the vertical path and rotations. The last sample of a 120-frame clip falls at 119/30 seconds. Clips are single takes. Check seams before using them as loops.

## Data and compatibility

The 120 source performances were generated for Mortal Works with [NVIDIA Kimodo SOMA RP v1.2](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2) and a [Qwen encoder adapter](https://github.com/ubaada/kimodo-qwen-adapter). This bank contains derived body animation only. No character mesh, generation model, weights, prompt archive or runtime is needed. No inference runs during playback.

[MWM1 data](motions.bin) contains 17,880 samples at 30 Hz. After four magic bytes comes a little-endian uint32 header length and a padded UTF-8 JSON index. Entry offsets are relative to the end of the header. Each record contains all XYZ pelvis offsets in hip-height units as float32, then 21 local XYZW rotations per frame in joint order as signed int16 normalized by 32767. [The reader](motion.mjs) adapts limb directions from the receiving rest pose and scales translation by hip height. Unused spine and neck joints are collapsed into their descendants. The [packer](pack_motion.py) requires NumPy, SciPy and the original 120-clip master archive.

The browser fits its own 21-joint skeleton on an unrigged, forward-facing character. It does not import a pre-rigged Jay GLB. The Windows R09 implementation uses the same bank through Studio's compatible actor profiles. The library does not animate fingers, props or facial expressions. Contact, sliding, travel distance and ground alignment need review on individual characters. Check the active Windows release version before expecting these controls there.

Run `node --test Preview/fit.test.mjs` in the repository root using Node 22 or later.

[Watch ten seconds of the Windows Studio viewport](Motion-Library.mp4) with two performers. The [Godot reader](../Source/Project/director/repertoire.gd) expects a copy of motions.bin at res://director/motions.bin. The repository includes selected Studio components. The full R09 Windows candidate is packaged separately.
