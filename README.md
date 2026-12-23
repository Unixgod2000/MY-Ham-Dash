# MY Ham Dash

An amateur radio dashboard for a 64 x 32 HUB75 LED panel, driven by an
Adafruit Matrix Portal S3 running CircuitPython. It shows solar and band
conditions, DX cluster spots, a world clock, contest countdowns, net
schedules, aurora and ISS pass information, meteor showers, weather, the sun
and moon, and a splash screen with your callsign.

The settings are edited on a web page served by the board on port 8080.

## Hardware

See [docs/BOM.md](docs/BOM.md) for the parts list, power notes, and links. The enclosure files are in the [3d](3d) folder. The case was designed for the P4 panel and the Matrix Portal M4 layout, and its fit with the S3 board should be checked before printing:

- Adafruit Matrix Portal S3
- 64 x 32 HUB75 RGB LED panel (P4 256 x 128 mm)
- Geekworm 20 W, 5 V, 4 A USB-C power supply (see the BOM)

## User manual

The full manual, with every setting and screen, is in [docs/USER_MANUAL.md](docs/USER_MANUAL.md).

## Install

1. Install CircuitPython on the Matrix Portal S3 (a recent 9.x or 10.x build) and the libraries the code imports: `adafruit_requests`, `adafruit_ntp`, `adafruit_bitmap_font`, `adafruit_display_text`, and `adafruit_connection_manager`. Library names and versions can change, so check the current Adafruit documentation.
2. Copy `code.py`, `webcfg.py`, `land.py`, the `fonts` folder, and `settings.toml` to the CIRCUITPY drive.
3. Optional: copy `secrets.example.py` to `secrets.py` and fill in the values. Otherwise the board starts without Wi-Fi and shows the setup screen. Edit `secrets.py` on the drive and reset the board.

## Photo screen (experimental)

The photo screen is experimental. To use a picture, run `tools/make_photo.py` on your PC and upload the resulting `photo.bin`. The manual explains the steps.

## Updating

See the Updating the software section of [docs/USER_MANUAL.md](docs/USER_MANUAL.md). It explains how to copy new code to the board without losing your settings.

## First-time setup

1. Power the board. If `secrets.py` has a Wi-Fi name, the board joins the network. It then shows **ONLINE** and its address for about 15 seconds.
2. Write down the address. If you miss it, look in your router's list of connected devices.
3. On a device on the same network, open `http://ADDRESS:8080`, for example `http://192.168.1.45:8080` (an example address).
4. Enter your station details and save. The board restarts, and the page reloads by itself after about 15 seconds.
5. On your first save, change the web password. See Security below.

## Settings

Everything below is set on the web page. Values in the examples are placeholders.

| Field | What to enter | Example |
| --- | --- | --- |
| Wi-Fi network (SSID) | Your network name | `YourWiFiName` |
| Wi-Fi password | Your Wi-Fi password. Blank keeps the current one | |
| Callsign | Your callsign, shown in capitals, up to 12 characters | `YOURCALL` |
| Latitude (north +) | Decimal degrees. Use a minus sign for south | `40.00` |
| Longitude (west -) | Decimal degrees. West is negative | `-75.00` |
| UTC offset, standard time | Hours from UTC. Eastern is -5, Central -6, Mountain -7, Pacific -8 | `-5` |
| Automatic US daylight saving time | Adds one hour from March to November | ticked |
| Brightness | 0.01 to 1.0 | `0.2` |
| Splash style | Pick from the list | Graffiti drip |
| Splash seconds | 3 to 60 | `12` |
| Photo seconds | 2 to 120 | `8` |
| World clock zones | `NAME:offset`, up to four, separated by commas. Offsets are fixed and do not change for daylight saving | `UTC:0,PAC:-8,EUR:1,JST:9` |
| Contests | `NAME \| rule`, separated by semicolons. `4SAT JUN 1800` is the fourth Saturday of June at 18:00 UTC. A one-time contest uses a UTC date, such as `2027-06-26 18:00` | `FIELD DAY \| 4SAT JUN 1800` |
| DX cluster telnet host:port | Host and port of a telnet DX cluster node. Blank turns the feature off | `dxc.example.net:7300` |
| Nets | `PRI DAY HH:MM FREQ NAME`, separated by semicolons, in local time. The number sets the order, with 1 first | `2 SUN 20:00 146.520 NETNAME` |
| N2YO API key | Free key from n2yo.com, needed for ISS pass times | |
| Screens | Tick a screen to show it, untick to skip it | |

