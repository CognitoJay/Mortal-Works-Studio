# Pictures and video to motion

[Three stills](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#picture) · [A video take](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#tracked) · [Paired motion](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#pair) · [Four-actor Studio](https://cognitojay.github.io/Mortal-Works-Studio/Lookbook.html#cast)

**Start with the performer.** A fitted human can play the included actions offline. To follow your own footage, close the Windows application and run **Setup Motion.cmd** from its extracted folder. Pick the smallest option that covers the shot.

| Option | Inputs and tools |
| --- | --- |
| 1 | Pictures, video and paired performers |
| 2 | Pictures and one-person video |
| 3 | One-person pictures |
| 4 | Movie decoding and MP4 export |

## A single actor

Open **Motion**. For pictures, order the stills from the first pose to the last. Review each detected skeleton, generate the take and scrub between keys. For a movie, select a short uncut section with visible hands and feet. Choose a clear first frame. A test with three pictures and a separate test with 38 detected video poses each generated 100 frames at 30 fps. The tracker adapts the movement to the receiving skeleton. Look for drifting ankles and crossed wrists.

## Two performers and a larger cast

Open **Studio → Pictures or video**. Select the partner or paired route, match each performer to an actor, and scrub through the first crossing. If one body hides the other, shorten the interval or choose a clear start. [Run the included dance example](Tango.md).

Add up to four cast members to the scene. Give each actor a track and set A and B marks. Set the shot length and add camera cuts. Review the speaking actor in a close-up before cutting to the group. [Prepare dialogue](Performance.md).

## What is installed

The launcher downloads selected dependencies into Tracking and verifies them against the [package manifest](../Tracking/Packages.json). MediaPipe drawing imports are optional. The installation omits those dependencies. Check space and the network connection if a download stops, then retry the same option. Processing runs locally. Use footage you have permission to process. **Setup CMU.cmd** adds optional BVH actions for the standalone body launcher. [Distribution](Distribution.md) · [Body workflow](R12.md)
