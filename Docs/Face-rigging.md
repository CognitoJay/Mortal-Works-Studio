# How Mortal Works finds a face

[Watch all five with sound](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#speech) · [Cael](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cael) · [Monster](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#monster) · [Robot](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#robot) · [Fox](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#fox) · [Dog](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cur)

[![Cael with a smile and the fitted guides](../Review/R13/smile.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#smile)

Ask five characters to say “Back up!” A human needs a brief lip seal on **B**. A dog has to close a much longer seam. A rigid faceplate cannot make that shape, but it can close a sliding panel. R13 separates **what the line asks for** from **what the mesh can move**. That is why the speech editor can use the same cues on all five.

## 1. Find the moving head

[Orientation](../Source/Face/Engine/orientation.py) establishes a working frame for the head. The fitter can measure a face in that frame and return its offsets to the model’s coordinates. On a skinned actor the head and its influences help limit the search. A detached head, a bust and a character with a moving torso present different boundaries.

The fit starts with [builder.py](../Source/Face/Engine/builder.py). Its measurement pass checks the surface and how the parts connect. A character drawn as one material may still have separate shells for eyes, teeth or mechanical fittings. Splitting those islands gives the fitter a chance to recognize a pair of optics before attempting a human portrait fit. Curved globes provide evidence for eyeball centres and lid arcs. A painted eye has no separate sphere to turn.

## 2. Choose the evidence that fits the model

| Actor in the demonstration | What the fitter used | What to watch |
| --- | --- | --- |
| [Cael](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cael) | Projected portrait landmarks and local surface relief. 54 body joints, 59 detailed controls. | The lip closure before “Back” and the rise of the brows. |
| [Tusked monster](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#monster) | A symmetric crease in the surface, with fitted lids and irises. 22 joints, 59 controls. | The chin lowers while the upper teeth stay put. |
| [Robot](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#robot) | Paired optics, a rigid panel and a recessed opening. 22 joints, 60 controls. | Shutters close over the lenses. The jaw opens and the voice display responds. |
| [Fox](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#fox) | Side and oblique views of a continuous muzzle crease. 24 joints, 59 controls. | The mouth opens along the snout. The lids travel over the eyes. |
| [Dog](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cur) | A longer muzzle and painted eyes. | Follow the lower jaw in profile. The fitted lid covers a painted surface. |

Counts describe these fits. The available controls depend on the geometry.

### A human portrait

[Portrait scanning](../Source/Face/Engine/portrait_scan.py) generates candidate views for a local MediaPipe face landmark pass. [Landmark fitting](../Source/Face/Engine/landmarks.py) combines projected positions with depth and symmetry on the mesh. A pixel at the edge of a lip identifies a direction into the scene. Surface relief helps identify the actual moving lip in that direction. This matters around facial hair, sockets and the shadow below the nose.

### Tusks and long muzzles

A portrait estimate can be weak on an unfamiliar face. [Surface anatomy](../Source/Face/Engine/anatomy.py) looks for paired features and a central mouth crease. The tusked character has a usable frontal crease. On the fox the front view hides much of the seam behind the tip of the nose. [Profile views](../Source/Face/Engine/profile_view.py) supply side and oblique evidence so [the muzzle fit](../Source/Face/Engine/muzzle.py) can follow the opening back toward the jaw.

[![Checking the fox from the side in Face Rig](../Review/R13/muzzle.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#muzzle)

### Mechanical faces

[Assembly](../Source/Face/Engine/assembly.py) and [mechanism](../Source/Face/Engine/mechanism.py) look for paired hardware and components that can move as units. On this robot the eyes blink with shutters. The jaw slides. [Aperture](../Source/Face/Engine/aperture.py) adds a recessed 25-segment signal driven by the same 18 speech targets. Compare [closed shutters](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#shutters) with [an open voice display](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#aperture). A single fused shell offers fewer options for rigid travel.

[![The robot voice mechanism](../Review/R13/aperture.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#aperture)

## 3. Decide what belongs to the jaw

An open mouth can have a lip rim, a second inner wall, gums, teeth, tongue and loose interior fragments. Moving every nearby vertex by the same amount can pull the upper incisors down or expose a sliver of lining.

[Oral parts](../Source/Face/Engine/oral_parts.py) groups connected pieces. [Speech anatomy](../Source/Face/Engine/speech_anatomy.py) locates the working edges and [parted-mouth fitting](../Source/Face/Engine/parted.py) accounts for depth where the lip folds back. That change took the open-mouth fixture check from **32 of 36 to 36 of 36**. Separate runs covered 42 dental configurations and 14 unequal cases. A narrow inner wall can still flash on unusually layered mouths during fast speech. Inspect a side view as well as the test report.

## 4. Turn sound into contact

A recorded English line and its transcript can be aligned locally using PocketSphinx. A Windows voice can also supply a line. The editor exposes the cue intervals so a performer can change an individual sound. [Speech](../Source/Face/Engine/speech.py) maps the intervals to 18 speech shapes. [Coarticulation](../Source/Face/Engine/coarticulation.py) blends neighbouring sounds while preserving brief contacts.

- **M, B and P** need a closure. Step through the first “Back up” and check the seal before the vowel and again at the end.
- **F and V** bring the lower lip towards the upper incisors. **TH** can show the tongue where the anatomy supports it.
- **“Whoa!”** opens the jaw and changes the lip shape through the vowel. The [delivery](../Source/Face/Engine/delivery.py) and [head movement](../Source/Face/Engine/head_motion.py) layers add glances, head movement and expression. The film uses **Dramatic**. Try a quieter reading with **Natural**.

The comparison uses one synthesized recording and a deliberately timed cue sheet. Five separate 264-frame Studio renders share the same 8.8-second soundtrack. The comparison tests performance across rigs. The separate [validation runs](Validation.md) cover automatic alignment.

## 5. Protect the rest of the character

[Inheritance](../Source/Face/Engine/inheritance.py) and [topology](../Source/Face/Engine/topology.py) carry the fit back to the source geometry. The combined route retains an existing skeleton, weights and animation clips. A raw character gets a body fit first. This lets the face play over a greeting without asking the clothing fitter to solve the shirt again. [Studio interchange](../Source/Face/Engine/studio_format.py) records the face mapping in `extras.mortalWorksFace` so controls that share a target can be resolved consistently.

[![An optional landmark correction](../Review/R13/guides.png)](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#guides)

**When a landmark misses**, open the original `.mwface` project, choose **Review landmarks**, move the guide and use **Refit a new copy**. A three-pixel lip adjustment in the editor test survived saving and reopening. The original project stayed available. Keep it alongside the GLB, sound and timing files.

[Make a dialogue take](Performance.md) · [Body and clothing](R12.md) · [Test record](Validation.md) · [Source guide](../Source/README.md)
