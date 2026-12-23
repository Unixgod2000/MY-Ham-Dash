![MY HAM DASH User Manual cover](screenshots/cover.png)

# MY HAM DASH User Manual

2026-12-23 · James Campbell, N4YMY

## Construction

- Connect the P4 panel's power harness to the power output screw posts on the Matrix Portal S3 board. The panel gets its power from the board's screw posts through this harness.
- Power the board from a USB-C supply. The parts list in [BOM.md](BOM.md) names the supply this build uses, a 20 W, 5 V, 4 A unit.
- Use the 3D files in the `3d` folder for the enclosure. The print settings are in the header comments of the `.scad` file.

## Getting started

MY Ham Dash runs on an Adafruit Matrix Portal S3 driving a 64 by 32 LED panel. Connect the board to USB power. It joins the Wi-Fi network in its settings, then sets its clock from the internet.

- After power-up, the callsign splash plays, then the screens cycle.
- If the board cannot join Wi-Fi, it shows the NO WI-FI screen. Check the network name and password, or edit the settings file on a PC.
- Times on the dashboard are UTC unless a screen says local.

**Finding the board's address.** When the board starts, it shows a one-time startup screen. The top line is MY HAM DASH. The second line reads CONNECTED in green when Wi-Fi is joined, or NOT CONNECTED in red when it is not. The last two lines give the board's IP address and web port 8080 in teal. The screen stays up for about 15 seconds, so write the address down or read it from the panel then. Open your router's list of connected devices and look for the board, which reports as a CircuitPython device. Write its address down. The board may also appear in the router's list as hamdash, which makes it easier to find. To keep the address from changing, reserve it in the router's DHCP settings. The settings page is then at http://ADDRESS:8080, for example http://192.168.1.45:8080 (an example address; yours will differ).

The settings page is reachable only from devices on the same Wi-Fi network.

## Opening the settings page

1. Connect a phone or PC to the same Wi-Fi network as the board.
2. Open a browser and type the board's address with port 8080, for example http://192.168.1.45:8080.
3. The page opens without a password. You are asked for the current web password only when you save.
4. Change the fields you need, then press **Save and restart** at the bottom.
5. The board writes the new settings and restarts. Wait about 15 seconds, then reload the page. It shows the values you just saved.

If the save fails, the page shows a message in amber at the top and nothing is changed. The messages are explained in the troubleshooting section.

### Photo (experimental)

