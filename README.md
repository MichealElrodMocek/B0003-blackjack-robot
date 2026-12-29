# B0003 Black Jack Dealer Robot

A 3-axis gantry that deals and plays blackjack. It picks up cards with a vacuum cup, reads them with a camera, and places them at the player and dealer positions. Built as a four-person senior design project at Clemson, Spring 2025.

## Hardware

- Raspberry Pi 5: game logic, camera, player buttons and LEDs
- PIC32MX: motion controller, connected to the Pi over USB serial
- Stepper motors: one on X, two on Y, one on Z, with homing switches and a Z probe
- Vacuum pump, solenoid valve and suction cup for picking up cards
- Servo arm for flipping cards

The wiring is shown in `Presentation Info/Electrical Block Diagram.png`.

## Software

The demo is in `Code/demo_code_04_18_25/`:

| File | Purpose |
|---|---|
| `FinalDemo.py` | Game loop: deal, hit or stay, dealer draws below 17, compare totals |
| `ControllerInterface.py` | Sends G-code to the motion controller at 9600 baud |
| `DetectorInterface.py` | Card detection and rank matching |
| `training_images/ranks/` | Reference images, 12 per rank |

Card detection:

1. Find the card edges with a line segment detector.
2. Warp the card to a flat 500 x 700 image and crop the rank corner.
3. Match ORB features against the reference images.
4. Accept the best rank if it scores at least 1.3 times the second best. Otherwise try the next frame.

The detector also returns the card's offset from the image center, which is used to line up the next pickup.

## Running the demo

Runs on the Raspberry Pi. Requires `opencv-python`, `numpy`, `pyserial`, `RPi.GPIO` and `v4l2-ctl`.

```sh
cd Code/demo_code_04_18_25
python3 FinalDemo.py
```

Three player positions are defined. The demo is set to use one. Change `active_players` in `FinalDemo.py` to use more.

## Other files

| Path | Contents |
|---|---|
| `Senior Design II.skp`, `.obj` | Full assembly |
| `STL/` | 41 printed parts |
| `Board Hole Layout/` | Table drilling dimensions |
| `Gantry Control Instructions.pdf` | G-code and M-code reference |
| `GantryTestingSeniorDesignII/` | Arduino sketch used to test the gantry, with a similar command set |
| `*.drawio` | Sources for the electrical diagram and software flowchart |

The PIC32 firmware is not in this repo.

## License

GPL-3.0. See [LICENSE](LICENSE).
