# Mortal Works Studio R13 · Automatic face rigging and speech

[**Download Windows x64**](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.13.0) · [Open the lookbook](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html) · [Try the browser rig lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab) · [Read the source](Source/README.md)

[![Mortal Works Studio. Cael’s smile with the half-face guide and expression controls.](Review/R13/smile.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html)

**[▶ Play with sound](https://cognitojay.github.io/Mortal-Works-Studio/Review/R13/compare.mp4)** &nbsp; · &nbsp; **One voice, five faces** · 8.8 seconds

https://github.com/user-attachments/assets/f3eccbc9-cd6a-4585-935d-082e3a6e042e

GitHub starts the inline player muted. Use the speaker icon to listen here. · [Read the face rigging case study](Docs/Face-rigging.md)

A whisper turns into a shout. Cael raises his brows, the fox opens a long muzzle and the robot lights a row of 25 segments behind its jaw. Each character speaks the same line through a rig built for its own geometry.

[Cael](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cael) · [Tusked monster](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#monster) · [Robot](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#robot) · [Fox](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#fox) · [Dog](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cur)

**Face Rig** finds the eyes, jaw and mouth automatically, with optional landmark corrections. Its 18 speech shapes turn timed sounds into movement. Change the delivery or a single syllable while keeping the body animation and clothing. [See how the fitter chose a different approach for each face.](Docs/Face-rigging.md)

## From a model to a performance

Build the skeleton and fit an aligned garment, or bring a character that already moves. Add the face, record dialogue, then direct up to four actors on one timeline. [Pictures and video](Docs/Motion-tools.md) can supply the body action. [See the complete workflow](Docs/Lookbook.md).

## Your first line

1. Extract the full [Windows release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.13.0) to a writable folder and run **Start Mortal Works.cmd**. Choose **Create** for Elara or Cael. For three more examples, open **Nia**, **Moss** or **Aster** from `Face\Example` in the file picker.
2. Open **Face Rig → Build Rig**. Use **Current Creator** or **Choose GLB / FBX / Blend**. Select **Entire Character** and press **Rig Entire Character**. For a previously skinned character the fitting pass retains the existing body.
3. Try a smile, blink and head turn. Open **Create / Edit Dialogue**. Type a short line for an installed Windows voice or provide a WAV and its transcript. Choose a body action and create a dialogue take.
4. Play and edit the timing. **Apply to Studio** returns the take to **Motion**. Use **F9** to check the voice against the animation. Keep the project and its audio together when you export.

[Installation and controls](Docs/R13.md) · [Face, speech and export](Docs/Performance.md) · [Body and clothing](Docs/R12.md) · [Validation and limits](Docs/Validation.md)

## Inside the release

| Workspace | What to try |
| --- | --- |
| Create | Choose proportions and wardrobe. Open the optional Celestial Nexus to change the lighting and travel between nine settings. |
| Body Rig | Fit an upright human, a supported quadruped or a bipedal creature. Check joints and test a separate, aligned garment on a human. |
| Face Rig | Fit a character or head, adjust the eyes and mouth, inspect landmarks and save a corrected copy. The face editor supports 18 speech shapes and detailed controls appropriate to the model. |
| Motion | Preview an action alongside a voice, pause on a consonant and compare another take. |
| Studio | Arrange a cast, mark actor positions, edit shots and preview the camera sequence. |

[![Facial performance controls in the Windows application](Review/R13/controls.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#controls)

## Choose a version

**Windows x64** includes the local workers, editor and motion tools. A self-contained GLB is the quickest start. Install Blender separately for FBX, Blender files and editable control boards. Use FFmpeg for compressed audio and MP4 output. A PNG sequence and PCM WAV work without it.

**[Browser rig lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab)** runs on your device. Open an unrigged human GLB or use a preset, adjust the guides and export a pose or motion. The browser has its own human fitter, four expressions and 137 body actions. The detailed Face editor, voice alignment, garment fitting and non-human profiles are Windows features. [Browser requirements](Preview/README.md) · [Motion formats](Preview/Motions.md)

## From reference footage to a shot

[![Four actors and a camera track in Studio](Review/R13/cast.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cast)

A short sequence of [three stills](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#picture) and a [video with 38 detected poses](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#tracked) each produced a 100-frame take in the motion test. Two-person tracking also produced two aligned takes from a partner dance. In Studio, set the cast marks and frame your cameras independently. [Try the sample](Docs/Tango.md).

## What to inspect

Look at the mouth from the side as well as the front. Layered mouths, unusual eyelids and rigid masks can need correction. Check straps and shoulders with raised arms, and long hems through a stride. Animal garments remain unverified. [Read the test record](Docs/Validation.md) before choosing a model for production.

## Project

[R13 release notes](Docs/Release-notes.md) · [Character and motion research](Docs/Study-notes.md)


Created and developed by Jeremy Robb (CognitoJay). [Study notes](Docs/Study-notes.md) · [Credits](CREDITS.md) · [Distribution and third-party notices](Docs/Distribution.md) · [Earlier Windows release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.12.0)
