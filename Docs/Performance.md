# From a fitted face to a spoken take

[Watch all five with sound](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#speech) · [Cael](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cael) · [Monster](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#monster) · [Robot](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#robot) · [Fox](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#fox) · [Dog](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cur)

## Fit the character once

Choose **Face Rig → Build Rig**. Start with **Current Creator** or open a GLB, FBX or Blend file. For an unrigged actor choose **Entire Character** and add an aligned garment if needed. Press **Rig Entire Character**. A supported existing skin is preserved. To try a head without building a body select **Face**. **Rig Face and Preview Speech** is a quick way to listen to a first fit.

Check a full blink, a smile, a wide vowel and a closed mouth. Look from the side to catch teeth sliding through the lip or a painted eye peeking under the lid. Open the original **.mwface** project for **Review landmarks → Refit a new copy**. Compare the two fits before continuing.

## Give the actor a line

[![Dialogue waveform and editing controls](../Review/R13/voice.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#voice)

1. Open **Create / Edit Dialogue**. Use **Play a test line** to check the installed Windows voice. To use a performance of your own, provide a clear recording and the matching English transcript. PCM WAV avoids conversion. Record one speaker without overlapping sound.
2. Choose the delivery and body action. **Natural** is a useful baseline. **Dramatic** adds larger vowel shapes, glances, brow changes and head movement. The demonstration uses Dramatic, an original synthesized recording and a timed cue sheet.
3. Create a take. On **Speech**, select **Edit take**. Drag a boundary and use **Hear** to listen to the surrounding sounds. **Split** a long interval or **Merge** neighbouring intervals. Check M, B and P at normal speed as well as frame by frame. **Save take** keeps the timing edit. **Ctrl+S** saves the project.
4. Choose **Apply to Studio**. In **Motion**, play the take, pause, seek and resume. Test **F9** and check that the voice follows the playhead. For a multi-actor shot, select each performer separately and review the camera cuts against the dialogue.

A prepared speech folder can carry `output.wav` with `cues.json` or `face-cues.json`. Preserve the folder layout when sharing a project. Automatic English alignment can miss a rushed syllable, an invented name or a long breath. Use the waveform to retime those intervals.

## Deliver the result

Use **Fit → Create Blender scene** for an editable control board with a separate Blender installation. For a review movie choose the frame shape and resolution, then render. Check the saved file for both picture and sound. MP4 delivery uses H.264 and AAC with FFmpeg. Keep the image sequence and PCM WAV when working without an encoder. The GLB carries deformation and animation. Share the audio alongside it.

If a face pass fails after the body has been built, keep the body output and retry the face. Changing the face should not require a second clothing fit. See [how the fitter works](Face-rigging.md) and [known limitations](Validation.md).
