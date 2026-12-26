# Motion data in the browser and Windows

The [browser lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab) includes 137 body actions. Build **Body** or **Both**, select a category and scrub a take. Save just that take or choose **Export all 137 clips**. The Windows [motion and dialogue workflow](../Docs/Performance.md) can add a spoken performance to a compatible actor.

| Category | Clips |
| --- | ---: |
| Locomotion | 20 |
| Traversal | 12 |
| Fantasy | 27 |
| Everyday | 27 |
| Acting | 19 |
| Cinematic | 15 |
| In place | 17 |

## Playback and interchange

The browser follows horizontal travel while the exported clip keeps displacement relative to its start. The 17 in-place variants keep height changes and rotations. A 120-frame take at 30 Hz ends at 119/30 seconds. Check foot contacts and loop seams. Body motion data excludes facial expressions, prop motion and individual fingers.

[MWM1](motions.bin) holds 17,880 samples. A four-byte signature and little-endian 32-bit header length precede a padded JSON index. Offsets start after the header. A clip stores float32 XYZ pelvis displacements in hip-height units followed by 21 local XYZW rotations per frame, packed as signed 16-bit values divided by 32767. The [reader](motion.mjs) scales travel and adapts the rest directions. The Windows standalone launcher uses its own MWM2 bank and can add 20 verified CMU recordings. [Body and playback options](../Docs/R12.md)

The 120 source actions were generated for this project using [NVIDIA Kimodo SOMA RP v1.2](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2) and the [Qwen adapter](https://github.com/ubaada/kimodo-qwen-adapter). Playback reads derived motion directly. [Credits](../CREDITS.md)
