# R13 test record

[Watch the actual speech renders](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#speech) · [How face fitting works](Face-rigging.md) · [Run your own test](Performance.md)

## What changed on a fitted character

The integration tests started with 48 existing skinned characters and nine fresh body outputs. The nine reruns matched their body baselines byte for byte. The face pass on the resulting 57 actors preserved **2,534 joints, 7,890,054 weighted rows, 787 clips and 7,659 animation tracks** across the set. Garment checks included 532,192 weighted rows. Playback checks sampled 9,805,824 positions across 918 frames. All 57 dialogue GLBs were opened in Blender 5.2.

An aligned 58,665-vertex shirt on an existing 54-joint skeleton went through 21 actions at 11 sample times each. Those 13,551,615 vertex observations check continuity. They cannot rule out every cloth collision or judge the appearance of a crease.

## Face and speech

| Fixture group | Fits |
| --- | ---: |
| Skinned bodies | 57 |
| Heads, masks and busts | 36 |
| Dental arrangements | 42 |
| Initially open mouths | 36 |
| Unequal arrangements | 14 |
| Motion-library cases | 3 |
| **Total** | **188** |

The fit suite covered all 18 speech shapes, 7,896 M/B/P checks and playback rates of 24, 25, 30, 48, 50 and 60 fps. It exercised 78 imported and 78 generated lines. Physical edge checks apply where the model has measurable lip rails. The fixture total includes controlled variations of the same geometry.

The original open-mouth check passed 32 of 36. After adjusting folded lip depth and how interior pieces are grouped, all 36 passed. Fine mouth lining can still briefly show on complex layered meshes. Inspect fast consonants and the widest opening in profile.

## In the Windows application

- The desktop integration ran raw human, fox, monster and robot inputs, a separate garment and a skirt. A controlled face-worker failure left the finished body intact. Retrying succeeded. A three-pixel lip correction refitted into a new project and survived reopening.
- The public package staging run exercised 225 Studio checks, 17 workspace controls, seven environment checks, 53 Cael and 57 Elara checks, 30 dialogue checks, 17 landmark and project checks, 47 garment checks and ten tracking checks. After adding Dramatic delivery, the 53 Cael and 30 dialogue checks ran again with zero failures.
- The five-actor demonstration comprises five 1080 × 1080 renders at 30 fps, 264 frames each, with AAC audio. Studio rendered the five takes separately. The comparison aligns them to a single soundtrack. Studio supports four simultaneous actors in a scene.
- Three photos and 38 video poses each produced a 100-frame Cael take with 49 rotation channels and root motion. An early obscured two-person interval failed. A clearer partner-dance interval produced two 62-frame takes with 22 moving channels each. Hand confidence and occlusion still need review.
- Browser tests exercised fitting, motion and reset on both presets. Desktop and phone-width Edge checks covered the site, gallery and speech player. The offline lookbook also played the sound-enabled file.

## What to inspect on your own model

Check eyes under hair, eyelid travel on painted eyes, inner lips, teeth and mouth lining. Inspect straps, cuffs, shoulders and the opposite side of a skirt during a cross-step. A fused strap cannot be tightened independently. Clothing tests cover supported human fits. Quadruped garments, additional limbs and arbitrary facial topology have no blanket guarantee. Keep source projects and review the actual motion before delivery.
