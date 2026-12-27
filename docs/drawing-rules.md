# Drawing rules

What the Sectograph card draws, exactly: where each part sits, which
color it takes, and what it does when there is no room or no data. The
tests in `tests/` check these rules.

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
  `event_start_time`, shares part of the dial's day shows one orange wedge
  over that part, beneath the events. Overlapping windows each show their
  own wedge.
- **Travel icons:** each trip also gets an icon, in its wedge when it fits
  there, else in the gutter. The icon shows the sensor's `travel_mode`: a
  car (`mdi:car`) for `drive`, a bus (`mdi:bus`) for `transit`, a walker
  (`mdi:walk`) for `walk` and a bicycle (`mdi:bicycle`) for `bicycle`. Any
  other mode, `unknown` or no mode shows the generic `mdi:map-marker-path`.
  The icons are pale orange (`#ffe4c4`).
- **In the wedge:** the icon's box is 12 px across. It sits at the middle
  angle of the wedge, as far as the wedge lies on the dial's day, with its
  outer side 1 px inside the wedge's outer edge.
  - **Fit:** the box must be at least 1 px from both sides of the wedge. On a
    380 px dial that takes a trip of about 29 minutes, on a 280 px dial one of
    about 51.
  - **Order:** trips take their places by leave time, then by their place in
    `transit_entities`. A trip whose box would overlap an icon that already
    sits in a wedge gets its icon in the gutter.
  - **On top:** the icon lies over the event wedges, their glow, the bars and
    the continuation arrows, and event labels keep clear of its box. The red
    hour hand and the all-day badges may lie over it.
  - **No background:** what lies under the icon shows around and between its
    lines. The icon is 3.5:1 against the orange of its wedge and at least
    4.5:1 against an event or a bar over that wedge. It is faint over white (a
    current event's glow, an arrow's outline) and may be fainter where the
    wedges of several trips overlap.
  - **Short events:** on a small dial the icon's box may cover a short event
    completely, a zero-duration event's bar included. The event then shows
    only between the icon's lines, and pointing at it or pressing it there
    shows the trip.
  - **Past trips:** once the trip's event has started, the icon is at 35%
    opacity, as the wedge is, and may have less contrast.
