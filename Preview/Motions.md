# Motion libraries for the browser and Windows

## Browser · 137 actions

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

The browser fits its own 21-joint skeleton on an unrigged, forward-facing character. Use an unrigged GLB. The Windows editor also uses this bank for compatible Studio actors. The library does not animate fingers, props or facial expressions. Contact, sliding, travel distance and ground alignment need review on individual characters. The separate Windows launcher has its own calibration.

Run `node --test Preview/fit.test.mjs` in the repository root using Node 22 or later.

[Watch ten seconds of the Windows Studio viewport](Motion-Library.mp4) with two performers. The [Godot reader](../Source/Project/director/repertoire.gd) expects a copy of motions.bin at res://director/motions.bin. The repository includes selected Studio components. See the [Windows R12 release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.12.0) for the full editor.

## Windows R12 · 137 included and 20 optional

Drop a human model onto **Test Walk.cmd** to try one walk or **Motion Library.cmd** for the complete timeline. A fitted human needs its matching skin.npz. The [Windows reader](../Source/Engine/soma_motion.py) uses 21 world-space rotation tracks with its own neck and spine calibration. Its [MWM2 bank](../Source/Motion/studio-r12.bin) is separate from the quantized local rotations in the browser’s MWM1 bank.

**Setup CMU.cmd** adds 20 [CMU recordings](https://mocap.cs.cmu.edu/) for the Windows launcher. The installer checks each recording before use. A missing or incomplete set leaves the 137 included motions available. The expanded timeline runs to 41,576 frames at 30 fps. Animals, monsters and robots use their own rig tests. [R12 controls, test results and limitations](../Docs/R12.md)
