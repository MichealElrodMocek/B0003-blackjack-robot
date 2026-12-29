# B0003 · Black Jack Dealer Robot

Clemson senior design project, Spring 2025, built by a team of four. A 3-axis gantry with a
vacuum end effector picks cards off a deck, presents them to a camera, and deals them to
player positions on a felt table — then plays out the hand under dealer rules.

**Architecture** (from `Presentation Info/Electrical Block Diagram.png`)

- **Raspberry Pi 5** — main play loop + ORB-based computer-vision card recognition
- **PIC32MX** motion controller over USB-to-UART — X, Y (dual-motor) and Z steppers, homing and probing limit switches, servo, and three relay boards
- **Pneumatics** — solenoid valve + vacuum pump for card pickup, with suction-cup impact detection

**In the folder**

- `STL/` — 41 printed parts: gantry supports, motor and truss plates, cable-chain hardware, electronics enclosure (4 levels), card holder, flip arm, Z-axis end effector
- `Senior Design II.skp/.obj` — full assembly model
- `Code/demo_code_04_18_25/` — the Raspberry Pi demo: game loop, card recognition and serial motion control
- `Gantry Control Instructions.pdf` — the G-code commands the gantry accepts
- Assembly renders and board-hole layout drawings

<sub>SketchUp · PIC32 · Raspberry Pi 5 · OpenCV · Jan – May 2025</sub>

## License

GPL-3.0. See [LICENSE](LICENSE).
