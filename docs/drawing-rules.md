# Drawing rules

What the Sectograph card draws, exactly: where each part sits, which
color it takes, and what it does when there is no room or no data. The
tests in `tests/` check these rules.

Sizes are CSS pixels. Contrasts are WCAG contrasts, against the dial at the
place where the color shows.

## Dial

- **Surface:** the dial is a dark disc, up to 380 px across, whatever the
  theme: a radial gradient from `#23252c` at the center to `#141519` at the
  edge.
- **From the edge inward:**

  | Part | Place |
  | --- | --- |
  | Gutter, with the edge icons | the outer 20 px |
  | Day and night line, 5 px wide | its middle 23 px in from the edge |
  | Weather graphs | outward and inward from a circle 32 px in |
  | Hour numbers | their middles on a circle 51 px in |
  | Rings, with the events and trips | from 64 px in to 50 px from the center |
  | Center | the inner 45 px |

- **Center:** a near-black disc (`#0e0f12`) shows the time in 26 px medium
  weight and below it the weekday and the day of the month in 12 px gray
  (8:1).
- **Day ring:** a ring 3 px wide around the disc fills with the day: coral
  (`#ff5b50`) from the top clockwise to the present time, gray for the rest. In
  the first minute after midnight it is gray but for a round coral dot at the
  top.
- **Hand:** a coral line 2 px wide with a dark edge of 1 px on either side runs
  from the day ring to the day and night line's circle at the present time, and
  ends there in a dot 4.6 px across, also when no line shows. The hand lies over
  the events and the icons in their wedges. Its dot ends where the gutter
  begins, so it never covers an icon there.
- **Numbers:** every hour shows its number, upright, in three steps: 0, 6, 12
  and 18 in 16 px and white; 3, 9, 15 and 21 in 13 px and light gray (10:1); the
  other hours in 10 px and gray (5.5:1).

## Travel time

- **Sensors:** list the leave-time sensors a card should show under
  `transit_entities`. Such a sensor's state is the leave time, and its
  `event_start_time` attribute the start of the event the trip goes to. It
  may also carry `travel_mode` and `travel_duration`. An entry is the
  sensor's entity ID, or a mapping with `entity` and an optional `name`,
  the person whose trip it is.

  ```yaml
  type: custom:sectograph-card
  entities:
    - calendar.home
  transit_entities:
    - entity: sensor.ada_leave_time
      name: Ada
    - sensor.next_trip
  ```

- **Wedges:** each sensor whose window, from its leave time to its
  `event_start_time`, shares part of the dial's day shows one wedge over
  that part, in solid orange-brown (`#a8702f`), beneath the events. Its shape is
  that of the events' wedges (see [Wedges](#wedges)).
- **Overlapping trips** each show their own wedge, the longer one under the
  shorter, by the parts of their windows that are on the dial. The wedge on top
  hides what is under it and has a dark edge of 1 px around it, so the two stay
  apart without a brighter color. Trips with the same window look like one.
- **Under an event** a trip doesn't show. The event has a dark edge of 1 px
  around it there, or its white outline while it is in progress.
- **Past trips:** once the trip's event has started, its wedge is at 35%
  opacity. The dial shows through it, not a trip under it.
- **Travel icons:** each trip also gets an icon, in its wedge when it fits
  there, else in the gutter. The icon shows the sensor's `travel_mode`: a
  car (`mdi:car`) for `drive`, a bus (`mdi:bus`) for `transit`, a walker
  (`mdi:walk`) for `walk` and a bicycle (`mdi:bicycle`) for `bicycle`. Any
  other mode, `unknown` or no mode shows the generic `mdi:map-marker-path`.
  The icons are pale orange (`#ffe4c4`).
