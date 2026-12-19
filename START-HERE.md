# SAQI offline robotics lab

Unzip the complete folder. Put it in a writable directory. Windows paths with spaces are supported.

## Start here

1. Install or locate Python 3.10+ and Webots R2025a before working offline. The verified versions are Python 3.13.1 and Webots R2025a.
2. Double-click Start-Webots.cmd. The launcher finds Webots and opens the local dashboard after the controller starts. The console reports the archive. The loopback address is also saved in endpoint.json inside that run.
3. Double-click Start-Independent.cmd for the separate Python actuator emulator. The independently rendered scene is labelled by the dashboard.
4. Open [the Iraqi Arabic lab guide](course/SAQI-Lab-Guide.ar.pdf), [English report](course/SAQI-Technical-Report.en.pdf), or [nine presentation slides](course/SAQI-Robotics-Lab.en.pptx). The HTML versions of both documents include links to the evidence.

The launchers select a free loopback port. To use a predictable port, run Start-Webots.cmd --port 8765. For the native simulator viewport, add --window.

## Reproduce experiments

Run from the extracted folder in PowerShell.

~~~powershell
.\Start-Webots.cmd --lab checks
.\Start-Webots.cmd --lab mixed-auto
.\Start-Webots.cmd --lab mixed-manual
.\Start-Webots.cmd --lab limited-auto
.\Start-Webots.cmd --lab limited-manual
python -m saqi webots --smoke
python -m saqi standalone --smoke
python -m unittest discover -v
~~~

Each run creates a new directory under runs. The lab commands ignore saved operator settings and use saqi.lab.json. They record source/energy overrides, Webots seed 0, world checksum and clock conventions. A lab PASS means the experiment completed and its assertions held. In the limited source comparison, the recorded outcome is insufficient head for B to verify, so isolation remains active.

For an optional browser development regression, install Playwright separately or use a machine with it already installed. Run a dedicated Webots dashboard, then run python -m tests.test_dashboard --url http://127.0.0.1:8775 --output runs/course-browser from another shell. The test exercises control and deliberately causes faults. The launchers and normal experiments use the Python standard library.

## Data and source

- [Paired comparison CSV](course/paired-results.csv) has one row per run and plot. [Observations JSON](course/observations.json) joins the measured checks and comparison records.
- Evidence folders preserve the exact run IDs. The per-tick CSV contains measured joint positions, modeled flow and both conservation ledgers. The Webots PNG files show actual simulated camera images. The browser dashboard also includes explicitly labelled schematic renderings.
- Asset reuse is documented in [asset notices](ASSET-NOTICES.md). No account, API key, CDN or external service is needed during normal offline operation.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Webots executable unavailable | Set WEBOTS_HOME to the installed Webots directory. Use the independent launcher while checking setup. |
| A previous tab shows a disconnected dashboard | Open the exact Dashboard URL printed by the current launcher. The same address is recorded in endpoint.json. |
| System is held after a closed or reloaded tab | Reacquire control, resolve any source, battery or motor guard, and use safe resume. Reapprove pending cleaning jobs explicitly. |
| Blank native pane or Qt/OpenGL startup warning | Use the default minimized launch and dashboard Camera view. The browser's Camera view uses the Webots camera. |
| No video in the standalone demo | Inspect the browser's simulation rendering or run Webots for device camera frames. |
| A gate stays isolated after debris disposal | Read the event history for inadequate head, remaining obstruction, probe failure or a motor fault. Fix the relevant condition before retrying. |
| Webots starts but Python controller exits | Inspect controller-error.log and console.log in the run. Confirm Webots can find the system Python installation. |
| A benchmark ran with a different duration | Use --lab and the exact fixture name. Keep the run manifest and CSV alongside comparisons. |