## Screens

| Screen | What it shows | Settings it uses |
| --- | --- | --- |
| Splash | Your callsign in the chosen style | Callsign, splash style |
| Photo | A picture you upload, in 64 x 32 grayscale | Photo section on the settings page |
| Clock | UTC time, date, and Maidenhead grid square | Latitude, longitude |
| Solar | Solar flux and K index | None |
| Bands | Band conditions, day and night | None |
| DX cluster spots | The last four spots: band, frequency, callsign | DX cluster host:port, callsign |
| Earth | Day and night map with the ISS position | None |
| Sun | Sunrise and sunset in local time | Latitude, longitude, UTC offset |
| Moon | Moon phase, illumination, and age | None |
| World clock | An analog face for each zone | World clock zones |
| Contest countdown | Time to the next contest, with a progress bar | Contests |
| Weather | Animated icon, forecast, and active alerts (US locations) | Latitude, longitude |
| Net schedule | Next net with day, time, frequency, and name | Nets |
| Aurora | Current Kp index and whether aurora is likely at your latitude | Latitude |
| ISS pass | Next visible pass: start time, countdown, direction, and duration. During a pass, the station's azimuth and elevation from your location | N2YO key, latitude, longitude |
| Meteor showers | Next major shower and days to its peak | None |

## Getting the data

- **Latitude and longitude:** Right-click your location in a map application. The coordinates appear at the top of the menu.
- **DX cluster:** Use a telnet DX cluster node you are allowed to use. Cluster networks publish node lists. Enter its host and port. Telnet is not encrypted, and the node asks only for a callsign.
- **N2YO key:** Create a free account at n2yo.com, open your account or profile page, generate an API key, and paste it into the N2YO field. The free account allows 1,000 requests per hour. The board checks for passes once an hour, and it waits two days when no visible pass is found.
- **Nets:** Use the schedule published by your local net or club.
- **Contests:** Use the rules or calendar published by the contest sponsor, and check the dates each year.

## Security

- **Change the default web password on the first save.** The default is `hamdash1`. Type it in *Current web password*, type a new one in *New web password*, and save.
- The settings page uses plain HTTP and is meant for your home network only. Do not forward port 8080 from your router to the internet.
- **PC mode:** Tick *Leave drive for PC editing on next boot* to make the board's drive available to a PC after a restart. While PC mode is on, the settings page cannot save. To return to web mode, delete the `PCMODE` file from the drive on the PC, then reset the board.
- The CircuitPython web workflow default password is also `hamdash1`, set in `settings.toml`. Change it there as well.

## Troubleshooting

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| NO WI-FI screen | Wrong network name or password, or out of range | Check the Wi-Fi fields in `secrets.py` or on the settings page |
| Settings page does not open | Wrong address, or the device is on a different network | Confirm the address and port 8080 |
| Save message: wrong password | The current password does not match | Use the current password. The default is `hamdash1` |
| Save message: PC mode is on | PC mode is active | Delete `PCMODE` from the drive and reset |
| ISS: Add N2YO key | No key saved | Add the key from n2yo.com |
| ISS: No visible pass in next 2 days | Normal. No pass is visible from your location | No action. The board checks again in two days |
| DX cluster: waiting for spots | No spots yet, or the connection failed | Wait, then check the host, port, and callsign |
| Clock shows the wrong time | UTC offset is wrong | Check the UTC offset field |

## Fonts and credits

- `fonts/MatrixLight6.bdf`: from Matrix-Fonts by Trip5 (Conventional Chaos), CC-BY. The "4" glyph has been modified from the original.
- `fonts/sansbold16.bdf` and `fonts/sansbold13.bdf`: bitmap renderings of Liberation Sans Bold by Red Hat, Inc. (Arial-compatible metrics). Liberation fonts are licensed under GPL-2 with a font exception. This repository's source is available under GPL-3.0, as the font license requires for physical products.
- Data sources: hamqsl.com (solar and band data), NOAA Space Weather Prediction Center (Kp index), wheretheiss.at (ISS position), N2YO (ISS passes), and the US National Weather Service API (forecast and alerts).
- Land map: derived from a Wikipedia world map and pixelized for this project. Check the license of the source image and credit it as its license requires.

## License

The code is licensed under the GNU General Public License v3.0 (GPL-3.0). See the `LICENSE` file. You may build this for yourself or sell hardware that runs it. If you distribute a modified version, you must share its source under the same license. The fonts keep their own licenses, listed above.
