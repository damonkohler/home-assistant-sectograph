# Sectograph

A dashboard card for Home Assistant that shows today's calendar events on a
24-hour dial.

<img src="docs/sectograph.png" width="412"
  alt="A round 24-hour dial with six events as colored wedges, two trips in brown with a car and a bicycle in them, a gold and blue line for day and night, and sun, alarm and weather icons around the edge">

The dial goes round once in 24 hours. Midnight is at the top and noon is at the
bottom. The red hand shows the current time, and the ring around the clock in
the middle fills up as the day goes by.

- **Events:** each event is a colored wedge from its start to its end. Its
  name is in it, upright and as large as fits; in a small wedge it is tilted or
  cut short. Events that overlap go into separate rings, up to four. All-day
  events show as a badge.
- **Sun:** two icons mark sunrise and sunset. The line around the dial is gold
  by day and blue by night, with a dot in the gap for dawn and for dusk.
- **Trips (optional):** a brown wedge starts when you have to leave and ends
  when the event starts. An icon in it shows how you travel. When the wedge has
  no room for the icon, the icon is at the edge of the dial instead.
- **Alarm (optional):** an icon shows when your alarm goes off.
- **Weather (optional):** just inside the day and night line, two colored bands
  show the weather. The outer one is the temperature: the wider, the warmer
  compared with the other hours, and its color goes from blue for cold to red
  for hot. The inner one, light blue, is the chance of rain: the wider, the more
  likely. Every three hours there is a weather icon with the temperature.

Point at a wedge or an icon to see its details, or press it to show them below
the dial.

## Installation

The card needs Home Assistant 2023.12 or newer. Choose one of the three ways
below. Don't use two of them at once.

### Marketplace

Home Assistant 2026.11 and newer have the Marketplace. It replaced HACS.

1. Go to **Settings** > **Marketplace**.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter
   `https://github.com/damonkohler/home-assistant-sectograph` and select
   **Add**. If Home Assistant asks you to connect GitHub first, follow its
   steps. If it asks for a type, choose **Dashboard**.
4. Select the repository in the list, then select **Install**, and **Install**
   again in the dialog.
5. Reload the page in your browser.

### HACS

