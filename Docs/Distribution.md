# What ships in Studio R13

**Created and developed by Jeremy Robb (CognitoJay).** Original project work remains © Jeremy Robb. Publication does not grant general redistribution rights for the software, character assets or artwork. Third-party material retains its own terms.

## Windows 0.13.0

The [portable package](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.13.0) contains the Blacksite host, its creator and Studio resources, body and garment tools, an isolated face worker and an offline lookbook. The Face directory includes the three original examples Nia, Moss and Aster. Its **CREDITS.md**, **Licenses**, **Runtime** and **Vision** directories document the exact packages and notices.

Face measurements use [MediaPipe Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker) and its task model. [PocketSphinx](https://pocketsphinx.readthedocs.io/en/latest/) supplies the English dictionary, model and alignment. The local speech bridge uses installed Microsoft voices. No Windows voices are bundled. The five performance clips and comparison use a synthesized demonstration recording. Evaluation meshes remain separate from the public examples.

| Included | Origin and notices |
| --- | --- |
| Editor and renderer | Godot 4.7.1, [engine and third-party licenses](../Godot-Licenses.txt). |
| Elara and Cael | Original character work based on Tencent Hunyuan 3D meshes. I confirmed rights to distribute these creator resources. The Studio actors are exports made with this editor. [Wardrobe credits](../Atelier/Credits.md) |
| Studio | Original procedural environments, Crownfall terrace and distant scenery, nine 3D sets including Beacon Point, eight background paintings, Afterimage music and built-in idle, greeting and looking motions. I used OpenAI image generation for background artwork. |
| Video sample | [Tango by Belen Gisele](Tango.md). I include the 39.8-second edited study clip under CC BY-SA 3.0 Unported. |
| Optional finger gestures | Handcraft by Kevin Ngo, adapted gesture data. [MIT license](../Handcraft/LICENSE) and [three.js notice](../Handcraft/NOTICE). |
| Local fitting runtime | CPython 3.13.17, NumPy, SciPy, Pillow, packaging, Numba and llvmlite. [Runtime notice](../Runtime/NOTICE.txt), [interpreter license](../Runtime/LICENSE.txt) and [sources](../Runtime/Sources.json). Package-specific license files accompany the libraries in Runtime/Lib in the Windows archive. |

## Website and public source

The [browser preview](https://cognitojay.github.io/Mortal-Works-Studio/) includes two human presets, a client-side rig lab, selected motion data, a still-image stage and the R13 films. It uses [three.js 0.180.0](https://github.com/mrdoob/three.js/tree/r180) under its [MIT notice](../Preview/vendor/THREE-LICENSE.txt). The lab reads local models on the device. The [source collection](../Source/README.md) contains selected Windows components. The release archive includes the required models, editor resources and workers.

## Motion data

The included bank contains 120 generated performances and 17 in-place variants. Studio and the browser use MWM1. The Windows motion launcher uses MWM2. Generation weights, prompts, private masters and test actors are excluded.

## Separately downloaded components

**Setup CMU.cmd** optionally retrieves 20 BVH recordings from [the pinned conversion mirror](https://github.com/una-dinosauria/cmu-mocap/tree/09a07f54f3bbb58797325f009282d0b2048a2871) and compares them with the [recorded hashes](https://github.com/CognitoJay/Mortal-Works-Studio/blob/main/Source/Engine/cmu_clips.json). Credit goes to the [Carnegie Mellon University Graphics Lab Motion Capture Database](https://mocap.cs.cmu.edu/) and Bruce Hahne for the 2010 BVH conversion. These recordings are separate downloads.

[Setup Motion](Motion-tools.md) retrieves only the tools you select. The [manifest](../Tracking/Packages.json) lists the files and digests. Source projects include [MediaPipe](https://github.com/google-ai-edge/mediapipe), [OpenCV](https://github.com/opencv/opencv), [ONNX Runtime](https://github.com/microsoft/onnxruntime), [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), [DWPose](https://github.com/IDEA-Research/DWPose), [FFmpeg](https://ffmpeg.org/legal.html), [certifi](https://github.com/certifi/python-certifi), [protobuf](https://github.com/protocolbuffers/protobuf) and [FlatBuffers](https://github.com/google/flatbuffers). Their respective terms apply. The installer omits optional drawing imports in the MediaPipe vision package. You can use a separate installation of [Blender](https://www.blender.org/) for supported Blender operations.

## Development references

The [credits](../CREDITS.md) and [study notes](Study-notes.md) also describe earlier experiments. The distribution excludes the Mazat and VRoid catalogue, ActionForge pack and derived performances, the private Midnight Tango scene, Atlas assets, private projects and user-supplied media from the public editions.