- **In the gutter:** an icon that doesn't sit in its wedge is 14 px across and
  sits in the gutter (see [Sun](#sun)), beside the sun markers, at its leave
  time, or at 00:00 when the leave time is on the day before. It is well over
  3:1 against the gutter's dark color, and covers no part of the rim and no
  numeral, wedge, label or sun marker. The next two rules are only about these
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
  asks every calendar for it; the sun markers, the rim, the weather
  graphs and marks, the travel wedges and the travel icons follow the new
  day too.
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
  or a transit wedge is hidden, so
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
- **Up to four rings** share the band between the center time display and
  the hour numerals, which stay uncovered. The rings follow the dial's
  width. On a 380 px dial that band is 76 px deep, on a 280 px dial 26 px,
  so labels in two or more rings truncate or hide sooner on a narrow dial.
  Below about 250 px the innermost of four rings starts to slip under the
  center display.
- **Overflow:** an event that finds all four rings taken shows no wedge.
  Instead the innermost ring shows a "+N" mark for each run of such events
  (overflow events that touch or overlap form one run), where N is the
  number of events in it. Hovering over the mark lists their summaries.
  Marks of runs close together (or on either side of midnight) move apart
  along the ring, so no mark covers another.
- **Labels** run along the radius or curve along the arc, on one line or
  more (up to six). A label is centered between its ring's inner and
  outer edge, and stays inside its wedge, clear of "+N" marks,
  continuation arrows, zero-duration bars and the travel icons that sit in
  their wedges. It shows the whole summary
  (runs of spaces shown as one) when that fits. Otherwise it shows the
  longest start of the summary, at least three characters, that fits with
  an ellipsis. Either way it takes as few lines as that text needs.
  A label curves along the arc only when that shows more of the summary
  than a label along the radius does; when both show the same, it stays
  along the radius. A curved line spans at most half the dial.
- **Lines** break only at spaces. Every line but the last holds whole
  words, so a word too long for its line ends the label with an
  ellipsis, and nothing follows it. A label along the radius sets its
  lines side by side, like ordinary text turned to follow the radius. A
  curved label sets them on circles one inside the next, all centered on
  the same angle, at least a line apart, the outermost and innermost as
  far out and in from the ring's middle. They are evenly spaced, a line
  apart or spread further toward the ring's edges when the longer outer
  circles then hold more of the summary. With three lines or more, a line
  between the outermost and innermost may also sit off even spacing, when
  its circle there holds more of the summary (a longer circle further
  out, or one clear of a continuation arrow or a travel icon). The first
  line is on the side the letters' tops point to.
- **Reading direction:** a label along the radius runs from the center
  outward on the right half of the dial (before 12:00) and from the rim
  inward on the left half (from 12:00 on). A curved label on the top half
  (from 18:00 to before 06:00) runs clockwise with its letters' tops
  toward the rim; on the bottom half (from 06:00 to before 18:00) it runs
  counter-clockwise with their tops toward the center. So no label is
  upside down.
- **Hidden labels:** a wedge with no room even for three characters and
  an ellipsis, either way, shows no label, nor does an event with an
  empty summary. Hovering over a wedge shows the event's full summary,
  and pressing a wedge or a "+N" mark shows the summaries below the dial
  (press again to hide them). An all-day badge lets the pointer through
  to the wedges under it.
- **Zero-duration events** show as a thin bar across their ring at their
  time. Bars at the same moment, or minutes apart, split the ring's width
  between them, the earliest innermost. A wedge that starts or ends at a
  bar is cut back along the bar, and the bar narrows beside a very short
  wedge, so no two shapes in a ring cover each other. A wedge too short to
  stay 2 px wide even beside the narrowest bars is not cut: it keeps its
  full span in the outer third of its ring, and the bars beside it shrink
  into the inner two thirds, together with every bar that shares the
  ring's width with them.
- **Very short events** widen to at least 2 px at the ring's inner edge,
  but only into free room, never onto the event beside them.
- **Past midnight:** an event that continues past midnight ends in an
  arrowhead outlined in white, inside its own wedge.
- **Transit wedges** span all the rings, beneath the events. The travel
  icons in them lie above the events (see [Travel time](#travel-time)).

## Sun

- **Gutter:** the outermost 20 px of the dial is the gutter, a band in the
  dial's own dark color (`#252526`) with no rim color, whatever the theme.
  The sun markers, the alarm icon, the travel icons that don't sit in their
  wedges and the weather marks sit in it, centered across it, so nothing
  colored is ever behind them.
  The rim, the tick marks, the hour numerals and the rings all lie inward
  of it, and the red hour hand stops at the rim's outer edge, so it never
  covers an icon in the gutter.
- **Which way up:** every icon on the dial follows one rule. When the time
  it marks is after 06:00 and before 18:00, it is turned a half turn in
  place, so its top points toward the dial's center. At any other time, 06:00
  and 18:00 included, its top points toward the edge. So an icon that sits
  at its time is never upside down. A travel icon in its wedge marks the
  wedge's middle. One in the gutter marks its leave time, or 00:00 when that
  is on the day before, and a merged one that of its earliest trip. The time
  decides, not the place: an icon that moves past 06:00 or
  18:00 to make room keeps the way up of its time. The turn changes neither
  an icon's place nor its size.
- **Markers:** the dial shows a sunrise marker and a sunset marker in the
  gutter, outside the rim, the numerals and the rings, so they cover no
  wedge and no numeral. Sunrise shows the
  `mdi:weather-sunset-up` icon and sunset `mdi:weather-sunset-down`, both
  pale yellow and 14 px across, so they differ in shape, not only in color.
  Hovering over a marker shows its name and time, and pressing it shows them
  below the dial (press again to hide them), so a touch panel can read
  them.
- **Rim:** the 18 px band just inside the gutter, under the tick marks and
  outside the hour numerals, is a warm dark gold from sunrise to sunset and
  near-black navy from dusk to dawn, with a gradient between the two across
  each twilight (dawn to sunrise, sunset to dusk). The two colors differ by
  a WCAG contrast of 3.3:1. Every tick mark lies within the rim, also when
  it is not colored, and keeps at least 3:1 against the rim under it.
  When dawn or dusk is missing, not a valid timestamp, or not in the order
  dawn, sunrise, sunset, dusk, the rim switches between day and night at
  sunrise and sunset, with no gradient.
- **Times:** the markers and the rim read `sun.sun`'s `next_rising`,
  `next_setting`, `next_dawn` and `next_dusk`. Once today's time has passed,
  Home Assistant gives tomorrow's, so the card steps the time back by whole
  days of 24 hours until it falls on the dial's day. A time on the day
  before a daylight-saving change therefore keeps its real time, within the
  few minutes the sun moves from one day to the next. A valid timestamp is
  an ISO 8601 date and time with an offset, as Home Assistant writes it;
  text the browser would still read as a date, such as `Sunday 5` or
  February 30, is not one.
- **No markers and no rim** show when the card sets `show_sun: false`, when
  `sun.sun` is missing, or when `next_rising` or `next_setting` is missing or
  not a valid timestamp: the dial stays plain dark. The gutter, the ticks,
  the numerals and the rings keep their places. The events render the
  same either way.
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
  and pale blue (`#a8dcff`, 10.5:1 against the gutter), at that time of day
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

- **Weather band:** while the forecast holds an hour of the dial's day that
  has not ended, day and night (as in [Sun](#sun)) keep only the outer 6 px of
  the 18 px rim. The inner 12 px are the weather band, which shows two graphs
  drawn as widths. Both start at the band's middle, 6 px from either edge: the
  temperature fills outward, toward the day and night colors, and the chance
  of precipitation fills inward, toward the numerals. Each forecast hour fills
  its hour's arc, from the hour's start to its end. The rest of the band shows
  the gutter's dark color, never the day and night colors. The tick marks
  paint over the band. It has no details of its own, and the card shows no
  legend.
- **Dark line:** the band's outermost 1 px, beside the day and night colors,
  is always dark. At 15 to 22 °C the temperature color is an olive yellow, and
  without the line it would look like part of the gold day stripe.
- **Shown hours:** the graphs show the forecast hours of the dial's day that
  have not ended. An hour that has ended (once the next hour starts), an hour
  the forecast does not cover and the hour skipped when daylight saving starts
  fill nothing. When daylight saving ends, the repeated hour shows the later
  of its two forecast hours.
- **Temperature width:** the coldest of the shown hours fills 1 px and the
  warmest 5 px, with the others evenly in between: with 5 °C and 15 °C as the
  two ends, 10 °C fills 3 px. So the width compares the hours with each other;
  the color tells how warm it is. When an hour ends or a new forecast arrives,
  the ends may change, and the widths with them. When every shown hour has the
  same temperature, or only one hour has any, it fills 5 px. The earlier of
  two repeated hours doesn't count.
- **Precipitation width:** 100 % fills 6 px, 50 % fills 3 px and 0 % nothing.
- **Missing values:** a value that is missing or not a number fills nothing,
  and a missing temperature doesn't count as the coldest or the warmest. The
  hour's other value still shows.
- **Temperature color:** the hue runs from blue (240°) at −10 °C and below to
  red (0°) at 30 °C and above, evenly in between: −5 °C is a mid blue,
  0 °C teal, 10 °C green, 20 °C olive yellow. Every temperature color has
  the same brightness (a relative luminance of 0.11), so each tick keeps at
  least 4:1 against it. A `temperature_unit` of °F is converted to °C
  first.
- **Precipitation color:** the color brightens from the gutter's dark color
  at 0 % toward a steel blue (`#36709a`, 2.9:1 against the gutter) at
  100 %, so a higher chance always stands out more. Chances below 0 % or
  above 100 % count as 0 % and 100 %, for the width too.
- **Marks:** each forecast hour of the dial's day that has not ended and
  starts at 00:00, 03:00, 06:00, 09:00, 12:00, 15:00, 18:00 or 21:00 shows
  a weather mark in the gutter at its hour: the condition's icon, 14 px
  across, and the temperature beside it in 11 px text, both near-white
  (`#eeeeee`, 13:1 against the gutter). The icons are Home Assistant's:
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
  of the day that has not ended, the rim shows day and night alone, as
  without the option, no weather mark shows, and the card shows no error.
  With `show_sun: false` the weather graphs and marks keep their places
  and the day and night stripe stays dark.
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
  colors: blue, violet, crimson, olive, green and teal. An event never has
  more than five neighbors colored before it, so one color is always free.
- **Midnight:** when the day's first event starts at or before midnight, an
  event that reaches the next midnight also differs from the first event's
  color, since the two meet at the top of the dial.
- **Stable colors and rings:** an event's color and ring depend only on the
  day's events, not on the time, so they stay as the clock moves. Only its
  treatment changes, the same in every ring:
  - upcoming: the palette color at 80% opacity;
  - in progress: 95% opacity, a white glow around the wedge and a bold
    label;
  - past: 50% opacity, a darker shade of the same color.
- **Past midnight:** the arrowhead takes the event's color and treatment.
- **Transit:** orange is reserved for transit wedges. Every palette color is
  at least 40 degrees of hue away from it.
- **Readability:** white labels reach a WCAG contrast of at least 4.5:1 on
  every palette color, upcoming and in progress. Past labels are dimmed on
  purpose.
- **All-day badges** keep their light blue.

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
