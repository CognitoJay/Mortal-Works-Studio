# Distribution record · Windows preview 0.8.0.1

Created and developed by Jeremy Robb (CognitoJay).

I packaged the Windows application, local fitting tools, two character presets and selected Studio assets for this preview. Original project material remains © Jeremy Robb. This download does not grant a general license to redistribute my character assets, software or artwork. Third-party components retain their respective licenses.

| Included | Origin and notices |
| --- | --- |
| Editor and renderer | Godot 4.7.1, [engine and third-party licenses](../Godot-Licenses.txt). |
| Elara and Cael | Original character work based on Tencent Hunyuan 3D meshes. I confirmed rights to distribute these creator resources. The Studio actors are exports made with this editor. [Wardrobe credits](../Atelier/Credits.md) |
| Studio | Original procedural environments, Crownfall terrace and distant scenery, nine 3D sets including Beacon Point, eight background paintings, Afterimage music and built-in idle, greeting and looking motions. I used OpenAI image generation for background artwork. |
| Video sample | [Tango by Belen Gisele](Tango.md). I include the 39.8-second edited study clip under CC BY-SA 3.0 Unported. |
| Optional finger gestures | Handcraft by Kevin Ngo, adapted gesture data. [MIT license](../Handcraft/LICENSE) and [three.js notice](../Handcraft/NOTICE). |
| Local fitting runtime | CPython 3.13.17, NumPy, SciPy, Pillow, packaging, Numba and llvmlite. [Runtime notice](../Runtime/NOTICE.txt), [interpreter license](../Runtime/LICENSE.txt) and [sources](../Runtime/Sources.json). Package-specific license files accompany the libraries in Runtime/Lib in the Windows archive. |

## Separately downloaded components

[Setup Motion](Motion-tools.md) retrieves only the tools you select. The [manifest](../Tracking/Packages.json) lists the files and digests. Source projects include [MediaPipe](https://github.com/google-ai-edge/mediapipe), [OpenCV](https://github.com/opencv/opencv), [ONNX Runtime](https://github.com/microsoft/onnxruntime), [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), [DWPose](https://github.com/IDEA-Research/DWPose), [FFmpeg](https://ffmpeg.org/legal.html), [certifi](https://github.com/certifi/python-certifi), [protobuf](https://github.com/protocolbuffers/protobuf) and [FlatBuffers](https://github.com/google/flatbuffers). Their respective terms apply. The installer omits optional drawing imports in the MediaPipe vision package. You can use a separate installation of [Blender](https://www.blender.org/) for supported Blender operations.

## Development references

The [credits](../CREDITS.md) and [study notes](Study-notes.md) also describe earlier experiments. I excluded the Mazat and VRoid catalogue, ActionForge pack and derived performances, the private Midnight Tango scene, Atlas assets, private projects and user-supplied media from this download.