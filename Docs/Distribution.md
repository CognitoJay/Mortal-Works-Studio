# Mortal Works Studio · Distribution record

Created and developed by Jeremy Robb (CognitoJay).

## Browser preview and repository

I built the [interactive site](https://cognitojay.github.io/Mortal-Works-Studio/) around two neutral character meshes derived from my Windows presets. The site serves the fitting code, models, fonts, editor captures, scene previews and film from this repository. I use [three.js 0.180.0](https://github.com/mrdoob/three.js/tree/r180) for rendering, orbit controls and GLB import and export. The [three.js MIT license](../Preview/vendor/THREE-LICENSE.txt) accompanies the bundled library. The browser processes a local GLB on your device.

I publish [selected Windows source](../Source/README.md) alongside the browser project. Original code, character assets and artwork remain © Jeremy Robb. The bundled notices apply to their respective components.

## Windows R12 · 0.12.0

I packaged the Windows application, local fitting tools, two character presets and selected Studio assets for [the R12 release](https://github.com/CognitoJay/Mortal-Works-Studio/releases/tag/v0.12.0). Original project material remains © Jeremy Robb. This download does not grant a general license to redistribute my character assets, software or artwork. Third-party components retain their respective licenses.

| Included | Origin and notices |
| --- | --- |
| Editor and renderer | Godot 4.7.1, [engine and third-party licenses](../Godot-Licenses.txt). |
| Elara and Cael | Original character work based on Tencent Hunyuan 3D meshes. I confirmed rights to distribute these creator resources. The Studio actors are exports made with this editor. [Wardrobe credits](../Atelier/Credits.md) |
| Studio | Original procedural environments, Crownfall terrace and distant scenery, nine 3D sets including Beacon Point, eight background paintings, Afterimage music and built-in idle, greeting and looking motions. I used OpenAI image generation for background artwork. |
| Video sample | [Tango by Belen Gisele](Tango.md). I include the 39.8-second edited study clip under CC BY-SA 3.0 Unported. |
| Optional finger gestures | Handcraft by Kevin Ngo, adapted gesture data. [MIT license](../Handcraft/LICENSE) and [three.js notice](../Handcraft/NOTICE). |
| Local fitting runtime | CPython 3.13.17, NumPy, SciPy, Pillow, packaging, Numba and llvmlite. [Runtime notice](../Runtime/NOTICE.txt), [interpreter license](../Runtime/LICENSE.txt) and [sources](../Runtime/Sources.json). Package-specific license files accompany the libraries in Runtime/Lib in the Windows archive. |

## R12 body and motion tools

[Fit Body and Clothes, Test Walk and Motion Library](R12.md) use the bundled local runtime and an optional separate Blender installation. Windows includes the R12 external fitting engine and the Studio editor with its own compatible motion menu. The 137 included actions come from 120 body performances and 17 in-place alternatives. The editor and web lab use MWM1 and the Windows launcher uses MWM2. Both contain derived motion data. The generation models, prompts, private motion masters, original test characters and individual test scenes are excluded.

## Separately downloaded components

**Setup CMU.cmd** optionally retrieves 20 BVH recordings from [the pinned conversion mirror](https://github.com/una-dinosauria/cmu-mocap/tree/09a07f54f3bbb58797325f009282d0b2048a2871) and compares them with the [recorded hashes](https://github.com/CognitoJay/Mortal-Works-Studio/blob/main/Source/Engine/cmu_clips.json). Credit goes to the [Carnegie Mellon University Graphics Lab Motion Capture Database](https://mocap.cs.cmu.edu/) and Bruce Hahne for the 2010 BVH conversion. These recordings are separate downloads.

[Setup Motion](Motion-tools.md) retrieves only the tools you select. The [manifest](../Tracking/Packages.json) lists the files and digests. Source projects include [MediaPipe](https://github.com/google-ai-edge/mediapipe), [OpenCV](https://github.com/opencv/opencv), [ONNX Runtime](https://github.com/microsoft/onnxruntime), [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), [DWPose](https://github.com/IDEA-Research/DWPose), [FFmpeg](https://ffmpeg.org/legal.html), [certifi](https://github.com/certifi/python-certifi), [protobuf](https://github.com/protocolbuffers/protobuf) and [FlatBuffers](https://github.com/google/flatbuffers). Their respective terms apply. The installer omits optional drawing imports in the MediaPipe vision package. You can use a separate installation of [Blender](https://www.blender.org/) for supported Blender operations.

## Development references

The [credits](../CREDITS.md) and [study notes](Study-notes.md) also describe earlier experiments. I excluded the Mazat and VRoid catalogue, ActionForge pack and derived performances, the private Midnight Tango scene, Atlas assets, private projects and user-supplied media from the public editions.