The photo screen is experimental. The settings page section below and the steps in [Photo screen (experimental)](#photo-screen-experimental) both work, but the feature may change in a later version.

The photo section at the bottom of the settings page replaces the picture shown after the splash screen. It works apart from the Save and restart button.

1. Choose a picture with **Choose file**. Any common image type works.
2. The preview shows the picture as the panel will draw it, at 64 by 32 pixels.
3. Adjust **Gamma** if needed. The default is 1.4. A higher value makes the midtones darker. Tick **Grayscale** for a cleaner image on LEDs.
4. Press **Upload photo to board**. The board stores the picture without restarting. The section shows whether a photo is on the board.

## Settings fields

Values are shown in the order of the settings page. Leave a field as it is to keep its current value. Examples are for a sample station.

### Station

| Field | What to enter | Example | Notes |
| --- | --- | --- | --- |
| Wi-Fi network (SSID) | Your network name, exactly as written | HomeNet | Case-sensitive. |
| Wi-Fi password | Your Wi-Fi password | (your password) | Blank keeps the current one. |
| Callsign | Your callsign | W4ABC | Shown in capitals. Up to 12 characters. |
| Latitude (north +) | Decimal degrees | 40.00 | Use a minus sign for south. |
| Longitude (west -) | Decimal degrees | -75.00 | West is negative. |
| UTC offset, standard time | Hours from UTC | -5 | Eastern -5, Central -6, Mountain -7, Pacific -8. |
| Automatic US daylight saving time | Tick the box | Ticked | Adds one hour from March to November. |

### Display

| Field | What to enter | Example | Notes |
| --- | --- | --- | --- |
| Brightness | 0.01 to 1.0 | 0.2 | Higher is brighter and draws more USB power. |
| Splash style | Pick from the list | Graffiti drip | Random each time is also a choice. |
| Splash seconds | 3 to 60 | 12 | How long the splash stays up. |
| Photo seconds | 2 to 120 | 8 | How long the photo stays up. |
| Screen seconds | 3 to 120, in the box beside each screen | Set per screen, as listed in Screens | A blank or out-of-range value keeps the default. The seconds box sits to the right of each screen's check box. |

### Data screens

| Field | What to enter | Example | Notes |
| --- | --- | --- | --- |
| World clock zones | NAME:offset, up to four, separated by commas | UTC:0,PAC:-8,EUR:1,JST:9 | Offsets are fixed hours from UTC. They do not change for daylight saving, so update them when a zone changes its clock. |
| World clock style | Analog dial or Digital: HH over MM | Analog dial | Digital shows each zone's hours (24-hour) over its minutes, with the zone name below, in place of the dial. A blinking colon separates the hours and minutes. |
| Contests | NAME \| rule, separated by semicolons | FIELD DAY \| 4SAT JUN 1800 | 4SAT JUN means the fourth Saturday of June, and 1800 is 18:00 UTC. A one-time contest uses a date, such as 2027-06-26 18:00 (UTC). |
| DX cluster telnet host:port | Host and port, or blank to turn it off | dxc.example.net:7300 | Example only. See the data section. |
| Nets | PRI DAY HH:MM FREQ NAME, separated by semicolons | 2 SUN 20:00 146.520 EXAMPLE NET | Local time. The number sets the order, with 1 first. This example is priority 2, Sunday at 8:00 PM, 146.520 MHz, net EXAMPLE NET. |
| N2YO API key | The key from your N2YO account | (paste the key) | Needed only for the ISS pass screen. |
| Screen check boxes | Tick a screen to show it, untick to skip it | Ticked | The list covers all 17 screens. |

### Security

| Field | What to enter | Example | Notes |
| --- | --- | --- | --- |
| Current web password | The password you use now | hamdash1 | Required for every save. |
| New web password | A new password | (your choice) | Blank keeps the current one. |
| Leave drive for PC editing on next boot | Tick the box | Unticked | See the security section. |

The photo section is described under Opening the settings page.

## Screens

The board cycles through the screens in the order below. Each screen can be turned off with its check box. Each timed screen has a seconds box beside its check box, from 3 to 120 seconds. The Time on screen column lists the defaults. Splash and photo times are set in the Display section.

| Screen | What it shows | Settings it uses | Time on screen |
| --- | --- | --- | --- |
| Splash | Your callsign in the chosen style | Callsign, splash style, splash seconds | 12 s |
| Photo | Your picture in 64 by 32 grayscale | Photo section, photo seconds | 8 s |
| Clock | Time in large amber UTC, date in white, grid square in green | Latitude and longitude (for the grid) | 10 s |
| Solar | Solar flux and K index. The K bar fills, then its top segment pulses | None | 12 s |
| Bands | Band conditions, day and night, one line per band | None | 15 s |
| DX cluster spots | The last four spots: band, frequency, callsign | DX cluster host:port, callsign | 12 s |
| Earth | Day and night map, land in region colors, and a blinking ISS marker | None (the ISS position needs no key) | 15 s |
| Sun | Sunrise and sunset with a sun icon | Latitude, longitude, UTC offset | 12 s |
| Moon | Moon disc with phase name and illumination | None | 12 s |
| World clock | An analog face for each zone, or the time as hours over minutes | World clock zones | 12 s |
| Contest countdown | Days to the next contest, then hours and minutes within 4 days. Shows In progress while it runs. The bar fills when the screen appears | Contests | 12 s |
| Weather | Animated icon, current temperature, and forecast | Latitude, longitude | 12 s |
| Weather alert | Flashing red border with the active National Weather Service alert text | Latitude, longitude, and the Weather alert check box | 12 s, only when an alert is active |
| Net schedule | Next net: day, time, frequency, and name, with a tower that pulses a broadcast signal | Nets | 12 s |
| Aurora | Current Kp, whether aurora is likely at your latitude, and the Kp needed. The Kp bar fills to the current value in steps | Latitude | 12 s |
| ISS pass | Next visible pass: radio time for the full pass, visible time, peak height, and direction. The pass graphic shows first, then the details | N2YO key, latitude, longitude | 24 s: 14 s graphic, 10 s details |
| Meteor showers | Next major shower and days to its peak | None | 15 s |

The Clock screen also shows during startup, before the board joins Wi-Fi, even when its box is unticked.

## Screen previews

The pictures below are simulated from the firmware with sample station data. They are not photographs of a running unit, and the lettering may differ slightly on the panel.

| | | |
| --- | --- | --- |
| ![Startup](screenshots/startup.png) Startup | ![Splash](screenshots/splash.png) Splash | ![Clock](screenshots/clock.png) Clock |
| ![Solar](screenshots/solar.png) Solar | ![Bands](screenshots/bands.png) Bands | ![DX spots](screenshots/dxspots.png) DX spots |
| ![Earth](screenshots/earth.png) Earth | ![Sun](screenshots/sun.png) Sun | ![Moon](screenshots/moon.png) Moon |
| ![World clock](screenshots/zones.png) World clock, analog | ![World clock digital](screenshots/zones_digital.png) World clock, digital | ![Contest](screenshots/contest.png) Contest |
| ![Weather](screenshots/weather.png) Weather | ![Weather alert](screenshots/wxalert.png) Weather alert | ![Nets](screenshots/nets.png) Nets |
| ![Aurora](screenshots/aurora.png) Aurora | ![ISS pass](screenshots/iss.png) ISS pass, upcoming | ![ISS pass in progress](screenshots/iss_now.png) ISS pass, in progress |
| ![Meteor](screenshots/meteor.png) Meteor | | |

## Getting the data

Several fields need information from outside sources. Each part below says where to find it and what to type.

### Latitude and longitude

1. Open a map such as Google Maps and find your home.
2. Right-click the spot. The menu shows the coordinates at the top, for example 40.0000, -75.0000.
3. Type the first number in Latitude and the second in Longitude. West longitudes are negative.

### DX cluster

A DX cluster is a telnet server that relays spots from other operators. The board connects to it, logs in with your callsign, and reads the spot lines.

1. Choose a cluster node that you are allowed to use. Cluster networks publish current node lists online; search for the list and use one that is listed as open to new users.
2. Copy the node's host name and port from its listing. Many nodes use port 7300, but use the port the node lists.
3. Type the host and port in the field, with a colon between them and no http:// or spaces, for example dxc.example.net:7300. The example is not a real node.
4. Set your callsign in the Station section, because the board uses it to log in.
5. Leave the field blank to turn the DX cluster off.

Node lists: [DX Zone telnet directory](https://www.dxzone.com/dx3195/dx-cluster-telnet-links.html) and [qsl.net telnet cluster list](https://www.qsl.net/kl7jef/telnetcluster.htm). Background on connecting: [DX Cluster wiki, How to connect](https://wiki.dxcluster.org/wiki/How_to_connect).

Telnet sends data without encryption, and the node asks only for a callsign. Do not use a password on this connection.

### N2YO key for the ISS pass

1. Go to n2yo.com and create a free account. Confirm the email address they send you.
2. Log in and open your account or profile page.
3. Find the API key section. Generate a key if none is shown, then copy it.
4. Paste the key into the N2YO API key field and save.

The free account allows 1,000 requests per hour. The board asks for passes once an hour. If it finds no visible pass in the next two days, it waits two days before asking again.

### Nets

Use the net schedule published by your local net or club. Each net is one entry: priority, day, local time (24-hour), frequency in MHz, and the net name. Separate entries with semicolons. The settings table gives a worked example.

### Contests

Use the rules or calendar published by the contest sponsor. Enter a recurring contest by its rule, such as 4SAT JUN 1800 for the fourth Saturday of June at 18:00 UTC. Enter a one-time contest by its date and time in UTC, such as 2027-06-26 18:00. Check each date against the sponsor each year, because recurring rules can shift.

## Security

- **Change the default password first.** The factory password is hamdash1. On your first save, type it in Current web password, type your new password in New web password, and save.
- **The settings page is not encrypted.** It uses plain http on your home network. Do not forward port 8080 from your router to the internet.
- **CircuitPython web password.** The CircuitPython web workflow, which the software update uses, has its own password, `hamdash1`. It is set in `settings.toml` as `CIRCUITPY_WEB_API_PASSWORD`. Change it there as well as on the settings page.
- **PC mode.** Tick "Leave drive for PC editing on next boot" to let the board's storage appear on a PC after the next restart. While PC mode is on, the web page cannot save. To return to web mode, delete the file named PCMODE from the board's drive on the PC, then reset the board.
- Anyone who knows the current web password can change the settings, so keep it private.

## Photo screen (experimental)

The photo screen shows one picture, drawn at 64 by 32 pixels with up to 256 colors. It appears after the splash screen when the Photo screen is ticked. Its time on screen is the Photo seconds value. If no photo is on the board, the screen shows NO PHOTO.

To put a photo on the board through the CircuitPython interface:

1. On your PC, install Python 3 and the Pillow library (`pip install pillow`).
2. In the repository's `tools` folder, run the converter on your picture:

   ```
   python3 make_photo.py yourpicture.jpg
   ```

   This writes `photo.bin`. Add `--grayscale` for a cleaner image on LEDs, and `--gamma 1.4` (the default) to darken the midtones. Use a higher value for darker midtones.
3. Open the board's CircuitPython interface in a browser at `http://ADDRESS/`, with no port number. Sign in with the CircuitPython web password.
4. Upload `photo.bin` to the top level of the board's drive, in the same place as `code.py`. An existing `photo.bin` is replaced.
5. Saving the file restarts the board. The photo appears the next time the Photo screen runs.

To remove the photo, delete `photo.bin` in the same interface. The screen then shows NO PHOTO. You can also untick the Photo screen on the settings page.

The settings page has its own Photo section. It converts a picture in the browser and uploads it without a restart. It is the same feature and is also experimental.

## Updating the software

Updates come from the project's GitHub repository: https://github.com/Unixgod2000/MY-Ham-Dash

1. On the repository page, select **Code**, then **Download ZIP**. Unzip the file on your PC. If you cloned the repository with git, run `git pull` instead.
2. Open the board's CircuitPython web workflow in a browser at `http://ADDRESS/`, using the board's address with no port number. Sign in with the CircuitPython web password, `hamdash1` unless you changed it.
3. Copy these files from the unzipped folder to the board's drive: `code.py`, `webcfg.py`, `land.py`, and the `fonts` folder.
4. Copy `settings.toml` only if you changed the CircuitPython password on the board. The copy in the repository sets it back to `hamdash1`.
5. Do not copy `secrets.py` or upload the example settings file. Your Wi-Fi password, callsign, and other settings are in `secrets.py` on the board, and an upload would overwrite them.
6. Saving a file restarts the board automatically. You can also restart it by unplugging the power and plugging it in again.
7. Check the startup screen, then open the settings page. If an update adds a setting, fill it in and save.

Use the CircuitPython interface for file changes. In this build, the drive that appears on a PC is not available for uploads, so the copy-to-PC method is not an option.

Check the GitHub repository for updates from time to time, including security patches. Updates are announced on the repository page. Apply them as described above.

## Troubleshooting

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| NO WI-FI screen | Wrong network name or password, or the board is out of range | Check the Station fields. Move the board or router closer, then reset. |
| Settings page does not open | Wrong address, or the phone or PC is on a different network | Confirm the address and port 8080. Check that the device is on the same Wi-Fi. Look for hamdash in the router's list of devices. |
| Save message: Current web password is wrong | Wrong password | Use the current password. The factory default is hamdash1 unless it was changed. |
| Save message: PC mode is on | PC mode is active | Delete the PCMODE file on the PC and reset the board. |
| Save message: A number is missing or out of range | A number field is empty or outside its range | Check the ranges in the settings table, such as brightness 0.01 to 1.0. |
| ISS screen: Add N2YO key | No N2YO key is saved | Follow the N2YO steps in the data section. |
| ISS screen: No visible pass in next 2 days | Normal. No pass is visible from your location in the next two days | No action needed. The board checks again after two days. |
| Contest: NONE SET | The Contests field is blank or the rule is not valid | Enter a contest, such as FIELD DAY \| 4SAT JUN 1800, then save. |
| DX cluster: waiting for spots | No spots yet, or the connection failed | Wait a few minutes. Check the host and port, and make sure a callsign is set. |
| DX cluster: NOT SET | The DX cluster field is blank | Enter a host and port in the settings. |
| Aurora: NOT YET | Normal when the Kp index is below the level needed for your latitude | No action needed. The screen updates as the Kp index changes. |
| Clock shows the wrong time | UTC offset is wrong, or the board has not synced | Check the UTC offset in Station. Give the board a few minutes online after a reset. |

If none of these fits, reset the board and check the screens again. Resetting clears the in-memory timers, so the next data pulls happen at once.

## Sources

The dashboard reads these services. Each one sets its own limits.

- Solar flux, K index, and band conditions: [hamqsl.com solar data](https://www.hamqsl.com/solarxml.php)
- Planetary Kp index for the aurora screen: [NOAA Space Weather Prediction Center](https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json)
- ISS position on the Earth screen: [wheretheiss.at](https://api.wheretheiss.at/v1/satellites/25544)
- ISS pass times: [N2YO](https://www.n2yo.com), free API key required
- Weather forecast and alerts (US locations): [National Weather Service API](https://api.weather.gov)
- DX spots: the telnet DX cluster node you enter in the settings
- DX cluster node lists: [DX Zone telnet directory](https://www.dxzone.com/dx3195/dx-cluster-telnet-links.html) and [qsl.net telnet cluster list](https://www.qsl.net/kl7jef/telnetcluster.htm)
- DX cluster background: [DX Cluster wiki, How to connect](https://wiki.dxcluster.org/wiki/How_to_connect)

The links are the services' public pages. Check them if a screen shows no data for more than a day.

## Land map credit

The Earth screen's land map is made from Natural Earth 1:110m Land, a public domain dataset from naturalearthdata.com. The data was rasterized to the 64×32 grid in land.py for this project. The Earth screen's region colors and polar ice areas were set by hand for this project.
