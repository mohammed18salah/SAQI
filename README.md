# SAQI | ساقي

SAQI is an offline robotics lab for a solar-powered irrigation station. Four orchard gates share a gravity-fed water channel. A rail-mounted cleaning robot isolates, clears and verifies a blocked screen. Operators use a bilingual Arabic and English dashboard with a 3D station view, an overhead schematic and the carriage camera.

لوحة تشغيل عربية لمشروع روبوتات تعليمي. تراقب أربع بوابات ري، وتتحكّم بالعربة اللي تنظّف الشبكة بعد تأكيد الانسداد.

![SAQI dashboard with the station render, gate controls and live Webots carriage camera](docs/screenshots/github/webots-dashboard.png)

## Run it on Windows

Install [Webots R2025a](https://github.com/cyberbotics/webots/releases/tag/R2025a) and Python 3.10 or newer. Verification used Python 3.13.1. Download or clone the repository into a writable directory.

| Launcher | What opens |
| --- | --- |
| [Start-Webots.cmd](Start-Webots.cmd) | Webots physics controller and dashboard with measured joint positions and the simulated carriage camera |
| [Start-Independent.cmd](Start-Independent.cmd) | Python actuator model and dashboard with a rendered carriage perspective. Requires Python only |

Double-click the launcher and open the `Dashboard` address it prints. Both launchers run locally and choose an available port. For a predictable address, run `.\Start-Webots.cmd --port 8765` in PowerShell. Normal operation works offline once its prerequisites are installed. Run archives are written to `runs/`.

In the dashboard, select **Take control**, choose gate **B** and start **Automatic demonstration**. The controller starts a fresh archived run, waters B, introduces a simulated blockage and sends the cleaner after confirmation by the modeled screen sensors. The dashboard shows gate closure, collection, disposal and verification. Click **EN** to switch languages.

<details>
<summary>التشغيل السريع بالعراقي</summary>

1. على ويندوز افتح **Start-Webots.cmd**. إذا تريد تجربة بدون Webots، افتح **Start-Independent.cmd**.
2. من اللوحة اضغط **تولّي التحكم** واختَر البوابة **B**.
3. اضغط **ابدأ العرض التلقائي**. تابع فتح البوابة وجريان المي، وبعدين راقب الذراع من الكاميرا من يروح ينظّف ويرجع للمحطة.

</details>

## Inside Webots

![Overview captured by the verification camera in the Webots world](course/evidence/20261219T124231Z-webots-lab-checks-77c5ec4e/overview.png)

*Overview from a camera inside the Webots world.*

![Dashboard during collection at B with the Webots carriage camera and an isolated branch](docs/screenshots/github/webots-pickup.png)

*Browser dashboard during collection at B. The left pane contains frames from the mounted Webots camera. The right pane renders the station from the controller readings.*

[Irrigation view](docs/screenshots/github/webots-irrigate.png) · [Overhead view](docs/screenshots/github/webots-overhead.png) · [Mobile layout](docs/screenshots/github/webots-mobile.png)

## What the lab measures

- Gate aperture and gantry travel are read from Webots position sensors. The gantry has one horizontal axis and one vertical rake axis.
- The irrigation model uses soil-moisture hysteresis, demand-weighted water allocation, verified gate closure and reservoir and energy balances.
- Screen occlusion and head difference determine when to isolate a branch. The robot may collect debris only after closure. Successful verification releases isolation. Acknowledging an alert leaves the fault state in effect.
- A recorded B demonstration detected blockage at **4.672 s**, measured **0% aperture** and **0 L/s** during collection, then completed verification at **19.392 s**. Times are simulation time. [Recorded demonstration](docs/screenshots/github/webots-demonstration.json)

The hydraulic and energy calculations are educational models, and the camera images show the Webots simulation. The native Webots viewport may log Qt/OpenGL warnings on Windows. The default launcher runs the controller with the browser as the operator display.

```mermaid
flowchart LR
    Webots["Webots joints and carriage camera"] <-->|Targets and feedback| Control["SAQI controller"]
    Model["Water, soil and energy model"] <--> Control
    Control <-->|Local commands and telemetry| UI["Operator dashboard"]
    Control --> Logs["Run archive and measurements"]
```

## Reproduce the checks

```powershell
python -m unittest discover -v
.\Start-Webots.cmd --lab checks
.\Start-Webots.cmd --lab mixed-auto
.\Start-Webots.cmd --lab mixed-manual
```

See the [offline guide](START-HERE.md) for the remaining fixtures and optional Edge/Playwright tests. The [paired CSV](course/paired-results.csv) and [measurement notes](docs/stage2.md) give run IDs, assumptions and verification limits.

## Project files

| Path | Purpose |
| --- | --- |
| [saqi/](saqi/) | Control logic, local HTTP API and bilingual dashboard |
| [controllers/](controllers/) and [worlds/](worlds/) | Webots controller and generated world |
| [saqi.config.json](saqi.config.json) and [saqi.lab.json](saqi.lab.json) | System configuration and experiment fixtures |
| [tests/](tests/) | API, lab scenario and browser checks |
| [course/](course/) | [Iraqi Arabic lab guide](course/SAQI-Lab-Guide.ar.pdf), [English report](course/SAQI-Technical-Report.en.pdf), [presentation](course/SAQI-Robotics-Lab.en.pptx) and evidence |

## License

SAQI project code and documentation use the [MIT License](LICENSE). Local fonts and external asset information are listed in [ASSET-NOTICES.md](ASSET-NOTICES.md).
