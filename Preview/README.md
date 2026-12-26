# The browser rig lab

This is the in-browser human fitter. For automatic garment fitting, standing quadrupeds, upright robots and monsters, or a Blender timeline, see [Windows R12](../Docs/R12.md). The browser uses its own 21-joint body rig and 137 actions.

[Open the lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab) · [Try the interactive lookbook](https://cognitojay.github.io/Mortal-Works-Studio/#tour) · [Explore the Windows riggers](../Source/README.md)

I built this preview to make a complete fitting pass possible in a browser. Elara and Cael begin as neutral meshes. The skeleton, weights, facial controls and animation are generated on your device.

## What happens when you build a rig

1. [Load and check the mesh](fit.mjs). I accept one self-contained GLB with triangle meshes and embedded images. The loader rejects existing rigs and external resources. It applies each part’s transform, centers the model and scales it to 1.78 m.
2. [Place guides](lab.mjs). The two presets have initial landmark positions. Other models start with estimates from the character’s proportions. Drag a blue point in either front view to move the corresponding guide on both sides. Orbit is for inspection.
3. [Fit the character](fit.mjs). Body fitting builds a 21-joint skeleton with up to four influences per vertex. Face fitting writes four relative shape keys for a smile, jaw opening, blink and brow raise. The two passes can run independently.
4. [Animate and export](lab.mjs). A pose becomes a 2.6-second clip with a return to rest. Reset the controls to save a neutral GLB. I check the serialized joint, expression and clip counts before offering the file. Textures may be resized to 2048 pixels. Ink shading stays in the viewer.

[Play the take on set](https://cognitojay.github.io/Mortal-Works-Studio/#stage) to see the result in context. The [stage preview](stage.mjs) reuses the rig and draws it over a still image. It keeps the feet at a fixed height in the frame as you resize the actor. Speed and placement are local preview controls.

The character should face +Z with Y up. Start with a neutral expression and arms clear of the torso. The preview fits human proportions. Loose sleeves, joined limbs and faces hidden by hair can give poor results. The [Windows edition](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest) adds finger fitting, more facial controls and detailed correction tools.

## Run locally

Serve the repository root over HTTP so the browser can load modules and compressed meshes. For example, with Python installed, run `python -m http.server 8000 --bind 127.0.0.1` and open [localhost](http://127.0.0.1:8000/). Use a current browser with WebGL 2 and gzip stream decompression. The site needs no API keys, build step or upload service.

## Test the deformation

With a recent version of Node.js, run this from the repository root.

```sh
node --test Preview/fit.test.mjs
```

The [tests](fit.test.mjs) run all three modes on each preset. They verify weight sums, sample the fingers on both hands during a reach, check the expression data and confirm that the animation returns to rest. They skip texture decoding. I check the textured result in the browser and use Blender to inspect exported motion.

I use [three.js 0.180.0](https://github.com/mrdoob/three.js/tree/r180) for the viewport, orbit controls and glTF input and output. [MIT notice](vendor/THREE-LICENSE.txt) · [Project credits](../CREDITS.md) · [Distribution record](../Docs/Distribution.md)
