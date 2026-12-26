[![Mortal Works Studio. Elara with facial landmarks. Try the live riggers.](Preview/assets/cover.jpg)](https://cognitojay.github.io/Mortal-Works-Studio/#lab)

<div align="center">

**[Rig a character online](https://cognitojay.github.io/Mortal-Works-Studio/#lab) &nbsp; · &nbsp; [Watch the 30-second film](https://cognitojay.github.io/Mortal-Works-Studio/#film) &nbsp; · &nbsp; [Explore the lookbook](https://cognitojay.github.io/Mortal-Works-Studio/#tour) &nbsp; · &nbsp; [Read the code](Source/README.md)**

</div>

# Mortal Works Studio

I built Mortal Works so I could start with a static character, give her a performance and still change the smile halfway through a shot.

**Try it in your browser.** Fit a skeleton, shape an expression, preview a scene and save an animated GLB. Start with Elara or Cael, or open a model from your computer. No download or account is needed to get started. Your model stays on your device.

## Windows R12 · Fit a body and its clothes

[**Download for Windows x64**](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.12.0) · [Setup and test results](Docs/R12.md) · [See the Windows tools](https://cognitojay.github.io/Mortal-Works-Studio/#windows)

Drag a character onto **Fit Body and Clothes.cmd** to build a skeleton, bind the mesh and fit supported garments without placing joint markers. Start with a neutral GLB, FBX or Blender model. Keep the resulting **Body.glb** for review or open **Editable.blend** to pose it in Blender.

| Character | How to check the result |
| --- | --- |
| Human | Drop the source or a fitted body on **Test Walk.cmd** for a five-second walk. Inspect the shoulders and watch the clothing at the hips and knees. |
| Standing quadruped | Use a raised head and four distinct feet. Try the rig’s own stride. Animal clothing remains unverified. |
| Upright monster or robot | Start with two distinct arms and legs. Check the included actions for flexing armor or misidentified limbs. |

**Motion Library.cmd** transfers 137 included actions to compatible human fits. **Setup CMU.cmd** adds 20 optional recordings. The 157-action playlist is specific to this Windows tool. Separate tops and short skirt takes can receive extra corrections. Fused straps, long skirts, rolls and extreme arm twists still need review. [What the Blender tests measured](Docs/R12.md#what-the-r12-tests-measured)

## Browser motion library

Build a **Body** or **Both** rig in the [browser lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab). Pick a category, select a clip, and scrub or play it. Export one motion or check **Export all 137 clips** to take the whole library into a game or Blender. The preview follows the hips. Choose **In place** to remove horizontal travel in the exported clip. [How the library works](Preview/Motions.md)

### Your first browser take

1. **[Open the rig lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab)** and choose **Both**, **Face** or **Body**. Switch between the two front views to check the blue guides. Drag a guide to correct the fit on both sides.
2. **Build rig** unlocks the pose controls. Try a head turn with a raised brow, then lift the arms. Use **Orbit** to check the pose from the side.
3. **Test motion** plays the character from rest into your pose and back. Choose **Export GLB → Save GLB** for a 2.6-second take. Choose **Reset** before export to keep the rig at rest.

<details>
<summary><strong>Bringing your own model?</strong></summary>

Use a current WebGL 2 browser and a self-contained, uncompressed GLB under 64 MB with up to 550,000 vertices. Start with one upright, unrigged human in an A or T pose, facing +Z with Y up. Embed any textures. Remove existing animations, weights and shape keys.

The browser centers the character, scales it to 1.78 m and fits up to 21 joints and four expressions. Check the result on your mesh, especially around the eyes, shoulders and hands. [How the browser fitter works](Preview/README.md)

</details>

## From a smile to a scene

[![Three animated editor captures showing Elara’s facial landmarks, individual fingers closing into a grip and a reach. Play the full film.](Preview/assets/performance.webp)](https://cognitojay.github.io/Mortal-Works-Studio/#film)

[**Watch the Windows editor in 30 seconds**](https://cognitojay.github.io/Mortal-Works-Studio/#film) &nbsp;·&nbsp; [Browse 14 full-size captures](https://cognitojay.github.io/Mortal-Works-Studio/#tour)

I recorded the Windows editor fitting an unrigged Elara, testing her face and fingers, staging a reach in Crownfall and exporting the result. I shortened processing time and hid the local save path. When I reopened that GLB in Blender, it contained **61 joints, 14 facial controls and 36 animation clips**. Those counts describe this particular desktop export.

| [Shape the character](https://cognitojay.github.io/Mortal-Works-Studio/#tour/2) | [Fit the hands](https://cognitojay.github.io/Mortal-Works-Studio/#tour/8) |
| :--- | :--- |
| [![Elara in the character editor](Review/Public/02-create.jpg)](https://cognitojay.github.io/Mortal-Works-Studio/#tour/2) | [![Finger guides and knuckle placement](Review/Public/08-body-rig.jpg)](https://cognitojay.github.io/Mortal-Works-Studio/#tour/8) |
| Adjust proportions, hair, skin and makeup. Change garment colors, trim and fabric finish, then [preview anime ink](https://cognitojay.github.io/Mortal-Works-Studio/#tour/6). | Correct the knuckles, curl individual fingers and test a grip. Blend facial expressions, save poses and scrub an action frame by frame. |

### Direct a performance

[![Elara reaching toward the mountains on Crownfall’s terrace. Open the Studio location gallery.](Review/Public/12-studio.jpg)](https://cognitojay.github.io/Mortal-Works-Studio/#stage)

[**Play your take on set**](https://cognitojay.github.io/Mortal-Works-Studio/#stage) &nbsp;·&nbsp; [See the same action at Beacon Point](https://cognitojay.github.io/Mortal-Works-Studio/#tour/13)

In the browser, choose a still view of one of nine sets or eight backdrops. Select **Play on set**, drag your actor across the frame and try a different size or speed. The GLB keeps the character and motion. Scene placement and speed are for preview.

In the Windows editor, place up to four actors, assign motions and link partners so they move together. Lock feet to the floor, adjust timing and cut between cameras. Export the rig and clips as GLB or record the scene as a movie.

For movement from reference, [set up local tracking](Docs/Motion-tools.md), order a sequence of pictures or choose a video. With two performers, match each person to an actor. Try the included [*Tango* excerpt by Belen Gisele](Docs/Tango.md). Check the result when limbs cross or feet disappear from view. A single camera can lose contact or swap performers.

## Inside the riggers

[![Public source by size. Python 58.8%, JavaScript 13.0%, GDShader 11.0%, GDScript 7.3%, CSS 5.0%, HTML 4.9%.](Docs/languages.svg)](https://api.github.com/repos/CognitoJay/Mortal-Works-Studio/languages)

*GitHub counted 351,413 bytes across 39 source files in [this snapshot](https://github.com/CognitoJay/Mortal-Works-Studio/tree/7153ddbd612df03d41acd41f593e60761ce554a0). The bundled three.js library is excluded. [Live counts](https://api.github.com/repos/CognitoJay/Mortal-Works-Studio/languages)*

I wrote the desktop fitters in [Python](Source/Engine/rig.py) and the animation tools in [GDScript](Source/Project/director/motion_transfer.gd). [GDShader](Source/Project/visage/portrait.gdshader) draws the facial overlay. The browser fitter runs in [JavaScript](Preview/fit.mjs), with [HTML](index.html) and [CSS](Preview/studio.css) for the controls.

| Explore | Follow the implementation |
| --- | --- |
| [Browser lab](Preview/README.md) | [Landmarks, joint weights and expression fields](Preview/fit.mjs) · [Viewport, playback and GLB export](Preview/lab.mjs) |
| [Windows body fitter](Source/Engine/bind04.py) | [Anatomical guides](Source/Engine/anatomy04.py) · [Skin weights](Source/Engine/bind04.py) |
| [Windows face fitter](Source/Engine/portrait04.py) | [Feature detection](Source/Engine/markers04.py) · [Expression targets](Source/Engine/portrait04.py) · [Face grid shader](Source/Project/studio/chart.gdshaderinc#L19) |
| [Motion transfer](Source/Project/director/motion_transfer.gd#L138) | [Rest poses and joint alignment](Source/Project/director/motion_transfer.gd#L138) · [Directing a shot](Source/Project/director/direction.gd#L67) |

[**Run the Python fitters**](Source/README.md#run-the-python-fitters) on your own model. Follow the [profile selection](Source/Engine/creature_fit.py), [garment fitting](Source/Engine/garment_fit.py) and [motion transfer](Source/Engine/body_capture.py) in R12.

## Install the Windows editor

The [browser edition](https://cognitojay.github.io/Mortal-Works-Studio/) includes the live body and face riggers, pose playback, GLB export, ink shading and a single-actor stage preview. For character sculpting, wardrobe editing, individual finger controls, reference tracking and scene direction, use the **[portable Windows x64 release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest)**.

<details>
<summary><strong>Install and run Windows R12</strong></summary>

1. Download [Mortal-Works-Studio-0.12.0-Windows-x64.zip](https://github.com/CognitoJay/Mortal-Works-Studio/releases/download/v0.12.0/Mortal-Works-Studio-0.12.0-Windows-x64.zip). The app is unsigned. Compare its SHA-256 with [the published checksums](https://github.com/CognitoJay/Mortal-Works-Studio/releases/download/v0.12.0/SHA256SUMS.txt) before opening it.
2. Extract the whole ZIP to a short, writable folder. Keep the folders together and run **Start Mortal Works.cmd**. The core editor works offline. The ZIP also contains **Lookbook.html**.
3. Choose **Create** for the presets or **Build rig → Body + face** to fit a neutral GLB. Use **Motion → Add to Studio** to stage an actor. Choose **Motion → Export → Export rigged GLB** to save the character and clips.

**Setup Motion.cmd** installs optional tracking and movie tools. Install Blender separately for FBX and Blender input, editable scenes and playback timelines. For a portable Blender install, set **MW_BLENDER** to the full path of its executable.

The main branch contains the browser project and selected desktop source. The Windows application is packaged separately in the named release ZIP. Anime ink is a viewport effect. The Studio bank contains derived body tracks. Private characters, test scenes and the generation archive are excluded.

</details>

---

**Created and developed by [Jeremy Robb (CognitoJay)](https://github.com/CognitoJay).**

[Study notes](Docs/Study-notes.md) · [Credits](CREDITS.md) · [Distribution and licenses](Docs/Distribution.md) · [Report a problem](https://github.com/CognitoJay/Mortal-Works-Studio/issues)

For a bug report, include the edition, browser or Windows version, graphics card and steps to reproduce. Keep personal paths and private models out of public reports.
