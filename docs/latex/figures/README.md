# Obrázky do LaTeXu

## Diagramy (draw.io)

Exportuj strany zo súboru `docs/diagrams/projekt.drawio` (diagrams.net / draw.io)
ako PDF alebo PNG a ulož ich sem pod týmito názvami:

| Strana v draw.io              | Súbor                              |
|-------------------------------|------------------------------------|
| 1 Architektúra                | `01-architektura.pdf`              |
| 2 Štart systému               | `02-start-systemu.pdf`             |
| 3 Modbus master               | `03-modbus-master.pdf`             |
| 4 Alarmy a auto štart         | `04-alarmy-auto-start.pdf`         |
| 5 Príkaz RUN STOP z HMI       | `05-run-stop-hmi.pdf`              |
| 6 Archív RAM SD               | `06-archiv-ram-sd.pdf`             |
| 7 Karta Setup-Agent           | `07-setup-karta.pdf`               |
| 8 Kiosk watchdog              | `08-kiosk-watchdog.pdf`            |
| 9 Štruktúra projektu          | `09-struktura-projektu.pdf`        |
| 10 Assistant                  | `10-manual-info.pdf`               |

V diagrams.net: File → Export as → PDF (alebo PNG), každú stranu osobitne.
Ak súbor ešte nie je na mieste, LaTeX zobrazí prázdny rámček s poznámkou.

## Screenshoty HMI

Súbor `hmi-01-main.png` … `hmi-09-manual-info.png` sú zábery z bežiaceho
dashboardu (`http://127.0.0.1:8000`). Manuál HMI ich vkladá priamo.

| Karta              | Súbor                     |
|--------------------|---------------------------|
| Main (operátor)    | `hmi-01-main.png`         |
| Main (servis)      | `hmi-02-main-service.png` |
| Temp               | `hmi-03-temp.png`         |
| Loop               | `hmi-04-loop.png`         |
| INVT GD20          | `hmi-05-gd20.png`         |
| Step-Driver        | `hmi-06-em2rs.png`        |
| Setup-Agent        | `hmi-07-setup.png`        |
| Graph              | `hmi-08-graph.png`        |
| Assistant          | `hmi-09-manual-info.png`  |

Servisné karty vyžadujú cookie relácie (`POST /api/hmi/service`).
Obsah screenshotov sa mení podľa aktuálnych meraní a alarmov.
Vpravo v navigácii má byť zelený nápis `Alt+F4 ends the connection`;
pri obnove záberov ho zachyťte.