Use this way if your Home Assistant is older than 2026.11 and you have
[HACS](https://hacs.xyz/).

1. Open HACS.
2. Select the three dots in the top right corner, then
   **Custom repositories**.
3. Enter `https://github.com/damonkohler/home-assistant-sectograph`, choose
   the type **Dashboard** and select **Add**.
4. Find the repository in HACS, open it and select **Download**.
5. Reload the page in your browser.

### By hand

1. Open the
   [latest release](https://github.com/damonkohler/home-assistant-sectograph/releases/latest)
   and download its source code as a zip file.
2. Copy the two `.js` files from the zip file into the folder `www/sectograph`
   in your Home Assistant configuration folder. The card needs both files.
3. If there was no `www` folder before, restart Home Assistant.
4. Go to **Settings** > **Dashboards**, open the three dots menu and select
   **Resources**. Home Assistant 2024.9 and older show this menu only in
   advanced mode: first select your name at the bottom of the sidebar and turn
   on **Advanced mode**.
5. Add a resource with the URL `/local/sectograph/sectograph-card.js?v=v1.1.0`
   and the type **JavaScript module**. Replace `v1.1.0` with the version you
   downloaded.
6. Reload the page in your browser.

### Dashboard resources in YAML

If you manage dashboard resources in YAML, Home Assistant can't add the card's
address for you. Install the card first, in one of the three ways above (by hand:
only steps 1 to 3). Then add the address to `configuration.yaml`. If the file
already has a `lovelace:` part, add the lines there. If that part already has
`resources:`, add only the two lines of the card to that list: with a second
`resources:`, Home Assistant would drop your other cards.

**Home Assistant 2026.2 and newer:**

```yaml
lovelace:
  resource_mode: yaml
  resources:
    - url: /local/community/home-assistant-sectograph/sectograph-card.js?v=v1.1.0
      type: module
```

**Home Assistant 2023.12 to 2026.1:**

```yaml
lovelace:
  mode: yaml
  resources:
    - url: /local/community/home-assistant-sectograph/sectograph-card.js?v=v1.1.0
      type: module
```

- **Use the block for your version.** Home Assistant 2026.1 and older refuse
  `resource_mode`. Home Assistant 2026.12 and newer ignore `mode`, and without
  `resource_mode: yaml` they ignore the list too.
- **These lines change more than this card.** Home Assistant then loads only the
  resources in this list, not those you added under **Resources**. With
  `mode: yaml` it also reads your main dashboard from the file
  `ui-lovelace.yaml`. If you don't want that, leave these lines out. The
  Marketplace and HACS then add the address themselves; if you copied the files,
  do steps 4 to 6 of [By hand](#by-hand).
- **If you copied the files by hand,** the address starts with
  `/local/sectograph/` instead.

Restart Home Assistant after you add these lines. If the installation created
the `www` folder, addresses with `/local/` work only after this restart. Then
reload the page in your browser.

`v=` holds the version you installed. **Change it each time you update the
card.** Browsers keep files from `/local/` for up to 31 days and load a new one
only when its address changes. After you change it, open the dashboard with the
card and select **Reload resources** in its three dots menu, or restart Home
Assistant. Then reload the page in your browser.

## Example

Edit a dashboard, add a card and look for "Sectograph" in the list of cards. The
new card starts with your calendars. It has no visual editor: Home Assistant
shows its options as YAML.

This is all the card needs:

```yaml
type: custom:sectograph-card
entities:
  - calendar.home
```

## Options

| Option | Default | What it does |
| --- | --- | --- |
| `entities` | none, required | The list of calendars to show. |
| `hide_full_day_events` | `false` | `true` hides the badges of all-day events. On a day with several all-day events, their badges cover each other. |
| `show_sun` | `true` | `false` hides the sunrise and sunset icons and the line for day and night. |
| `transit_entities` | none | The list of leave-time sensors to show as trips, see [Trips](#trips). |
| `alarm_time_entity` | none | An `input_datetime` with the time of your alarm. |
| `alarm_switch_entity` | none | An entity that is `on` while the alarm is set, such as an `input_boolean`. The alarm shows only when you give both alarm options. |
| `weather_entity` | none | A `weather` entity with an hourly forecast. |

The sun needs no option: the card reads it from `sun.sun`, which comes with Home
Assistant.

An example with every option:

```yaml
type: custom:sectograph-card
entities:
  - calendar.home
  - calendar.work
hide_full_day_events: true
show_sun: true
transit_entities:
  - entity: sensor.dentist_leave_time
    name: Ada
  - sensor.next_trip
alarm_time_entity: input_datetime.alarm
alarm_switch_entity: input_boolean.alarm
weather_entity: weather.home
```

### Trips

A trip comes from a sensor that knows when you have to leave. Home Assistant has
no such sensor of its own. You need an integration that provides one, or a
[template sensor](https://www.home-assistant.io/integrations/template/).

An entry of `transit_entities` is the sensor's entity ID, or a mapping with
these keys:

- `entity`: the sensor's entity ID. Required.
- `name`: whose trip it is. The card adds this name to the trip's details, for
  example "Leave 12:45 · 30 min drive · Ada".

The sensor has to provide this:

| Part of the sensor | Needed | What it holds |
| --- | --- | --- |
| State | yes | The time to leave. |
| `event_start_time` attribute | yes | The start of the event you travel to. It must be later than the time to leave. |
| `travel_mode` attribute | no | `drive`, `transit`, `walk` or `bicycle`. This chooses the icon. Any other text shows a general icon. |
| `travel_duration` attribute | no | How long the trip takes, as text, such as `30 min`. The card shows it as it is. |

Both times must be written with a date, a `T`, a time and an offset from UTC,
such as `2031-05-14T12:45:00+02:00`. In a template, `.isoformat()` writes a time
this way. Without it there is a space instead of the `T`, and the card leaves
the trip out. It also leaves out a trip that isn't today, or whose sensor lacks
one of the two times.

This template sensor in `configuration.yaml` shows the same trip every day.
Replace the two times with your own templates, and restart Home Assistant after
you add it. If the file already has a `template:` part, add only the lines below
`template:` to it:

```yaml
template:
  - sensor:
      - name: Dentist leave time
        device_class: timestamp
        state: "{{ today_at('12:45').isoformat() }}"
        attributes:
          event_start_time: "{{ today_at('13:30').isoformat() }}"
          travel_mode: drive
          travel_duration: 30 min
```

### Drawing rules

[docs/drawing-rules.md](docs/drawing-rules.md) describes exactly what the card
draws: every size and color, how it places names, and what it does when there
is no room or no data.

## Troubleshooting

### The card does not show

- **"Custom element doesn't exist" or "Custom element not found":** the browser
  didn't load the card. Reload the page first. If that doesn't help, look
  whether the card's address is under **Resources** (step 4 of
  [By hand](#by-hand) says where that is), or in your YAML. In YAML, check the
  line above the list too, see
  [Dashboard resources in YAML](#dashboard-resources-in-yaml). Then open the
  address in your browser, after the address of your Home Assistant. You should
  see a page of code. If you see an error instead, the address is wrong or the
  files aren't there. If the `www` folder is new, restart Home Assistant.
- **A message about `entities` or `transit_entities`:** the option isn't
  written the way the card expects. Compare it with the examples above. The
  card needs at least one calendar.
- **"Could not load" and a name below the dial:** Home Assistant didn't return
  the events of that calendar. Check the calendar in Home Assistant. The card
  asks again every 14 minutes.

### An old version stays after an update

Reload the page. Then look which version the browser loaded: open the browser's
developer tools and select **Console**. The card writes one line there when it
loads, such as `sectograph-card v1.1.0`.

If you still see the old version and you manage resources in YAML, or copied
the files by hand, change the version after `v=` in the card's address, as
described under [Installation](#installation).

### The card is installed twice

The console then says `sectograph-card is installed twice`, with the address of
the copy that isn't used. The card still works, but you may see an old version.
Keep one of the two and remove the other one's address under **Resources**
(step 4 of [By hand](#by-hand) says where that is), or from your YAML. Then
reload the page.

### Something else

Open an [issue](https://github.com/damonkohler/home-assistant-sectograph/issues)
with the card's version, your Home Assistant version and the card's YAML. Replace
names you don't want to publish.

[CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the tests.

## Credits and licenses

- **DailyGrapher:** this card started as a copy of
  [DailyGrapher](https://github.com/000miix/DailyGrapher) by 000miix, with
  additions by trstns. It was changed in May and June 2024, January 2026 and
  December 2026: a 24-hour dial instead of a 12-hour one, new drawing code,
  and the sun, trips, alarm and weather. This repository's history shows each
  change.
- **License:** the card is free software under the
  [GNU General Public License, version 3](LICENSE), as DailyGrapher is. It
  comes without any warranty.
- **[Lit](https://lit.dev/)** 3.3.3, in `lit-core-3.3.3.min.js`, is by Google
  LLC under the BSD 3-Clause License.
- **[Material Design Icons](https://pictogrammers.com/library/mdi/)** by
  Pictogrammers are under the Apache License 2.0.

[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) holds the full notices.
