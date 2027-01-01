# TopoActNav project page

Visit the [project page](https://shannanshouyin.github.io/TopoActNav/) or open [index.html](index.html) from a checkout in a modern browser. All replays, styles and fonts load locally. The source also uses eight figures from [assets](../assets/) and the [results table](../docs/results.csv).

To prepare a standalone folder for offline review or a static host, run these commands from the repository root. Choose an empty output folder. Only the exported folder needs to be served.

```bash
python3 website/export.py work/project-page
python3 -m http.server 8080 --bind 127.0.0.1 --directory work/project-page
```

Open [localhost](http://127.0.0.1:8080/). All paths are relative so the same directory works under a GitHub Pages project prefix. Exporting does not publish anything. When updating the metrics, keep the table in `app.js` and the split descriptions consistent with the CSV. Export checks the snapshot against the source file.

## Technical report

The repository and the hero link to the same [report section](https://shannanshouyin.github.io/TopoActNav/#technical-report). When the report is public, replace the notice in that section with the permanent report link. Keep the section ID for existing links and remove the pending labels in the hero and both READMEs.

## Replay provenance

All four examples are selected successes from the R2R-CE Native100 subset of val_unseen. The camera follows logged primitive actions inside the corresponding Matterport3D scene in Habitat. Positions and yaw are interpolated for smooth playback. Playback timing does not measure model latency. Videos show the forward RGB view and omit depth and other simultaneous camera feeds. Overhead maps are visualization aids drawn after evaluation.

| Episode | Agent | What to look for | Video |
| --- | --- | --- | --- |
| 655 | Panorama | The last turn toward the white couch | [14.25 s](media/655.mp4) |
| 516 | Panorama | A blocked approach followed by replanning | [13.25 s](media/516.mp4) |
| 568 | Panorama | A return to the framed sign and a visual inspection before stopping | [28.79 s](media/568.mp4) |
| 232 | Single view D | Initial sweep, staircase and active turns | [25.88 s](media/232.mp4) |

The panoramic replays use a 90° forward view at 1280 × 720. The single-camera replay is rendered at 1024 × 768, preserving the 79° horizontal field of view and 4:3 aspect ratio of the 640 × 480 observations. All videos are silent H.264 at 24 fps. In `routes.js`, each projected point has a frame index, and marks identify decision positions. The marker follows media time even after seeking. Select a point on the replay map to jump to the first decision at that location. The two projections of episode 655 use the same clock.

The page credits [Matterport3D](https://niessner.github.io/Matterport/), [Habitat](https://aihabitat.org/) and [VLN-CE](https://jacobkrantz.github.io/vlnce/). Dataset terms apply to scene-derived media. Manrope is bundled under its [SIL Open Font License](fonts/OFL.txt).
