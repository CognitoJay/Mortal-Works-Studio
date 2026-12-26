# Browser rig lab

[Open the lab](https://cognitojay.github.io/Mortal-Works-Studio/#lab) · [Watch the Windows speech demo](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#speech) · [Motion formats](Motions.md)

The lab fits an unrigged human GLB in the browser. It can build a 21-joint body, four facial expressions or both. For dialogue, garment fitting, nonhuman actors and detailed face controls use [Windows R13](../Docs/R13.md).

Choose Elara or Cael, or open a self-contained GLB with embedded images and triangle geometry. Use a neutral human facing +Z with Y up and arms away from the torso. Previously skinned models and external file references are rejected. Align the guides and build the rig. The [fitter](fit.mjs) limits each vertex to four joint influences and builds relative smile, jaw, blink and brow targets.

Use the [editor](lab.mjs) to pose the character or choose an action. A custom pose returns to rest over 2.6 seconds. Reset before export for a neutral result. Images can be reduced to 2048 pixels. The viewer’s ink effect and [stage](stage.mjs) panorama stay in the preview. The exported GLB contains the fitted model and selected animation.

## Development

Serve the repository root with `python -m http.server 8000 --bind 127.0.0.1`. Open [localhost](http://127.0.0.1:8000/) with WebGL 2 and gzip stream support. Run `node --test Preview/fit.test.mjs` from the root to exercise the two presets, influence sums, movement, expression keys and motion reset. Tests skip texture decoding, so check the rendered model too.

[Three.js licence](vendor/THREE-LICENSE.txt) · [Credits](../CREDITS.md)
