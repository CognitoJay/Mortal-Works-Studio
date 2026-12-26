# Mortal Works Studio R13 · Credits

Created and developed by **Jeremy Robb (CognitoJay)**.

## Face and performance

The integrated face fitter uses [Google MediaPipe Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker) for portrait evidence and [PocketSphinx](https://pocketsphinx.readthedocs.io/en/latest/) for local English alignment. Windows speech synthesis uses voices installed on the computer. The application includes the Face notices, package records and the original Nia, Moss and Aster example models under **Face**.

The [five-character comparison](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#speech) uses one original English reading generated with OpenAI Sound. Timing was edited for the demonstration. Mortal Works Studio animated and rendered the characters. FFmpeg assembled the synchronized view. The shots of the dancers retain the [Tango attribution and licence](Docs/Tango.md).

## Tools and character assets

| Credit | How I used the work |
| --- | --- |
| [three.js contributors](https://github.com/mrdoob/three.js/tree/r180) | I use three.js 0.180.0 for the [browser rig lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab), including orbit controls, GLB import and export. I wrote the [fitting and deformation code](Preview/fit.mjs) for this preview. [MIT license](Preview/vendor/THREE-LICENSE.txt) |
| [Godot Engine contributors](https://godotengine.org/license/), including Juan Linietsky and Ariel Manzur | I built the editor, 3D preview and Windows application in Godot. [Engine notices](Godot-Licenses.txt) |
| [Tencent Hunyuan 3D](https://3d.hunyuan.tencent.com/) | I started with Hunyuan base meshes for Elara and Cael, then built the sculpting, fitting and rigging controls around them. |
| [Kevin Ngo · Handcraft](https://github.com/kevintngo/handcraft/tree/af2c578e6489afe88bf5dcc092a5da5cac11be68) | I adapted the hand animations into an optional layer for individual fingers. [Handcraft license](Handcraft/LICENSE) · [three.js authors’ notice](Handcraft/NOTICE) |
| [Google MediaPipe](https://github.com/google-ai-edge/mediapipe) | I use its pose and hand trackers to find joints in pictures and video. |
| [DWPose authors](https://github.com/IDEA-Research/DWPose) and [Megvii · YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) | I use YOLOX to locate two performers and DWPose to follow their joints. [Model files](https://huggingface.co/yzd-v/DWPose/tree/main) |
| [Microsoft ONNX Runtime](https://onnxruntime.ai/), [DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) and [OpenCV](https://opencv.org/) | I use ONNX Runtime to run the tracking models, DirectML for Windows GPU acceleration and OpenCV to estimate camera movement. |
| [FFmpeg contributors](https://ffmpeg.org/) | I use ffprobe to inspect recordings and FFmpeg to read frames and export movies. |

## Motion study and private prototypes

**[Maravilla Labs LLC · Mazat](https://github.com/maravillalabs/mazat)** helped me build the first anime wardrobe. I used Mazat’s tools to assemble characters from parts made with **[pixiv · VRoid Studio](https://vroid.com/en/studio/guidelines)**. I kept the original artists’ credits and asset notices wherever available. Some avatars had no author listed.

**ActionForge** provided the motion pack I studied for walking, weight shifts and arm movement. I adapted clips from it for private samples, including the anime idle and greeting.

**[Belen Gisele · *Tango*](https://commons.wikimedia.org/wiki/File:Tango.ogv)** was my reference for *Midnight Tango*. I used the first 39.8 seconds, brightened the image and removed the audio. I then estimated the dancers’ movements and transferred the performance to Ice and Jay. The excerpt, study frames and adapted dance motion retain the [CC BY-SA 3.0 Unported](https://creativecommons.org/licenses/by-sa/3.0/) license. I created the score separately. The Windows release includes the [edited reference excerpt](Docs/Tango.md). Ice and Jay’s finished performance stays in my private build. [Full license](https://creativecommons.org/licenses/by-sa/3.0/legalcode)

I used **[World Labs · Atlas](https://atlas.worldlabs.ai/)** for the Lantern Market survey and two background images, and **[Terrain3D](https://github.com/TokisanGames/Terrain3D)** to shape the coastline at Beacon Point. My earlier Greywater work supplied actors and sets for staging tests. I also used OpenAI image generation for background art.

## Development and inspiration

I used [Blender](https://www.blender.org/) and the [Python](https://www.python.org/) scientific and imaging libraries to prepare models, fit rigs and test exports. [Humanoit](https://github.com/azakhary/humanoit) by [Avetis](https://github.com/azakhary) influenced the editing controls and the way I approached eyes, hands and clothing. [Neural Face Rigging](https://arxiv.org/abs/2305.08296) inspired my work on editable facial expressions. I also explored masks and guide cages in earlier prototypes and evaluated [NeDO](https://github.com/Ni-zav/nedo-blender) for clothing simulation.

The [R13 study notes](Docs/Study-notes.md) describe how these ideas were tested in the application. The [distribution record](Docs/Distribution.md) lists the components of the browser and Windows editions.

## Body performance libraries

The 120 original body performances were generated for Mortal Works with [NVIDIA Kimodo SOMA RP v1.2](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2) and the [Qwen adapter](https://github.com/ubaada/kimodo-qwen-adapter). Seventeen in-place alternatives bring the included library to 137 actions.

The optional 20 human recordings come from the [Carnegie Mellon University Graphics Lab Motion Capture Database](https://mocap.cs.cmu.edu/). Thanks to Bruce Hahne for the 2010 BVH conversion and to the [CMU motion archive maintainers](https://github.com/una-dinosauria/cmu-mocap/tree/09a07f54f3bbb58797325f009282d0b2048a2871). [Body and motion guide](Docs/R12.md)
