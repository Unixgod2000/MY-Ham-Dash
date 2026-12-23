# Bill of materials

| Qty | Part | Approx. price | Link |
| --- | --- | --- | --- |
| 1 | Adafruit Matrix Portal S3 (CircuitPython powered internet display, product 5778) | $24.19 | [AliExpress listing](https://www.aliexpress.us/item/3256810584403964.html) |
| 1 | P4 indoor SMD 3-in-1 RGB LED matrix module, 64 x 32 pixels, 1/16 scan, 256 x 128 mm | $13.43 | [AliExpress listing](https://www.aliexpress.us/item/3256807252702808.html) |
| 1 | Geekworm 20 W, 5 V, 4 A USB-C power supply for Raspberry Pi 4 Model B | $9.99 | [Amazon listing](https://a.co/d/05G3ACaH) |

Prices were current when this list was written and change often. Check the listing before you order.

## Also needed

- **Power.** The Geekworm supply in the table powers the Matrix Portal S3 by USB-C, and the panel's power harness connects to the power output screw posts on the Matrix Portal S3 board.
- **Capacitor (optional, not yet verified).** A 1000 to 2200 µF capacitor across 5 V and GND at the panel may reduce flicker or brownouts at high brightness. This has not been tested on the unit yet. Add one only if your testing shows a need.
- **Wi-Fi.** A 2.4 GHz network. The Matrix Portal S3 does not connect to 5 GHz-only networks.
- **Enclosure.** Printed parts from the `3d` folder. Use M3 screws and 1.75 mm filament for the dowel pins. The case was modeled for the Matrix Portal M4 footprint, so check the fit with the S3 board before printing.
- **Filament.** PLA or PETG. The case prints with 0.28 mm layers, 2 walls, and 15 % infill, with no supports.
