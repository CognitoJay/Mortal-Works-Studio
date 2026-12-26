# Studio R13 source guide

[Windows release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.13.0) · [Face fitting case study](../Docs/Face-rigging.md) · [Validation](../Docs/Validation.md)

This directory publishes selected implementation files. Use the Windows release for a working desktop application. It carries the packaged host, art, fonts, Python environments, vision and English speech models. This source selection cannot rebuild the complete Windows distribution on its own.

## Follow one character

| Step | Entry point |
| --- | --- |
| Choose the input and fit mode | [Blacksite fit session](Blacksite/Interface/fit_session.gd) and [rig menu](Blacksite/Interface/rig_menu.gd) |
| Handle a raw mesh and a separate garment | [Studio worker](Blacksite/Bridge/Engine/studio_worker.py), [clothing bridge](Blacksite/Bridge/Engine/clothing.py), [shoulder](Engine/shoulder_fit.py) and [garment](Engine/garment_fit.py) |
| Identify a face | [Measurement](Face/Engine/builder.py), [portrait](Face/Engine/portrait_scan.py), [profile views](Face/Engine/profile_view.py), [mechanism](Face/Engine/mechanism.py) |
| Map the rig back to the actor | [Inheritance](Face/Engine/inheritance.py) and [Studio mapping](Face/Engine/studio_format.py) |
| Generate and edit speech | [Jobs](Face/Engine/jobs.py), [cue sheet](Face/Engine/cue_sheet.py), [delivery](Face/Engine/delivery.py) and [dialogue editor](Face/Desk/dialogue.gd) |
| Review and deliver | [Movie](Face/Engine/movie.py), [Blender board](Face/Engine/blender_board.py), [creator joint mapping](Engine/stage_joints.py) |

The face worker has a separate runtime and dependency set. A supported skinned body bypasses replacement binding. A fresh raw fit produces a body result that can be reused if the face stage needs another attempt. The native editor manages the project, waveform controls and applying a dialogue take to motion.

## Earlier command-line tools

The standalone [rig_character.py](rig_character.py) entry point exercises the earlier fitter. Use **Face Rig** in R13 for the detailed speech workflow. To test a body from the repository root with 64-bit Python 3.13 and a fresh output directory run

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Source/requirements.txt
.\.venv\Scripts\python.exe Source/rig_character.py character.glb out-body --mode body
```

Inspect the fit report and the output in Blender. Keep source models, reports with local paths and optional recordings out of version control. The [browser lab](../Preview/README.md) has its own JavaScript implementation. [Distribution details](../Docs/Distribution.md)
