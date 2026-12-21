# Mortal Works Studio

**Created and developed by Jeremy Robb (CognitoJay).**

I built Mortal Works to take a character from a static mesh to a performance. You can fit a skeleton, correct individual fingers, shape an expression and send the character straight to a stage. The rig stays editable across those steps.

**[Download for Windows x64](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest)** · [Watch the 30-second demo](https://github.com/CognitoJay/Mortal-Works-Studio/releases/download/v0.8.0.1/Mortal-Works-30s.mp4) · [Body and face riggers](Source/README.md) · [Lookbook](Docs/Lookbook.md) · [Study notes](Docs/Study-notes.md) · [Credits](CREDITS.md)

![Elara with editable facial landmarks in Mortal Works](Review/Public/01-face-rig.jpg)

## Try it in five minutes

1. Open **[Releases](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest)** and download **Mortal-Works-Studio-0.8.0.1-Windows-x64.zip**. GitHub’s automatic source archives contain the presentation and documentation only.
2. Extract the entire ZIP into a short, writable folder. Run **Start Mortal Works.cmd**. The portable preview is unsigned. Verify the ZIP against the release checksum before running it.
3. In **Create**, choose Elara or Cael. Adjust the face or body and try **Wardrobe**. For your own model, open **Build rig**, choose an upright neutral GLB and select **Body + face**.
4. Test a grip in **Body rig**. In **Face rig**, move a brow or combine a smile with a blink. In **Motion**, scrub through an action and choose **Add to Studio**.
5. Try Crownfall or Beacon Point, place the actor and frame the shot. To save the character and clips, return to **Motion → Export → Export rigged GLB**. Studio records the scene separately.

| Hand fitting | Facial animation |
| --- | --- |
| ![Individual finger guides](Review/Public/08-body-rig.jpg) | ![Smile preview](Review/Public/09-face-rig.jpg) |

## How the riggers work

Start with the [combined Python pipeline](Source/Engine/rig.py#L136). The [body rigger](Source/Engine/bind04.py#L483) estimates joints and binds the mesh. The [face rigger](Source/Engine/portrait04.py#L230) finds facial landmarks and builds editable expressions. I ran this code on the demo mesh and verified that its GLB matched the editor export byte for byte.

[Run the fitters on your own GLB](Source/README.md) · [Read the face overlay shader](Source/Project/studio/chart.gdshaderinc#L19) · [Explore motion transfer](Source/Project/director/motion_transfer.gd#L138)

## From import to export

The [demo](https://github.com/CognitoJay/Mortal-Works-Studio/releases/download/v0.8.0.1/Mortal-Works-30s.mp4) starts with an unrigged Elara GLB. I recorded the editor as it fitted the model, animated the face and fingers, staged a reach and exported the rig. I shortened processing time and hid the local save path. I reopened that export in Blender and found 61 joints and 36 animation clips. Results depend on the input mesh.

![Elara performing a reach on the Crownfall terrace](Review/Public/12-studio.jpg)

## What’s included

- **Character editing** with two presets, adjustable proportions, fitted singlets, jeans and sneakers, dyes and fabric finishes.
- **Body and face fitting** with editable landmarks, finger controls, expression mixing, saved poses and animated GLB export.
- **Studio** with nine 3D sets, eight backdrops, local model import, linked performers, floor locking, camera cuts and timeline controls.
- **Optional motion tracking** from ordered images or video. Run **Setup Motion.cmd** once for the relevant tools. Try [Belen Gisele’s Tango](Docs/Tango.md) from the Samples folder. [Motion setup](Docs/Motion-tools.md)
- **Offline lookbook** with 14 actual editor captures. Open **Lookbook.html** in the extracted folder.

## Preview limits

This Windows x64 preview works best with an upright, full-body model, separated fingers and a neutral expression. Examine the fit before using it in production. A single camera can lose hand contact or confuse overlapping performers. **Anime ink** is a viewport effect for the two starter characters. The full third-party anime catalogue and its separate avatar workflow remain in private development.

The core editor and GLB workflow run locally. Blender is optional for Blender files. For a portable Blender installation, set the **MW_BLENDER** environment variable to the absolute path of its executable. Keep the application folders together and back up your work before changing versions.

[Project credits](CREDITS.md) · [Research and development notes](Docs/Study-notes.md) · [Distribution record](Docs/Distribution.md) · [Report a bug](https://github.com/CognitoJay/Mortal-Works-Studio/issues)

If you report a problem, include your Windows version, graphics card, input format and the step where it happened. Please leave private models and personal file paths out of public reports.