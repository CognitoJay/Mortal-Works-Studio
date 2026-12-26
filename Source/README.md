# Inside the Windows riggers

I wanted to know how much of a performance I could recover from a neutral mesh while leaving an animator in control. This directory contains the R12 body, garment and motion tools, the face fitter, a command-line entry point and selected Godot code. See the [Windows guide](../Docs/R12.md) for the packaged launchers.

Start with the [live rig lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab) to pose and export a character in your browser. I wrote a [smaller JavaScript fitter](../Preview/README.md) for that workflow. The Python and Godot examples below come from the Windows editor.

**[Body fitter](Engine/bind04.py) · [Face fitter](Engine/portrait04.py) · [Combined pipeline](Engine/rig.py) · [Watch the editor in action](https://cognitojay.github.io/Mortal-Works-Studio/#film)**

## How the fit works

| Stage | Code to read | What to look for |
| --- | --- | --- |
| Locate joints | [Anatomical guides](Engine/anatomy04.py) | The solver works from the shape of the mesh. I flag connected arms or hands for review because nearby surfaces can belong to different limbs. |
| Bind the body | [Skin weights](Engine/bind04.py) | Follow a vertex through the weight calculation and see how the shoulder, elbow and fingers get separate treatment. |
| Find the face | [Measure landmarks](Engine/markers04.py) | I use local contrast and surface relief to locate the eyes, nose and mouth. An uncertain fit can request corrections. |
| Build expressions | [Deformation fields](Engine/portrait04.py) and [morph targets](Engine/portrait04.py) | Each expression moves a limited region. The exported model keeps independent channels for the animator. |
| Draw the overlay | [Face grid](Project/studio/chart.gdshaderinc#L19) and [portrait shader](Project/visage/portrait.gdshader#L63) | Coordinates attached to the face keep the guide in place when the character moves. |
| Transfer a motion | [Rest alignment](Project/director/motion_transfer.gd#L138) and [shot direction](Project/director/direction.gd#L67) | I compensate for different limb axes before applying an action. The actor can then turn toward another performer. |

## R12 body and garment pipeline

[Profile selection](Engine/creature_fit.py) checks the stance and anatomy. [Quadrupeds](Engine/animal_fit.py) and [upright monsters or robots](Engine/creature_biped.py) have their own motions. The human pipeline handles [shoulders](Engine/shoulder_fit.py), [fingers](Engine/digit_refine.py), [garments](Engine/garment_fit.py) and [lower-body weights](Engine/leg_guide.py). The [Blender scene builder](Engine/edit_blend.py) adds editable controls and can attach [shoulder corrections](Engine/raised_skin.py).

[Body capture](Engine/body_capture.py) transfers the [R12 motion bank](Engine/soma_motion.py) to calibrated human fits. [The timeline builder](Engine/motion_timeline.py) puts each action on its own strip. The [skirt adjustment](Engine/playback_drape.py) is tied to its take. See the [browser and Windows bank formats](../Preview/Motions.md).

## Run the Python fitters

I tested this with 64-bit Python 3.13 on Windows. From the repository root, use a trusted, self-contained neutral GLB. For a human, keep the hands clear of the torso. For an animal, start with four separate feet and a raised head. Use a fresh output directory for each run.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Source/requirements.txt
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-both
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-body --mode body
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-face --mode face
```

Check `fit.json` for warnings and the output filename. Inspect the deformations in Blender or Mortal Works. If the surface hides the eyes, lips or fingers, use the editor’s guide tools to correct the fit. Keep local reports private if they contain sensitive file paths.

For a body fit, the automatic profile can be overridden with `--profile human`, `--profile animal`, `--profile monster` or `--profile robot`. The following commands use the same virtual environment. Use a compatible human output from the body example above.

```powershell
.\.venv\Scripts\python.exe Source/Engine/body_capture.py --list
.\.venv\Scripts\python.exe Source/Engine/body_capture.py out-body/Body.glb --clips Patrol_Walk_InPlace --runs output
.\.venv\Scripts\python.exe -B -m unittest discover -s Source/tests
```

[Setup CMU](Engine/setup_cmu.py) can add 20 recordings to the local bank. The Windows package includes the runtime and additional editor components for tracking and scene work. Keep generated runs, downloaded recordings and personal assets outside version control.

### Original editor demo

For the original 0.8.0.1 film I ran all three modes on the same unrigged Elara mesh. Body fitting produced 61 joints and 18 clips. Face fitting produced 14 controls. The combined GLB had 36 clips and matched the editor export byte for byte. I verified the export in Blender. Those counts describe this character, and vary with the input.

The [creator skeleton](Project/mortal/rig.gd#L41), shaders and motion scripts are excerpts from the Godot project. The full editor, character resources and optional tracking tools are available through the [Windows release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest).

[Study notes](../Docs/Study-notes.md) · [Project credits](../CREDITS.md) · [Distribution record](../Docs/Distribution.md)
