# Inside the Windows riggers

I wanted to know how much of a performance I could recover from a neutral mesh while leaving an animator in control. These are the body and face fitters from the Windows preview, with a small command-line entry point and selected Godot code.

Start with the [live rig lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab) to pose and export a character in your browser. I wrote a [smaller JavaScript fitter](../Preview/README.md) for that workflow. The Python and Godot examples below come from the Windows editor.

**[Body fitter](Engine/bind04.py#L483) · [Face fitter](Engine/portrait04.py#L230) · [Combined pipeline](Engine/rig.py#L136) · [Watch the editor in action](https://cognitojay.github.io/Mortal-Works-Studio/#film)**

## How the fit works

| Stage | Code to read | What to look for |
| --- | --- | --- |
| Locate joints | [Anatomical guides](Engine/anatomy04.py#L68) | The solver works from the shape of the mesh. I flag connected arms or hands for review because nearby surfaces can belong to different limbs. |
| Bind the body | [Skin weights](Engine/bind04.py#L279) | Follow a vertex through the weight calculation and see how the shoulder, elbow and fingers get separate treatment. |
| Find the face | [Measure landmarks](Engine/markers04.py#L101) | I use local contrast and surface relief to locate the eyes, nose and mouth. An uncertain fit can request corrections. |
| Build expressions | [Deformation fields](Engine/portrait04.py#L133) and [morph targets](Engine/portrait04.py#L319) | Each expression moves a limited region. The exported model keeps independent channels for the animator. |
| Draw the overlay | [Face grid](Project/studio/chart.gdshaderinc#L19) and [portrait shader](Project/visage/portrait.gdshader#L63) | Coordinates attached to the face keep the guide in place when the character moves. |
| Transfer a motion | [Rest alignment](Project/director/motion_transfer.gd#L138) and [shot direction](Project/director/direction.gd#L67) | I compensate for different limb axes before applying an action. The actor can then turn toward another performer. |

## Run the Python fitters

I tested this with 64-bit Python 3.13 on Windows. From the repository root, use a trusted, self-contained GLB of a human in a neutral pose. For body fitting, use an unrigged model with the hands clear of the torso. Use a fresh output directory for each run.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Source/requirements.txt
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-both
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-body --mode body
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-face --mode face
```

Check `fit.json` for warnings and the output filename. Inspect the deformations in Blender or Mortal Works. If the surface hides the eyes, lips or fingers, use the editor’s guide tools to correct the fit. Keep local reports private if they contain sensitive file paths.

### Reproducing the demo

I ran all three modes on the same unrigged Elara mesh used in the film. Body fitting produced 61 joints and 18 clips. Face fitting produced 14 controls. The combined GLB had 36 clips and matched the editor export byte for byte. I verified the export in Blender. Those counts describe this character, and vary with the input.

The Python modules are the ones shipped with version 0.8.0.1. The [creator skeleton](Project/mortal/rig.gd#L41), shaders and motion scripts are excerpts from the Godot project. The full editor, character resources and optional tracking tools are available through the [Windows release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest).

[Study notes](../Docs/Study-notes.md) · [Project credits](../CREDITS.md) · [Distribution record](../Docs/Distribution.md)