- **In the wedge:** the icon is 10 px across and level. Its middle is at the
  middle angle of the wedge, as far as the wedge lies on the dial's day, and
  10 px inside the wedge's outer edge.
  - **Fit:** a circle of 10 px around the icon's middle must be at least 2 px
    from both sides of the wedge. On a 380 px dial that takes a trip of about 28
    minutes, on a 280 px dial one of about 49.
  - **Order:** trips take their places by leave time, then by their place in
    `transit_entities`. A trip whose box would overlap an icon that already
    sits in a wedge gets its icon in the gutter.
  - **On top:** the icon lies over the event wedges, their outlines, the bars
    and the continuation arrows, and event names keep clear of its box. The
    hand and the all-day badges may lie over it.
  - **No background:** what lies under the icon shows around and between its
    lines. The icon is 3.4:1 against the wedges of trips, also where they
    overlap, and at least 3.8:1 against an event or a bar over them. It is faint
    over white (a current event's outline, the edge of a bar or an arrow).
  - **Short events:** on a small dial the icon's box may cover a short event
    completely, a zero-duration event's bar included. The event then shows
    only between the icon's lines, and pointing at it or pressing it there
    shows the trip.
  - **Past trips:** the icon of a past trip is at 35% opacity, as its wedge
    is, and may have less contrast.
- **In the gutter:** an icon that doesn't sit in its wedge is 14 px across and
  sits in the gutter (see [Sun](#sun)), beside the sun markers, at its leave
  time, or at 00:00 when the leave time is on the day before. It is 14:1
  against the gutter, and covers no part of the day and night line and no
  number, wedge, name or sun marker. The next two rules are only about these
  icons.
- **Merging:** icons in the gutter whose boxes overlap, directly or through a
  chain of overlapping icons, show as one icon at the leave time of the
  group's earliest trip. It shows the mode its trips share, or the generic
  icon when their modes differ.
- **Beside a sun marker or the alarm icon:** the sun markers and the alarm
  icon keep their places. A sun marker and the alarm icon whose boxes are
  less than 16 px apart (a travel icon's width plus 2 px) are one
  obstacle; a sun marker or alarm icon far from the others is an obstacle
  of its own. An obstacle spans from its earliest to its latest edge, gap
  included. A travel icon that would overlap an obstacle, or sit in the
  gap inside one, moves along the gutter to the obstacle's end nearer its
  leave time (the group's earliest leave time for a merged icon; the later
  end on a tie), just far enough to leave half a pixel between it and the
  obstacle, so no travel icon stays in the gap inside an obstacle. Beside
  a lone sun marker that means away from it, to the later side when the
  leave time is the sun time. A travel icon in the gap between two
  obstacles stays at its leave time when it overlaps neither. A moved
  icon that then overlaps another merges with it, the merged icon goes
  back to its earliest trip's leave time and moves off the obstacle again
  if it must, until no icon overlaps another icon, a sun marker or the
  alarm icon.
- **Details:** hovering over a travel icon shows a line per trip it stands
  for (one in its wedge stands for its own trip alone), for example
  `Leave 7:45 · 20 min drive · Ada`: the real leave time (also for an icon at
  00:00), the sensor's `travel_duration`, its `travel_mode` and the `name`
  its entry gives. An entry without a name, or with a blank one, names
  nobody; the card never takes a name from the sensor's friendly name. A
  missing value, an empty duration and an `unknown` mode are left out.
  Hovering over a wedge where no event or icon covers it lists the same for
  its trip and for every trip whose window overlaps or meets it. Pressing an
  icon or a wedge shows the lines below the dial (press again to hide them).
- **No wedge** and no icon show for a sensor that is missing,
  `unavailable` or `unknown`, whose state or `event_start_time` is not a
  valid timestamp, whose leave time is at or after its `event_start_time`,
  or whose window misses the dial's day; the rest of the card renders as it
  would without it. A valid timestamp is an ISO 8601 date and time with an
  offset, as Home Assistant writes it (see [Sun](#sun)).

## Day and refresh

- **Midnight:** the card checks the clock every 10 seconds. Within a minute
  of midnight, while the card stays open, the dial moves to the new day and
  asks every calendar for it; the sun markers, the day and night line, the
  weather graphs and marks, the travel wedges and the travel icons follow the
  new day too.
  A card shown again after midnight (after a view switch, say) moves to the
  new day as soon as it is back on the page.
- **Refresh:** the card asks its calendars again every 14 minutes, so a
  calendar change, or a calendar that failed and answers again, shows
  within 15 minutes without a reload. A refresh without changes keeps
  every event's color and ring.
- **Failed calendars** are asked again on every refresh. A calendar that
  answered earlier in the day and then fails keeps showing its last-known
  events.
- **Until a calendar answers for the new day,** it shows the parts of its
  last-known events that fall on the new day. Such an event keeps its whole
  interval for its order, ring, color and the all-day rule; only its
  drawing stops at midnight. An event that ends exactly at midnight, or an
  all-day event of the old day, no longer shows.
- **Notice:** a calendar that failed, or that has not answered for the new
  day a minute after midnight, is named in the notice below the dial until
  it answers again. A request still in flight in that first minute is not a
  failure.
- **Selection:** when the events change, the text shown by pressing a wedge,
  a "+N" mark, a sun marker, the alarm icon, a travel icon, a weather mark
  or a trip's wedge is hidden, so
  it never lists an event the dial no longer shows. A change to a
  leave-time sensor alone does not hide it.
- **All-day events** come from Home Assistant with date-only bounds, read
  as local midnight. Such an event is always all-day, even on the 23-hour
  day when daylight saving starts.

## Rings

- **Placement:** timed events (events shorter than 24 hours) are sorted
  chronologically: by start, then end, then summary, then the calendar's
  position in `entities`. In that order each event goes into the outermost
  ring that holds no event it overlaps. Two events overlap when each starts
  before the other ends, so back-to-back events share a ring, and a day
  without overlaps uses one ring.
- **Up to four rings** share the band between the center and the hour
  numbers, which stay uncovered, 2 px apart. The rings follow the dial's
  width. On a 380 px dial that band is 76 px deep, on a 280 px dial 26 px,
  so names in two or more rings are cut or left out sooner on a narrow dial.
  Below about 250 px the innermost of four rings starts to slip under the
  center.
- **Overflow:** an event that finds all four rings taken shows no wedge.
  Instead the innermost ring shows a "+N" mark for each run of such events
  (overflow events that touch or overlap form one run), where N is the
  number of events in it. Hovering over the mark lists their summaries.
  Marks of runs close together (or on either side of midnight) move apart
  along the ring, so no mark covers another.
- **Names:** each event's wedge shows its summary (runs of spaces shown as one)
  in white, in medium weight, bold while the event is in progress. The text has
  the largest of these sizes that fits:

  | Text | Line | To the inner and outer edge | To the sides |
  | --- | --- | --- | --- |
  | 12 px | 14 px | 4 px | 2 px |
  | 11 px | 13 px | 4 px | 2 px |
  | 10 px | 12 px | 4 px | 2 px |
  | 9 px | 10.5 px | 2.5 px | 1.5 px |
  | 8 px | 9.5 px | 2.5 px | 1.5 px |

  The last two columns are the least room around the lines, measured on the wedge
  as drawn. The white outline of an event in progress counts as the wedge's edge.
  The lines stay inside the round corners, and clear of "+N" marks, continuation
  arrows, zero-duration bars and the travel icons that sit in wedges.
- **Upright names:** a name is upright when all of it fits that way, on one to
  three level lines, centered under each other, as near to the middle of the
  wedge as they fit. It takes the largest size that fits, then the fewest lines.
- **Names along the wedge:** a name that doesn't fit upright runs along the
  radius or curves along the ring, on up to six lines, in the middle between its
  ring's inner and outer edge. It takes the largest size at which all of it fits
  either way, and runs along the radius when both ways fit at that size. A curved
  line spans at most half the dial.
- **Cut names:** a name that fits in neither way ends in an ellipsis. It runs
  along the radius or the ring, at the size and the way that show the most
  characters, and at the larger size when two show as many. A wedge with no room
  even for three characters and an ellipsis shows no name, nor does an event with
  an empty summary.
- **Lines** break only at spaces. Every line but the last holds whole words, so
  a word too long for its line ends the name with an ellipsis, and nothing
  follows it. Lines along the radius lie side by side, like ordinary text turned
  to follow the radius. Curved lines lie on circles one inside the next, all
  centered on the same angle, at least a line apart, the outermost and innermost
  as far out and in from the ring's middle. The lines between are evenly spaced,
  or where their circles hold more of the name. The first line is on the side the
  letters' tops point to.
- **Reading direction:** a name along the radius runs from the center outward on
  the right half of the dial (before 12:00) and from the edge inward on the left
  half (from 12:00 on). A curved name on the top half (from 18:00 to before
  06:00) runs clockwise with its letters' tops toward the edge; on the bottom
  half (from 06:00 to before 18:00) it runs counter-clockwise with their tops
  toward the center. So no name is upside down.
- **Steady names:** a name keeps its place, size and direction as the clock
  moves. It is laid out again only when its text, its wedge, the start or end of
  its event's progress, the dial's width, the font or something around it
  changes.
- **Full summaries:** hovering over a wedge shows the event's full summary, and
  pressing a wedge or a "+N" mark shows the summaries below the dial (press again
  to hide them). An all-day badge lets the pointer through to the wedges under
  it.
- **Zero-duration events** show as a thin bar across their ring at their
  time, in the event's color with a thin white edge. Bars at the same moment, or
  minutes apart, split the ring's width between them, the earliest innermost. A
  wedge that starts or ends at a bar is cut back along the bar, and the bar
  narrows beside a very short wedge, so no two shapes in a ring cover each
  other. A wedge too short to stay 2 px wide even beside the narrowest bars is
  not cut: it keeps its full span in the outer third of its ring, and the bars
  beside it shrink into the inner two thirds, together with every bar that
  shares the ring's width with them.
- **Very short events** widen to at least 2 px at the ring's inner edge,
  but only into free room, never onto the event beside them.
- **"+N" marks** are near-black discs with a white edge of 1 px and white text.
  Where the disc is smaller than its text, on a small dial, the text has a
  near-black edge of its own.
- **Past midnight:** an event that continues past midnight ends in an
  arrowhead in its own color with a thin white edge, inside its own wedge.
- **Trips' wedges** span all the rings, beneath the events. The travel
  icons in them lie above the events (see [Travel time](#travel-time)).

## Wedges

- **Corners:** the wedges of events and trips have round corners of 8 px, less
  where a wedge has no room for that: a corner takes at most half of the ring's
  depth and half of the wedge's width.
- **Gaps:** wedges that meet at one time, in a ring or a trip and an event, lie
  2 px apart, as do an event that ends at midnight and one in its ring that
  starts at the midnight before. Each gives 1 px, along the whole of its side.
  Wedges that nearly meet give only what is missing to 2 px at the ring's inner
  edge. Two trips that meet have the dark edge of 1 px between them instead.
- **Short wedges:** a gap never leaves a wedge narrower than 2 px at its outer
  edge, and takes nothing from one that is narrower already. The wedge beside it
  gives no more than its own 1 px.
- **Measured before:** the travel icons' places and the least widths of very
  short events go by the wedge before its gaps and its round corners.
- **In progress:** a white outline of 1.5 px lies along the wedge's edge, inside
  it. On a wedge under 6 px wide at its outer edge the outline lies outside the
  color, so that enough of the color shows, and may cover the edge of the wedge
  beside it.

## Sun

- **Gutter:** the outermost 20 px of the dial is the gutter, which shows only
  the dial's own surface. The sun markers, the alarm icon, the travel icons that
  don't sit in their wedges and the weather marks sit in it, centered across it,
  so nothing colored is ever behind them. Everything else on the dial lies
  inward of it.
- **Which way up:** every icon in the gutter follows one rule. When the time it
  marks is after 06:00 and before 18:00, it is turned a half turn in place, so
  its top points toward the dial's center. At any other time, 06:00 and 18:00
  included, its top points toward the edge. So an icon that sits at its time is
  never upside down. A travel icon there marks its leave time, or 00:00 when that
  is on the day before, and a merged one that of its earliest trip. The time
  decides, not the place: an icon that moves past 06:00 or 18:00 to make room
  keeps the way up of its time. The turn changes neither an icon's place nor its
  size. A travel icon in its wedge is level instead (see
  [Travel time](#travel-time)).
- **Markers:** the dial shows a sunrise marker and a sunset marker in the
  gutter, outside the line, the numbers and the rings, so they cover no
  wedge and no number. Sunrise shows the
  `mdi:weather-sunset-up` icon and sunset `mdi:weather-sunset-down`, both
  pale yellow and 14 px across, so they differ in shape, not only in color.
  Hovering over a marker shows its name and time, and pressing it shows them
  below the dial (press again to hide them), so a touch panel can read
  them.
- **Day and night line:** a line 5 px wide with round ends, on the circle 23 px
  in from the dial's edge, is gold (`#f0b445`) from sunrise to sunset and indigo
  (`#3a4aa0`) from dusk to dawn. The tips of its ends are at those times. The two
  colors are 4.2:1 apart, and the indigo is 2.2:1 against the dial. The line
  looks the same with and without a forecast.
- **Twilight:** from dawn to sunrise and from sunset to dusk the line has a gap,
  with one dim gold dot (`#836630`, 3 px across) in its middle. A gap that
  leaves less than 2 px on either side of the dot shows none. On a 280 px dial
  that is a twilight under about 14 minutes.
- **Without twilight:** when dawn or dusk is missing, not a valid timestamp, or
  not in the order dawn, sunrise, sunset, dusk, the gold and the indigo meet at
  sunrise and sunset, 2 px apart.
- **Times:** the markers and the line read `sun.sun`'s `next_rising`,
  `next_setting`, `next_dawn` and `next_dusk`. Once today's time has passed,
  Home Assistant gives tomorrow's, so the card steps the time back by whole
  days of 24 hours until it falls on the dial's day. A time on the day
  before a daylight-saving change therefore keeps its real time, within the
  few minutes the sun moves from one day to the next. A valid timestamp is
  an ISO 8601 date and time with an offset, as Home Assistant writes it;
  text the browser would still read as a date, such as `Sunday 5` or
  February 30, is not one.
- **No markers and no line** show when the card sets `show_sun: false`, when
  `sun.sun` is missing, or when `next_rising` or `next_setting` is missing or
  not a valid timestamp. The gutter, the numbers, the rings, the weather graphs
  and the hand keep their places. The events render the same either way.
- **Icon source:** the sun icons are the path data of `mdiWeatherSunsetUp`
  and `mdiWeatherSunsetDown`, the travel icons (see
  [Travel time](#travel-time)) that of `mdiCar`, `mdiBus`, `mdiWalk`,
  `mdiBicycle` and `mdiMapMarkerPath`, the alarm icon (see
  [Alarm](#alarm)) that of `mdiAlarm`, and the weather marks' icons (see
  [Weather](#weather)) that of `mdiWeatherSunny`, `mdiWeatherNight`,
  `mdiWeatherPartlyCloudy`, `mdiWeatherCloudy`, `mdiWeatherFog`,
  `mdiWeatherRainy`, `mdiWeatherPouring`, `mdiWeatherLightning`,
  `mdiWeatherLightningRainy`, `mdiWeatherSnowy`, `mdiWeatherSnowyRainy`,
  `mdiWeatherHail`, `mdiWeatherWindy`, `mdiWeatherWindyVariant` and
  `mdiCloudQuestion`, from Material Design Icons by Pictogrammers
  (`https://pictogrammers.com/library/mdi/`), copied unchanged from the
  `@mdi/js` 7.4.47 npm package (`mdi.js`, tarball integrity
  `sha512-KPnNOtm5i2pMabqZxpUz7iQf+mfrYZyKCZ8QNz85czgEt7cuHcGorWfdzUMWYA0SD+a6Hn4FmJ+YhzzzjkTZrQ==`).
  The icons are licensed under the Apache License 2.0
  (`https://www.apache.org/licenses/LICENSE-2.0`), as the package's
  `LICENSE` states. The card draws them inline, not through `ha-icon`, so
  it needs nothing from Home Assistant's icon set.
  `tests/sectograph_card_mdi.py` holds the same strings.

## Alarm

- **Entities:** `alarm_time_entity` names an `input_datetime` that holds a
  time, and `alarm_switch_entity` an entity that is `on` while the alarm is
  set.

  ```yaml
  alarm_time_entity: input_datetime.alarm
  alarm_switch_entity: input_boolean.alarm
  ```

- **Icon:** while the switch's state is `on` and the time entity holds a
  valid time, the gutter shows an alarm clock (`mdi:alarm`), 14 px across
  and pale blue (`#a8dcff`, 12:1 against the gutter), at that time of day
  on the dial's day. Only the time of day counts, whatever day the alarm
  is meant for: an alarm set in the evening for the next morning shows at
  its morning time, and a date the time entity also holds is ignored. A
  time that does not exist on the dial's day (the hour skipped when
  daylight saving starts) shows at the first instant after the skip, for
  example 02:30 at 03:00.
- **Beside a sun marker:** the sun marker keeps its place. An alarm icon
  that would overlap it moves along the gutter away from it, to the later
  side when the alarm time is the sun time, just far enough to leave half a
  pixel between them. Travel icons in the gutter then make room for both (see
  [Travel time](#travel-time)).
- **Details:** hovering over the icon shows `Wake-up alarm` and the time,
  for example `Wake-up alarm 6:30`, and pressing it shows the same below
  the dial (press again to hide it).
- **No icon** shows when the switch is in any other state (`off`,
  `unavailable`, `unknown`) or missing, when the time is `unknown`,
  `unavailable`, not a time or missing, or when the card names only one of
  the two entities. A state written as Home Assistant writes an
  `input_datetime` (`06:30:00`, or `2031-02-13 06:30:00` with a date) is a
  valid time. A change to either entity shows as soon as Home Assistant
  sends it.

## Weather

- **Entity:** `weather_entity` names a `weather` entity with an hourly
  forecast.

  ```yaml
  weather_entity: weather.home
  ```

- **Graphs:** while the forecast holds an hour of the dial's day that has not
  ended, two graphs drawn as widths show inward of the day and night line. Both
  start at the circle 32 px in from the dial's edge: the temperature reaches
  outward, toward the line, and the chance of precipitation inward, toward the
  numbers. At least 1 px beside the line stays dark. The graphs have no details
  of their own, and the card shows no legend.
- **Between the hours:** an hour's value shows at the middle of the hour. From
  there the width goes over to the next hour's smoothly, level at both middles
  and never beyond either value. Before the first middle of an unbroken run of
  hours and after its last one the width stays level.
- **Shown hours:** the graphs show the forecast hours of the dial's day that
  have not ended, so they start where the current hour starts. An hour that has
  ended (once the next hour starts), an hour the forecast does not cover and the
  hour skipped when daylight saving starts show nothing: the graphs end at the
  edge of the hour before and start again at that of the hour after. When
  daylight saving ends, the repeated hour shows the later of its two forecast
  hours.
- **Temperature width:** the coldest of the shown hours reaches 1 px and the
  warmest 5 px, with the others evenly in between: with 5 °C and 15 °C as the
  two ends, 10 °C reaches 3 px. So the width compares the hours with each other;
  the color tells how warm it is. When an hour ends or a new forecast arrives,
  the ends may change, and the widths with them. When every shown hour has the
  same temperature, or only one hour has any, it reaches 5 px. The earlier of
  two repeated hours doesn't count.
- **Precipitation width:** 100 % reaches 6 px, 50 % 3 px and 0 % shows nothing.
  Chances below 0 % or above 100 % count as 0 % and 100 %.
- **Missing values:** a value that is missing or not a number breaks its graph
  as a missing hour does, and a missing temperature doesn't count as the coldest
  or the warmest. The hour's other value still shows.
- **Temperature color:** the hue runs from blue (240°) at −10 °C and below to
  red (0°) at 30 °C and above, evenly in between: −5 °C is a mid blue,
  3 °C turquoise, 10 °C green, 20 °C yellow. Between two hours each place has the
  color of its own in-between temperature. Every temperature color is at least
  3.8:1 against the dial. The blues are the darkest, so that the rain stands out
  from them. A `temperature_unit` of °F is converted to °C first.
- **Precipitation color:** one blue (`#4b9fe0`, 6.1:1), whatever the chance. It
  is at least 1.5:1 against every temperature color up to 3 °C.
- **Marks:** each forecast hour of the dial's day that has not ended and
  starts at 00:00, 03:00, 06:00, 09:00, 12:00, 15:00, 18:00 or 21:00 shows
  a weather mark in the gutter at its hour: the condition's icon, 14 px
  across, and the temperature beside it in 11 px text, both near-white
  (`#eeeeee`, 15:1 against the gutter). The icons are Home Assistant's:
  a sun for `sunny`, a moon for `clear-night`, a part-cloud for
  `partlycloudy`, a cloud for `cloudy`, fog for `fog`, rain for `rainy`
  and `pouring`, lightning for `lightning` and `lightning-rainy`, snow for
  `snowy` and `snowy-rainy`, hail for `hail` and wind for `windy` and
  `windy-variant` (each its own `mdi:weather-*` icon). A missing or any
  other condition, such as `exceptional`, shows a cloud with a question
  mark (`mdi:cloud-question`). The temperature is rounded to a whole
  degree, halves up, with a real minus sign: −0.5 °C shows `0°`, 1.5 °C
  `2°` and −1.5 °C `−1°`; a value that rounds to zero shows `0°`, never
  `−0°`. The rounding is exact on the reading's decimal digits, so a °F
  reading that is a half in °C rounds up too: 32.9 °F (0.5 °C) shows `1°`.
  A missing temperature, one that is not a number, or a °F reading too
  large to convert leaves the icon alone. The icon and the temperature
  sit side by side along the gutter, placed so that the point midway
  between them is at the hour. The pair turns as one (see "Which way up"
  under [Sun](#sun)), so the temperature does not read upside down either.
- **Beside other icons:** the icons in the gutter lay out in a fixed order:
  the sun markers, the alarm icon, the travel icons, then the weather marks.
  A mark whose box (its icon and its temperature together) would overlap a
  sun marker, the alarm icon or a travel icon in the gutter in its final
  place, or an earlier mark, is left out. The other icon stays where it is,
  and marks never move. A travel icon in its wedge leaves no mark out.
- **Details:** hovering over a mark shows its hour, the condition's name,
  the temperature (rounded as on the mark) and the chance of
  precipitation as a whole percent, for example
  `15:00 · Snowy · −1 °C · 83 % precipitation` or
  `3:00 · Clear night · 2 °C · 10 % precipitation`. The names are Sunny,
  Clear night, Partly cloudy, Cloudy, Fog, Rainy, Pouring, Lightning,
  Lightning and rain, Snowy, Snow and rain, Hail, Windy and Windy and
  cloudy; any other condition is shown as given. A missing
  value is left out. Pressing a mark shows the same below the dial (press
  again to hide it). A mark goes within a minute of its hour ending, with
  no new forecast needed.
- **No weather:** with no `weather_entity`, with the entity missing or
  `unavailable`, when subscribing fails, or when the forecast holds no hour
  of the day that has not ended, neither graphs nor weather marks show, as
  without the option, and the card shows no error. With `show_sun: false` the
  weather graphs and marks keep their places.
- **Forecast subscription:** Home Assistant no longer keeps forecasts in the
  entity's attributes, so the card subscribes to them
  (`weather/subscribe_forecast`, `forecast_type: hourly`) through
  `hass.connection` and never calls `weather.get_forecasts`. It holds one
  subscription while it is on the page and none off it, and shows the latest
  message. A new forecast, an hour ending and midnight show within a minute.
  A new connection object closes the old subscription and opens one new one.
  A reconnect of the same object (seen as `hass.connected` turning true
  again or as the connection's `ready` event) opens one new one too; Home
  Assistant dropped the old one with the old socket, so the card only
  forgets it. It never calls an unsubscribe from before the reconnect: the
  library numbers its commands again on each socket, so that call would
  cancel whichever subscription now holds the old number. The card turns the
  library's own re-subscription off (`resubscribe: false`), so a reconnect
  never leaves two. A message from a closed or replaced subscription changes
  nothing, and a subscription that answers after the card left the page is
  closed at once.
- **Recovery:** a failed subscription is retried at most once a minute,
  except for `forecast_not_supported`, which waits for a configuration
  change or the entity to come back. A request rejected because the
  connection dropped is not a failure: the forecast stays and the card
  subscribes again at its next tick once connected, with no wait. While the
  entity is missing or `unavailable` the card drops its forecast and holds
  no subscription; it subscribes again when the entity returns. A
  subscription that sends nothing within a minute of opening, or whose
  entity's `last_updated` moves more than 30 minutes past its value at the
  latest message, is reopened, at most once every 30 minutes, keeping the
  current forecast until the new subscription answers. The 30 minutes are
  tuned to an integration that writes its state about every minute and
  pushes a forecast about every 10 minutes: three missed pushes. An
  integration that pushes less often may be reopened more often than it
  needs. The check compares Home Assistant's timestamps only, so a
  browser clock that is off does not matter.
- **Trust:** forecast values come from an outside service, so only finite
  numbers reach a color or a mark's size, and a condition is only ever
  shown as text.

## Colors

- **Neighbors never share a color:** each event's color differs from the
  colors of the events it is next to in time, the events before and after
  it in its ring, and the events it overlaps, whichever calendars they come
  from and in whatever order the calendars answer. The palette has six
  colors: blue, violet, crimson, olive, green and teal. Each is a little
  darker toward its ring's inner edge. An event never has
  more than five neighbors colored before it, so one color is always free.
- **Midnight:** when the day's first event starts at or before midnight, an
  event that reaches the next midnight also differs from the first event's
  color, since the two meet at the top of the dial.
- **Stable colors and rings:** an event's color and ring depend only on the
  day's events, not on the time, so they stay as the clock moves. Only its
  treatment changes, the same in every ring:
  - upcoming: the solid palette color;
  - in progress: the solid palette color, a white outline (see
    [Wedges](#wedges)) and a bold name;
  - past: 42% opacity, a darker shade of the same color. The dial shows
    through it, not a trip under it.
- **Past midnight:** the arrowhead takes the event's color and treatment.
- **Trips:** orange-brown is reserved for the wedges of trips. Every palette
  color is at least 40 degrees of hue away from it.
- **Readability:** white names reach at least 4.5:1 everywhere on every
  palette color, upcoming and in progress, and each color is at least 3:1
  against the dial at its ring's outer edge. Past events and trips are dimmed on
  purpose, with their names, bars and icons.
- **All-day badges** are near-black (`#0e0f12`) with white text and a light gray
  edge of 1 px (`#c3c7cf`).

A calendar that fails to load, or answers with something other than a list
of events, is named in a notice below the dial; the other calendars' events
still show (see [Day and refresh](#day-and-refresh)).

## Vendored Lit

The card imports Lit from `lit-core-3.3.3.min.js` beside it, not from a
CDN. That file is the Lit 3.3.3 core bundle (BSD-3-Clause), downloaded unchanged from
`https://cdn.jsdelivr.net/gh/lit/dist@3.3.3/core/lit-core.min.js`, with
sha256 `f607f470475d8ab790754cb70f72cdbe2390c4a57ab59df6cdb360eeb72bd87c`.
`tests/test_sectograph_card_lifecycle.py` pins that hash. To update Lit,
add another release's `core/lit-core.min.js` under a name that holds its
version and remove the old file. Then search the repo for the old version
and hash and update every place that names them. The version in the name
makes browsers fetch the new file instead of a cached old one.
