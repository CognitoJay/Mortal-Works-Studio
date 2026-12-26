# Mortal Works Studio · Study notes

**Created and developed by Jeremy Robb (CognitoJay).**

I wanted to be able to take a model I liked, give it a face I could animate, and put it on a stage. I also wanted to get halfway through a scene, decide the smile was wrong and fix it without starting over. That last part shaped a lot of the decisions I made in Mortal Works.

[Try the riggers](https://cognitojay.github.io/Mortal-Works-Studio/#lab) · [Browser](#rigging-in-the-browser) · [Face](#facial-rigging) · [Body](#body-and-hands) · [Editor](#character-editor) · [Wardrobe](#anime-and-clothing) · [Motion](#movement-from-reference) · [Studio](#stage-and-sound) · [Export](#export-and-verification) · [Credits](../CREDITS.md)

## Rigging in the browser

I wanted someone to be able to open a link, move an elbow guide and see what it does to a hand. I wrote a [browser fitter](../Preview/fit.mjs) that starts from a neutral mesh and builds a skeleton and expression controls on the device. I used [three.js r180](https://github.com/mrdoob/three.js/tree/r180) to display the mesh and read and write GLB.

An early test passed the file checks and still stretched Elara’s fingers when she lifted her arms. The influence of the forearm ended too close to the wrist. As the distance grew, the fingertips picked up weight from the pelvis. I extended the fitting region past the wrist and measured how far the mesh edges stretched during a reach. I also checked the animation in Blender. That experience changed what I look for when I test a rig.

The [Windows fitters](../Source/README.md) go further. They estimate anatomical landmarks, fit individual fingers and build a wider range of expressions. I use the same two characters to compare the results.

## Facial rigging

### What I took from Neural Face Rigging

One of my inspirations was *[Neural Face Rigging for Animating and Retargeting Facial Meshes in the Wild](https://arxiv.org/abs/2305.08296)* (2023), by Dafei Qin, Jun Saito, Noam Aigerman, Thibault Groueix and Taku Komura. The authors also published their [NFR implementation](https://github.com/dafei-qin/NFR_pytorch).

What interested me was keeping expressions understandable to an artist even when two faces have completely different geometry. I wanted to be able to raise an eyebrow, close one eye or soften a smile on either character.

I took a different route in Mortal Works. My fitter measures the face, lets me adjust guides around the eyes, nose and lips, and saves each supported expression as a set of changes to the original mesh. I can mix those changes or return to neutral. I didn’t use NFR’s network, training code, datasets or weights.

One test I like is to close one eye, add a small smile and open the jaw slightly. I watch the opposite eyelid and the corners of the mouth. It’s easy to miss a problem there if I only look at one expression at a time.

### Masks, cages and the surface underneath

In earlier prototypes I explored using a mask to limit which vertices could move and a guide cage to transfer a deformation between faces. The tricky part was working out which surface I was looking at. A painted eye can look convincing from the front and still have no eyeball to rotate. A dark line between the lips doesn’t tell me whether there’s a mouth behind it.

These are some of the references I considered when deciding what to test.

| Reference | What I wanted to understand |
| --- | --- |
| Blender [BMesh](https://docs.blender.org/api/current/bmesh.types.html) and [Rigify face rigs](https://github.com/blender/blender/tree/main/scripts/addons_core/rigify/rigs/face) | How can I move the upper and lower lids while keeping their shared corners and texture seams intact? |
| [OpenSeeFace](https://github.com/emilianavt/OpenSeeFace) and [MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) | How far can I trust visible landmarks before I need to inspect the mesh itself? |
| [libigl ARAP](https://github.com/libigl/libigl/blob/main/include/igl/arap.h) | Can I move a small patch of the face without pulling the cheek or a separate piece of geometry along with it? |
| [Tight Inclusion](https://github.com/Continuous-Collision-Detection/Tight-Inclusion) and [Jonathan Shewchuk’s robust predicates](https://www.cs.cmu.edu/~quake/robust.html) | What happens if two surfaces pass through each other between the frames I’m checking? |
| [Epic OpenRigLogic](https://github.com/EpicGames/OpenRigLogic) and [Momentum Human Rig](https://github.com/facebookresearch/MHR) | Which controls can I reuse across characters, and which measurements belong to one particular face or body? |

## Body and hands

In [R12](R12.md) I compared 34 characters under the same 20 recordings in two builds. Checking an arm lift helped isolate shoulder grooves, but a cartwheel exposed a different failure. An upper arm can twist almost half a turn without moving the elbow or wrist very far. The hand can follow the intended path while the sleeve folds in on itself. I now check the surface as well as the joint positions.

I started with base meshes for **Elara and Cael** from [Tencent Hunyuan 3D](https://3d.hunyuan.tencent.com/). In a separate Elara study I used [Blender Studio Human Base Meshes](https://download.blender.org/demo/asset-bundles/human-base-meshes/) 1.4.1 to examine the topology around the neck and the way it met a high collar.

I looked at [Reallusion AccuRIG](https://www.reallusion.com/auto-rig/accurig/default.html) for the sequence of placing joints, checking the fit and correcting mistakes. I also considered [a UniRig conversion](https://huggingface.co/ChrisColeTech/unirig). In Mortal Works I check the model for an existing skin and skeleton, estimate joint positions, then let the artist adjust them from the front and side. Up to four joints can influence each vertex.

Hands are a good test of whether a rig really fits. I curl each finger separately, rotate the wrist and bend the elbow. The weights can add up perfectly while the ring finger still drags the little finger with it. If the fingers are fused in the source mesh, I may have to repair the model first.

[Kevin Ngo’s Handcraft](https://github.com/kevintngo/handcraft/tree/af2c578e6489afe88bf5dcc092a5da5cac11be68) gave me 64 hand animations sampled at 60 frames per second. I adapted them so I can change the fingers while keeping the wrist and arm movement from a recording. The [Handcraft license](../Handcraft/LICENSE) and [three.js notice](../Handcraft/NOTICE) accompany the tracks.

## Character editor

I liked how clean [Humanoit](https://humanoit.dev/) felt. Looking through [the source](https://github.com/azakhary/humanoit/tree/29ef3b4d429ff6211194d36fe369158e784d0e1c) by [Avetis](https://github.com/azakhary) and contributors helped me pin down why. In the [demonstration](https://video.twimg.com/amplify_video/2133211746189922305/vid/avc1/1920x1080/_6E1hlqokYXMovEn.mp4), the close-ups around 25 and 50 seconds were particularly useful for studying the eyelid, the wet edge of the eye and the rim of the iris.

| What I studied | How it influenced Mortal Works |
| --- | --- |
| [Facial landmarks](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/head/landmarks.js), [hand detail](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/extremities/hand-detail.js) and [measurement](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/docs/reference-fit.md) | I put guides over the feature I’m adjusting. When I change leg proportions, I also check what happens to the character’s height. |
| [Gaze](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/portrait/eye-motion.js), [cornea](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/portrait/cornea.js) and [scattering](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/precision/scatter.js) | I compare the face in front and side lighting. I want a crisp highlight on the eye and softer light on the surrounding skin. |
| [Hair](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/docs/hair.md) and [garment drafting](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/clothing/pattern-mesh.js) | I wanted to keep the guides editable after I’d generated the hair or fitted the clothing. |
| [State encoding](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/state/binary.js), [export](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/src/app/export.js) and [licensing](https://github.com/azakhary/humanoit/blob/29ef3b4d429ff6211194d36fe369158e784d0e1c/LICENSES.md) | I keep an editable design alongside the portable model, with the relevant credits and usage terms. |

I also looked at [GroomLab](https://github.com/thekesslereffect/groomlab) for hair and [three-mesh-bvh](https://github.com/gkjohnson/three-mesh-bvh) for mesh queries. I built the interface in Godot. The blue lighting, angled panels and geometric overlay on half of the face grew out of my own experiments with the look of Mortal Works.

## Anime and clothing

A separate top gives the fitter a surface it can move closer to the shoulder. A strap fused to the torso has no independent surface. On a walking skirt, fitting the weights reduced the number of frames with skin intersections only slightly. For a short take I can check the legs and hands between frames and save an extra Blender correction for that motion. Retiming the take invalidates the correction.

### Mazat and the first anime wardrobe

I used [Mazat](https://github.com/maravillalabs/mazat) by Maravilla Labs LLC to assemble the first anime catalog in my private Atelier build. I worked from [revision 3e302c4](https://github.com/maravillalabs/mazat/tree/3e302c4f6d75c6895d992b9645b46f5bff89cb81) and put together 42 starting characters. What I wanted to bring back to the realistic editor was the ability to try an outfit on another character without losing either character’s face or proportions.

| Part of Mazat | What I used it for |
| --- | --- |
| [catalog.js](https://github.com/maravillalabs/mazat/blob/3e302c4f6d75c6895d992b9645b46f5bff89cb81/src/catalog.js) and [avatar.js](https://github.com/maravillalabs/mazat/blob/3e302c4f6d75c6895d992b9645b46f5bff89cb81/src/avatar.js) | I selected a base character, adjusted the sculpt and kept the original avatar metadata. |
| [wardrobe.js](https://github.com/maravillalabs/mazat/blob/3e302c4f6d75c6895d992b9645b46f5bff89cb81/src/wardrobe.js) | I checked which pieces fit together and which panels could be dyed. A dress needs to replace both the top and the bottom. |
| [compose.js](https://github.com/maravillalabs/mazat/blob/3e302c4f6d75c6895d992b9645b46f5bff89cb81/src/compose.js) and [fit.js](https://github.com/maravillalabs/mazat/blob/3e302c4f6d75c6895d992b9645b46f5bff89cb81/src/fit.js) | I assembled the pieces and studied how the shape underneath affected the fit. I built separate joint mappings and fitted versions for the realistic bodies. |
| [Mazat’s Godot guide](https://mazat.maravilla.fun/docs/godot/) and [Godot VRM](https://github.com/V-Sekai/godot-vrm) | I compared ways of moving a character between editors. In Mortal Works I use animated GLB files for Studio and a neutral VRM for avatar use. |

A coat can look fine until the character waves. To see what was really changing, I photographed each outfit with the same body, camera and joint positions. I checked the front, the back and a greeting pose. The sleeves, waist and tops of the boots were the first places I looked.

I kept the original artist information from the private catalog, including blank author fields where a name was missing. I checked the [MIT license](https://github.com/maravillalabs/mazat/blob/main/LICENSE) for the code, [Mazat’s asset notes](https://mazat.maravilla.fun/docs/license/) and [pixiv’s VRoid Studio guidelines](https://vroid.com/en/studio/guidelines) separately. I left the VRoid-derived parts, textures and sample characters out of the public edition.

### Pattern cutting and cloth

I evaluated [NeDO Blender](https://github.com/Ni-zav/nedo-blender) for clothing simulation. In my own pattern editor I experimented with drafting in millimeters, pairing seams and reopening an unfinished pattern. With the Wayfarer outfit I connected some of those measurements to the 3D garment. The fabric follows the skeleton, so I still check for intersections when an arm bends or a shoulder rises.

My other references included [Robust Skin Weights Transfer](https://github.com/rin-23/RobustSkinWeightsTransferCode), Clothy3D, Fabric001, [Material Maker](https://www.materialmaker.org/), [mGear](https://www.mgear-framework.com/) and Armature. I also considered [NVIDIA Warp](https://github.com/NVIDIA/warp), [Newton](https://github.com/newton-physics/newton) and AC9 cloth simulation. I kept those alternatives separate from the editor.

## Movement from reference

### One performer

I started with a simple idea. If I had a handful of pictures of a character at different points in a movement, could I work out where the bones should be and fill in the gaps?

I tried that in *Step and Wave* and *Rally*. I used [MediaPipe Pose Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) and [Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) to estimate the joints, then fitted the motion to the character. I wanted people to supply their own pictures or video, arrange the poses in sequence and choose the speed. The editor can work from a pose sheet or separate images.

Walking exposed a problem. The motion could be smooth and still look like a crouch. I started looking at when the supporting leg straightened, how the hips carried the body forward and whether the planted foot stayed in place. The 85 clips in my **ActionForge** pack gave me a comparison for stride and follow-through. I also adapted some of those clips for private animation samples. I left them out of the public edition.

### Two performers

For a pair, I needed to keep track of who was who when the performers crossed. I used [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) to find people and [DWPose](https://github.com/IDEA-Research/DWPose) to estimate their joints. I used the [ONNX models](https://huggingface.co/yzd-v/DWPose/tree/main) with [ONNX Runtime](https://onnxruntime.ai/) and [DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html), and [OpenCV](https://opencv.org/) to estimate camera movement from the background.

I wanted to be able to assign each performer to a character, move them together and keep their feet on the same floor. For a dance, I also had to estimate how far apart their bodies were and where their hands met. A turn can look convincing from the original camera while the hands miss each other by several inches. That’s why I check the same moment from the side. A single camera still leaves me guessing about depth and anything hidden behind a partner.

### Dance references

- I based *Midnight Tango* on **[Belen Gisele, *Tango*](https://commons.wikimedia.org/wiki/File:Tango.ogv)**. I used the first 39.8 seconds, brightened the picture, removed the audio and transferred the dancers’ movement to Ice and Jay. I estimated the hidden steps and the placement of their hands. The excerpt, study frames and adapted dance motion retain the [CC BY-SA 3.0 Unported](https://creativecommons.org/licenses/by-sa/3.0/) license. [Full license](https://creativecommons.org/licenses/by-sa/3.0/legalcode)
- I used a silent nine-second excerpt from **[Photosbal, *Tango in Bruxelles Vincent Maryline*](https://commons.wikimedia.org/wiki/File:Tango_in_Bruxelles_Vincent_Maryline.ogv)** to test how well I could follow a couple in a crowd. It’s licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
- I also looked at **[RG72, *Tango dum la Nacia Vespero en la 99-a UK*](https://commons.wikimedia.org/wiki/File:Tango_dum_la_Nacia_Vespero_en_la_99-a_UK.webm)** ([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)) and **[Polygoon Hollands Nieuws, *Demonstratie van de tango 1930*](https://commons.wikimedia.org/wiki/File:Demonstratie_van_de_tango_1930.ogv)** ([CC BY-SA 3.0 NL](https://creativecommons.org/licenses/by-sa/3.0/nl/)) to compare framing and visibility. Only Belen Gisele’s recording supplied movement for *Midnight Tango*.

## Stage and sound

One of my first problems in Studio was that the characters didn’t look like they belonged in their surroundings. I started placing a foot next to a visible edge in the floor and moving the camera sideways. That made it much easier to see whether the problem was the foot placement, the scale of the set or the perspective of the backdrop.

I used **Greywater** actors and locations to test a courtyard, an interior and a waterfront. With [World Labs Atlas](https://atlas.worldlabs.ai/) I explored Lantern Market and made two background images. I used [Terrain3D 1.1.0](https://github.com/TokisanGames/Terrain3D/releases/tag/v1.1.0-stable) in a separate Godot project to build the coastline at Beacon Point.

For **Crownfall**, I wanted a view over a kingdom. I built a terrace where the actors could stand and used landscape art in the distance. I used OpenAI image generation for background paintings. The terrace gives me room to move the camera, although a wide move can still reveal how the distant layers fit together.

I developed **Mortal Arc** for the editor’s lettering and used synthesized music for **Afterimage** and **Night Crossing**. I made the score for *Midnight Tango* separately from the reference recording.

## Export and verification

I don’t consider an export finished until I can open it outside Mortal Works and see the character move. These are the tools I use to check that.

| Tools and formats | What I check |
| --- | --- |
| [Godot Engine](https://godotengine.org/) 4.7.1 | I reopen a saved character in a clean profile and compare the neutral face, the pose and the edited proportions. |
| [Python](https://www.python.org/), [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), [Pillow](https://python-pillow.org/), [Numba](https://numba.pydata.org/) and [llvmlite](https://llvmlite.readthedocs.io/) | I use these for numerical fitting, image processing and the calculations behind the rig and motion tools. |
| [Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html), [glTF Validator](https://github.com/KhronosGroup/glTF-Validator), [Blender](https://www.blender.org/) and [glTF Blender I/O](https://github.com/KhronosGroup/glTF-Blender-IO) | I check the file structure, then open the model in Blender and inspect the skeleton, weights, expressions and animation. A file can pass validation and still have a bad shoulder. |
| [VRM 1.0](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_vrm-1.0/README.md), [MToon](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_materials_mtoon-1.0/README.md) and [avatar metadata](https://vrm.dev/en/licenses/1.0/) | I check the neutral pose, bone assignments, gaze, expression controls, author and usage information. |
| [Node.js](https://nodejs.org/), [three.js](https://github.com/mrdoob/three.js), [pixiv three-vrm](https://github.com/pixiv/three-vrm) and [fast-png](https://github.com/image-js/fast-png) | I use a second avatar reader to catch broken textures, incorrect rest poses and missing expression bindings. |
| [FFmpeg and ffprobe](https://ffmpeg.org/documentation.html) | I inspect the source recordings and check the frame count, duration, picture size and sound of the finished movie. |
