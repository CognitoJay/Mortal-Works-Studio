# Optional motion tools for Windows

For a rig test without camera footage, use [Test Walk or Motion Library](R12.md). Both work offline with the included bank. **Setup CMU.cmd** adds 20 human recordings. **Setup Motion.cmd**, described below, installs optional tracking and movie tools.

You can [rig a character and export a take online](https://cognitojay.github.io/Mortal-Works-Studio/#lab). Tracking people in images and video runs in the [Windows editor](https://github.com/CognitoJay/Mortal-Works-Studio/releases/latest).

For character editing, body and face fitting, GLB export and staging the included actors, start the Windows editor directly. The app includes a local Python runtime. No separate Python installation is required.

For video or image tracking, close the app and run **Setup Motion.cmd** in the extracted folder. Choose one option and allow the download to finish.

| Option | Use |
| --- | --- |
| 1 | Pictures, movies and two-person motion |
| 2 | Pictures and single-person video |
| 3 | Single-person pictures |
| 4 | Movie processing and MP4 export |

Open **Motion** to add pictures in order or select a clip. For two performers, use **Studio → Pictures or video**, check the assignments and scrub the result before recording. Choose a steady, well-lit shot that shows both performers from head to toe. Closely crossed limbs, hidden feet and camera cuts can produce swaps or sliding. Use footage you have permission to process.

The installer shows the expected size. It downloads third-party tools from PyPI, Google, Hugging Face and the Gyan FFmpeg release. It checks SHA-256 digests before installing into Tracking. The [download manifest](../Tracking/Packages.json) lists the specific sources. Review the [distribution notes](Distribution.md) before use. The installer omits optional MediaPipe drawing imports so the tracker can run without a plotting toolkit. Your models, frames and tracking data stay on this computer.

If setup stops, check the connection and space, close the application and rerun the same option. Short paths such as a folder named MW can help on Windows. Keep the extracted application in a writable location.
