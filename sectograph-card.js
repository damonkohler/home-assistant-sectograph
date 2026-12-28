/*
 * Sectograph card for Home Assistant: the day's calendar events on a dial.
 * https://github.com/damonkohler/home-assistant-sectograph
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2023 000miix, trstns
 * Copyright (C) 2024-2026 damonkohler
 *
 * Changed from DailyGrapher (https://github.com/000miix/DailyGrapher) in
 * 2024 and 2026. This card comes without any warranty; the license is at
 * https://www.gnu.org/licenses/gpl-3.0.html.
 *
 * The icons are Material Design Icons, Copyright Pictogrammers, under the
 * Apache License 2.0 (https://www.apache.org/licenses/LICENSE-2.0).
 */

// Lit 3.3.3 core, vendored next to the card (docs/drawing-rules.md
// "Vendored Lit").
import { LitElement, html, svg, css, unsafeCSS } from "./lit-core-3.3.3.min.js";

// The card's version, written as the tag of its release.
const VERSION = "v1.1.0";

// 24 hours of absolute time.
const DAY_MS = 8.64e7;
// An event lasting at least this long is an all-day event, shown as a badge.
const ALL_DAY_MS = DAY_MS;

// The card's clock ticks this often; each tick also checks whether the
// day has changed (see tick), so the new day shows within a minute.
const TICK_MS = 10000;
// The calendars are asked again this often, so a change made just after
// one request shows within 15 minutes, a tick's delay included.
const REFRESH_MS = 14 * 60000;
// After midnight, a calendar still asked for the new day is listed as
// failed once this much of the new day has passed.
const ROLLOVER_GRACE_MS = 60000;

// The entity whose `next_rising` and `next_setting` place the sun markers,
// and whose `next_dawn` and `next_dusk` give the line's twilight.
const SUN_ENTITY = "sun.sun";

// The sun markers' icons: Material Design Icons by Pictogrammers (Apache
// License 2.0), the path data of mdiWeatherSunsetUp and mdiWeatherSunsetDown
// copied unchanged out of the @mdi/js 7.4.47 package (docs/drawing-rules.md
// "Sun"). Each is drawn on MDI's 24-unit grid, SUN_ICON_PX across.
const SUN_ICONS = {
  rise: {
    icon: "mdi:weather-sunset-up",
    name: "Sunrise",
    path:
      "M3,12H7A5,5 0 0,1 12,7A5,5 0 0,1 17,12H21A1,1 0 0,1 22,13A1,1 0 0,1 " +
      "21,14H3A1,1 0 0,1 2,13A1,1 0 0,1 3,12M15,12A3,3 0 0,0 12,9A3,3 0 0,0 " +
      "9,12H15M12,2L14.39,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 " +
      "9.61,5.42L12,2M3.34,7L7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 " +
      "5.25,10 5.11,10.79L3.34,7M20.65,7L18.88,10.79C18.74,10 18.47,9.23 " +
      "18.05,8.5C17.63,7.78 17.1,7.15 16.5,6.64L20.65,7M12.71,16.3L15.82," +
      "19.41C16.21,19.8 16.21,20.43 15.82,20.82C15.43,21.21 14.8,21.21 14.41," +
      "20.82L12,18.41L9.59,20.82C9.2,21.21 8.57,21.21 8.18,20.82C7.79,20.43 " +
      "7.79,19.8 8.18,19.41L11.29,16.3C11.5,16.1 11.74,16 12,16C12.26,16 " +
      "12.5,16.1 12.71,16.3Z",
  },
  set: {
    icon: "mdi:weather-sunset-down",
    name: "Sunset",
    path:
      "M3,12H7A5,5 0 0,1 12,7A5,5 0 0,1 17,12H21A1,1 0 0,1 22,13A1,1 0 0,1 " +
      "21,14H3A1,1 0 0,1 2,13A1,1 0 0,1 3,12M15,12A3,3 0 0,0 12,9A3,3 0 0,0 " +
      "9,12H15M12,2L14.39,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 " +
      "9.61,5.42L12,2M3.34,7L7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 " +
      "5.25,10 5.11,10.79L3.34,7M20.65,7L18.88,10.79C18.74,10 18.47,9.23 " +
      "18.05,8.5C17.63,7.78 17.1,7.15 16.5,6.64L20.65,7M12.71,20.71L15.82," +
      "17.6C16.21,17.21 16.21,16.57 15.82,16.18C15.43,15.79 14.8,15.79 14.41," +
      "16.18L12,18.59L9.59,16.18C9.2,15.79 8.57,15.79 8.18,16.18C7.79,16.57 " +
      "7.79,17.21 8.18,17.6L11.29,20.71C11.5,20.9 11.74,21 12,21C12.26,21 " +
      "12.5,20.9 12.71,20.71Z",
  },
};
const SUN_ICON_PX = 14;

// The dial's surface: a radial gradient from DIAL_CENTER to DIAL_EDGE, in
// every theme.
const DIAL_CENTER = "#23252c";
const DIAL_EDGE = "#141519";

// The gutter: the outermost band of the dial, this wide, which shows nothing
// but the dial's surface and the edge icons (sun, alarm, the travel icons that
// don't sit in their wedges, and the weather marks), centered across it
// (EDGE_ICON_INSET_PX in from the dial's edge). Everything else on the dial
// (the day and night line, the weather graphs, the numbers, the rings and the
// hand) lies inward of it.
const GUTTER_PX = 20;
const EDGE_ICON_INSET_PX = (GUTTER_PX - SUN_ICON_PX) / 2;

// The travel icons: Material Design Icons by Pictogrammers (Apache License
// 2.0), the path data of mdiCar, mdiBus, mdiWalk, mdiBicycle and
// mdiMapMarkerPath copied unchanged out of the same @mdi/js 7.4.47 package
// (docs/drawing-rules.md "Travel time"), by icon name. A trip shows the icon
// of its `travel_mode` (TRAVEL_MODE_ICONS); any other mode, `unknown` or none
// shows GENERIC_TRAVEL_ICON. Each is drawn on MDI's 24-unit grid,
// WEDGE_ICON_PX across in its trip's wedge and TRAVEL_ICON_PX in the gutter.
const TRAVEL_ICONS = new Map([
  [
    "mdi:car",
    "M5,11L6.5,6.5H17.5L19,11M17.5,16A1.5,1.5 0 0,1 16,14.5A1.5,1.5 0 0,1 " +
    "17.5,13A1.5,1.5 0 0,1 19,14.5A1.5,1.5 0 0,1 17.5,16M6.5,16A1.5,1.5 0 0," +
    "1 5,14.5A1.5,1.5 0 0,1 6.5,13A1.5,1.5 0 0,1 8,14.5A1.5,1.5 0 0,1 6.5,16" +
    "M18.92,6C18.72,5.42 18.16,5 17.5,5H6.5C5.84,5 5.28,5.42 5.08,6L3,12V20" +
    "A1,1 0 0,0 4,21H5A1,1 0 0,0 6,20V19H18V20A1,1 0 0,0 19,21H20A1,1 0 0,0 " +
    "21,20V12L18.92,6Z",
  ],
  [
    "mdi:bus",
    "M18,11H6V6H18M16.5,17A1.5,1.5 0 0,1 15,15.5A1.5,1.5 0 0,1 16.5,14A1.5," +
    "1.5 0 0,1 18,15.5A1.5,1.5 0 0,1 16.5,17M7.5,17A1.5,1.5 0 0,1 6,15.5A1.5," +
    "1.5 0 0,1 7.5,14A1.5,1.5 0 0,1 9,15.5A1.5,1.5 0 0,1 7.5,17M4,16C4,16.88 " +
    "4.39,17.67 5,18.22V20A1,1 0 0,0 6,21H7A1,1 0 0,0 8,20V19H16V20A1,1 0 0," +
    "0 17,21H18A1,1 0 0,0 19,20V18.22C19.61,17.67 20,16.88 20,16V6C20,2.5 " +
    "16.42,2 12,2C7.58,2 4,2.5 4,6V16Z",
  ],
  [
    "mdi:walk",
    "M14.12,10H19V8.2H15.38L13.38,4.87C13.08,4.37 12.54,4.03 11.92,4.03" +
    "C11.74,4.03 11.58,4.06 11.42,4.11L6,5.8V11H7.8V7.33L9.91,6.67L6,22H7.8" +
    "L10.67,13.89L13,17V22H14.8V15.59L12.31,11.05L13.04,8.18M14,3.8C15,3.8 " +
    "15.8,3 15.8,2C15.8,1 15,0.2 14,0.2C13,0.2 12.2,1 12.2,2C12.2,3 13,3.8 " +
    "14,3.8Z",
  ],
  [
    "mdi:bicycle",
    "M19 10C18.44 10 17.91 10.11 17.41 10.28L14.46 4.5H11V6H13.54L14.42 7.72" +
    "L12 13.13L10.23 8.95C10.5 8.85 10.74 8.58 10.74 8.25C10.74 7.84 10.41 " +
    "7.5 10 7.5H8C7.58 7.5 7.24 7.84 7.24 8.25S7.58 9 8 9H8.61L10.86 14.25" +
    "H9.92C9.56 11.85 7.5 10 5 10C2.24 10 0 12.24 0 15S2.24 20 5 20C7.5 20 " +
    "9.56 18.15 9.92 15.75H12.5L15.29 9.43L16.08 10.96C14.82 11.87 14 13.34 " +
    "14 15C14 17.76 16.24 20 19 20S24 17.76 24 15 21.76 10 19 10M5 18.5C3.07 " +
    "18.5 1.5 16.93 1.5 15S3.07 11.5 5 11.5C6.67 11.5 8.07 12.68 8.41 14.25" +
    "H4V15.75H8.41C8.07 17.32 6.67 18.5 5 18.5M19 18.5C17.07 18.5 15.5 16.93 " +
    "15.5 15C15.5 13.92 16 12.97 16.77 12.33L18.57 15.85L19.89 15.13L18.1 " +
    "11.63C18.39 11.56 18.69 11.5 19 11.5C20.93 11.5 22.5 13.07 22.5 15" +
    "S20.93 18.5 19 18.5Z",
  ],
  [
    "mdi:map-marker-path",
    "M18,15A3,3 0 0,1 21,18A3,3 0 0,1 18,21C16.69,21 15.58,20.17 15.17,19H14" +
    "V17H15.17C15.58,15.83 16.69,15 18,15M18,17A1,1 0 0,0 17,18A1,1 0 0,0 18," +
    "19A1,1 0 0,0 19,18A1,1 0 0,0 18,17M18,8A1.43,1.43 0 0,0 19.43,6.57" +
    "C19.43,5.78 18.79,5.14 18,5.14C17.21,5.14 16.57,5.78 16.57,6.57A1.43," +
    "1.43 0 0,0 18,8M18,2.57A4,4 0 0,1 22,6.57C22,9.56 18,14 18,14C18,14 14," +
    "9.56 14,6.57A4,4 0 0,1 18,2.57M8.83,17H10V19H8.83C8.42,20.17 7.31,21 6," +
    "21A3,3 0 0,1 3,18C3,16.69 3.83,15.58 5,15.17V14H7V15.17C7.85,15.47 8.53," +
    "16.15 8.83,17M6,17A1,1 0 0,0 5,18A1,1 0 0,0 6,19A1,1 0 0,0 7,18A1,1 0 0," +
    "0 6,17M6,3A3,3 0 0,1 9,6C9,7.31 8.17,8.42 7,8.83V10H5V8.83C3.83,8.42 3," +
    "7.31 3,6A3,3 0 0,1 6,3M6,5A1,1 0 0,0 5,6A1,1 0 0,0 6,7A1,1 0 0,0 7,6A1," +
    "1 0 0,0 6,5M11,19V17H13V19H11M7,13H5V11H7V13Z",
  ],
]);
const TRAVEL_MODE_ICONS = new Map([
  ["drive", "mdi:car"],
  ["transit", "mdi:bus"],
  ["walk", "mdi:walk"],
  ["bicycle", "mdi:bicycle"],
]);
const GENERIC_TRAVEL_ICON = "mdi:map-marker-path";
// An icon in its wedge is level. Its middle lies WEDGE_ICON_IN_PX inside the
// wedge's outer edge, and a circle as wide as the icon around it keeps
// WEDGE_ICON_CLEAR_PX from the wedge's sides (see layoutWedgeIcons). It has no
// background: its color (--travel) is 3.4:1 against a trip's wedge (--transit)
// and at least 3.8:1 against every event over the wedge (EVENT_PALETTE). Over
// white (a current event's outline, the edge of a bar or an arrowhead) it may be
// fainter.
const WEDGE_ICON_PX = 10;
const WEDGE_ICON_IN_PX = 10;
const WEDGE_ICON_CLEAR_PX = 2;
const TRAVEL_ICON_PX = 14;
// A travel icon moved off a sun icon stops with this gap between their
// boxes, under the 1 px the move may leave (see layoutTravelIcons).
const TRAVEL_GAP_PX = 0.5;
// Moving and merging repeat at most this many times (see
// layoutTravelIcons); a layout settles in a few.
const TRAVEL_LAYOUT_ROUNDS = 64;
// A leave time this close to a sun time, in degrees, is a tie.
const TIE_DEG = 1e-6;
// Sun and alarm icons whose boxes are less than a travel icon's width plus
// this far apart are one obstacle to the travel icons (see
// layoutTravelIcons).
const OBSTACLE_GAP_PX = 2;

// The wake-up alarm's icon: Material Design Icons by Pictogrammers (Apache
// License 2.0), the path data of mdiAlarm copied unchanged out of the same
// @mdi/js 7.4.47 package (docs/drawing-rules.md "Alarm"), drawn on MDI's
// 24-unit grid, ALARM_ICON_PX across.
const ALARM_ICON = {
  icon: "mdi:alarm",
  name: "Wake-up alarm",
  path:
    "M12,20A7,7 0 0,1 5,13A7,7 0 0,1 12,6A7,7 0 0,1 19,13A7,7 0 0,1 12,20" +
    "M12,4A9,9 0 0,0 3,13A9,9 0 0,0 12,22A9,9 0 0,0 21,13A9,9 0 0,0 12,4" +
    "M12.5,8H11V14L15.75,16.85L16.5,15.62L12.5,13.25V8M7.88,3.39L6.6,1.86" +
    "L2,5.71L3.29,7.24L7.88,3.39M22,5.72L17.4,1.86L16.11,3.39L20.71,7.25" +
    "L22,5.72Z",
};
const ALARM_ICON_PX = 14;
// An `input_datetime` state holding a time, as Home Assistant writes one:
// the time alone, or after a date (whose day the card ignores).
const ALARM_TIME = /^(?:\d{4}-\d{2}-\d{2} )?(\d{2}):(\d{2}):(\d{2})$/;
// A spring-forward gap ends at most this long before the instant the Date
// setters give for a time inside it (see alarmTimeOnDay).
const GAP_SEARCH_MS = 3 * 3600000;

// The day and night line (see skyLine): LINE_PX wide with round ends, on the
// circle LINE_INSET_PX in from the dial's edge. Gold by day and indigo by
// night, 4.2:1 apart; the indigo is 2.2:1 against the dial there. Without a
// usable dawn and dusk the two meet at sunrise and sunset, LINE_GAP_PX apart.
const LINE_PX = 5;
const LINE_INSET_PX = GUTTER_PX + 3;
const LINE_GAP_PX = 2;
const DAY_COLOR = "#f0b445";
const NIGHT_COLOR = "#3a4aa0";
// Each twilight is a gap in the line with a dim gold dot in its middle, where
// that leaves TWILIGHT_CLEAR_PX or more either side of the dot.
const TWILIGHT_COLOR = "#836630";
const TWILIGHT_DOT_PX = 3;
const TWILIGHT_CLEAR_PX = 2;

// The hand (see hand): HAND_PX wide with an edge as dark as the dial's own,
// from the ring around the center to a dot on the line's circle. The dot and
// its edge end where the gutter begins.
const HAND_PX = 2;
const HAND_EDGE_PX = 1;
const HAND_DOT_PX = 4.6;
const HAND_DOT_EDGE_PX = 0.7;

// The weather graphs (see weatherGraphs), inward of the line: from the circle
// GRAPH_INSET_PX in from the dial's edge the temperature reaches COLDEST_PX to
// WARMEST_PX outward, which leaves a dark px or more beside the line, and the
// chance of precipitation up to RAIN_PX inward.
const GRAPH_INSET_PX = GUTTER_PX + 12;
const COLDEST_PX = 1;
const WARMEST_PX = 5;
const RAIN_PX = 6;
// Between the middles of two hours a graph goes from one value to the other in
// this many steps.
const EASE_STEPS = 10;
// A part of the temperature graph runs this far on under the next one, so
// that no seam shows between the two.
const GRAPH_LAP_DEG = 0.2;
const HOUR_MS = 3600000;
// Temperature: the HSL hue falls linearly from COLD_HUE (blue) at COLD_C
// and below to 0 (red) at HOT_C and above, at TEMPERATURE_SATURATION, with
// the lightness that gives it the WCAG relative luminance that
// TEMPERATURE_LUMINANCE holds for some temperatures, linear between them.
// Yellow looks strong only when it is light, and red only when it is not. All
// of them are at least 3.8:1 against the dial.
const COLD_C = -10;
const HOT_C = 30;
const COLD_HUE = 240;
const TEMPERATURE_SATURATION = 0.72;
const TEMPERATURE_LUMINANCE = [
  [-10, 0.18],
  [3, 0.18],
  [10, 0.36],
  [20, 0.44],
  [30, 0.21],
];
// Its color changes over at most this many degrees Celsius between two stops of
// a gradient, or over 1 / GRAPH_MAX_STOPS of the change.
const GRAPH_STOP_C = 2;
const GRAPH_MAX_STOPS = 16;
// Precipitation: one blue, 6.1:1 against the dial and at least 1.5:1 against
// every temperature color up to 3 °C, the only ones of a hue like it.
const RAIN_COLOR = "#4b9fe0";

// The weather marks (see weatherMarks): every MARK_EVERY_HOURS hours from
// 00:00, a forecast hour that has not ended shows its condition's icon and
// its temperature together in the gutter, at the hour's start.
const MARK_EVERY_HOURS = 3;
// The condition icons: Material Design Icons by Pictogrammers (Apache License
// 2.0), the path data of mdiWeatherSunny, mdiWeatherNight,
// mdiWeatherPartlyCloudy, mdiWeatherCloudy, mdiWeatherFog, mdiWeatherRainy,
// mdiWeatherPouring, mdiWeatherLightning, mdiWeatherLightningRainy,
// mdiWeatherSnowy, mdiWeatherSnowyRainy, mdiWeatherHail, mdiWeatherWindy,
// mdiWeatherWindyVariant and mdiCloudQuestion copied unchanged out of the same
// @mdi/js 7.4.47 package (docs/drawing-rules.md "Weather"), by icon name. A
// condition shows the icon Home Assistant gives it (WEATHER_CONDITIONS); a
// missing or any other condition shows GENERIC_WEATHER_ICON. Each is drawn on
// MDI's 24-unit grid, WEATHER_ICON_PX across.
const WEATHER_ICONS = new Map([
  [
    "mdi:weather-sunny",
    "M12,7A5,5 0 0,1 17,12A5,5 0 0,1 12,17A5,5 0 0,1 7,12A5,5 0 0,1 12,7M12,9" +
    "A3,3 0 0,0 9,12A3,3 0 0,0 12,15A3,3 0 0,0 15,12A3,3 0 0,0 12,9M12,2L14.3" +
    "9,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 9.61,5.42L12,2M3.34,7L" +
    "7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 5.25,10 5.11,10.79L3.34,7M" +
    "3.36,17L5.12,13.23C5.26,14 5.53,14.78 5.95,15.5C6.37,16.24 6.91,16.86 7." +
    "5,17.37L3.36,17M20.65,7L18.88,10.79C18.74,10 18.47,9.23 18.05,8.5C17.63," +
    "7.78 17.1,7.15 16.5,6.64L20.65,7M20.64,17L16.5,17.36C17.09,16.85 17.62,1" +
    "6.22 18.04,15.5C18.46,14.77 18.73,14 18.87,13.21L20.64,17M12,22L9.59,18." +
    "56C10.33,18.83 11.14,19 12,19C12.82,19 13.63,18.83 14.37,18.56L12,22Z",
  ],
  [
    "mdi:weather-night",
    "M17.75,4.09L15.22,6.03L16.13,9.09L13.5,7.28L10.87,9.09L11.78,6.03L9.25,4" +
    ".09L12.44,4L13.5,1L14.56,4L17.75,4.09M21.25,11L19.61,12.25L20.2,14.23L18" +
    ".5,13.06L16.8,14.23L17.39,12.25L15.75,11L17.81,10.95L18.5,9L19.19,10.95L" +
    "21.25,11M18.97,15.95C19.8,15.87 20.69,17.05 20.16,17.8C19.84,18.25 19.5," +
    "18.67 19.08,19.07C15.17,23 8.84,23 4.94,19.07C1.03,15.17 1.03,8.83 4.94," +
    "4.93C5.34,4.53 5.76,4.17 6.21,3.85C6.96,3.32 8.14,4.21 8.06,5.04C7.79,7." +
    "9 8.75,10.87 10.95,13.06C13.14,15.26 16.1,16.22 18.97,15.95M17.33,17.97C" +
    "14.5,17.81 11.7,16.64 9.53,14.5C7.36,12.31 6.2,9.5 6.04,6.68C3.23,9.82 3" +
    ".34,14.64 6.35,17.66C9.37,20.67 14.19,20.78 17.33,17.97Z",
  ],
  [
    "mdi:weather-partly-cloudy",
    "M12.74,5.47C15.1,6.5 16.35,9.03 15.92,11.46C17.19,12.56 18,14.19 18,16V1" +
    "6.17C18.31,16.06 18.65,16 19,16A3,3 0 0,1 22,19A3,3 0 0,1 19,22H6A4,4 0 " +
    "0,1 2,18A4,4 0 0,1 6,14H6.27C5,12.45 4.6,10.24 5.5,8.26C6.72,5.5 9.97,4." +
    "24 12.74,5.47M11.93,7.3C10.16,6.5 8.09,7.31 7.31,9.07C6.85,10.09 6.93,11" +
    ".22 7.41,12.13C8.5,10.83 10.16,10 12,10C12.7,10 13.38,10.12 14,10.34C13." +
    "94,9.06 13.18,7.86 11.93,7.3M13.55,3.64C13,3.4 12.45,3.23 11.88,3.12L14." +
    "37,1.82L15.27,4.71C14.76,4.29 14.19,3.93 13.55,3.64M6.09,4.44C5.6,4.79 5" +
    ".17,5.19 4.8,5.63L4.91,2.82L7.87,3.5C7.25,3.71 6.65,4.03 6.09,4.44M18,9." +
    "71C17.91,9.12 17.78,8.55 17.59,8L19.97,9.5L17.92,11.73C18.03,11.08 18.05" +
    ",10.4 18,9.71M3.04,11.3C3.11,11.9 3.24,12.47 3.43,13L1.06,11.5L3.1,9.28C" +
    "3,9.93 2.97,10.61 3.04,11.3M19,18H16V16A4,4 0 0,0 12,12A4,4 0 0,0 8,16H6" +
    "A2,2 0 0,0 4,18A2,2 0 0,0 6,20H19A1,1 0 0,0 20,19A1,1 0 0,0 19,18Z",
  ],
  [
    "mdi:weather-cloudy",
    "M6,19A5,5 0 0,1 1,14A5,5 0 0,1 6,9C7,6.65 9.3,5 12,5C15.43,5 18.24,7.66 " +
    "18.5,11.03L19,11A4,4 0 0,1 23,15A4,4 0 0,1 19,19H6M19,13H17V12A5,5 0 0,0" +
    " 12,7C9.5,7 7.45,8.82 7.06,11.19C6.73,11.07 6.37,11 6,11A3,3 0 0,0 3,14A" +
    "3,3 0 0,0 6,17H19A2,2 0 0,0 21,15A2,2 0 0,0 19,13Z",
  ],
  [
    "mdi:weather-fog",
    "M3,15H13A1,1 0 0,1 14,16A1,1 0 0,1 13,17H3A1,1 0 0,1 2,16A1,1 0 0,1 3,15" +
    "M16,15H21A1,1 0 0,1 22,16A1,1 0 0,1 21,17H16A1,1 0 0,1 15,16A1,1 0 0,1 1" +
    "6,15M1,12A5,5 0 0,1 6,7C7,4.65 9.3,3 12,3C15.43,3 18.24,5.66 18.5,9.03L1" +
    "9,9C21.19,9 22.97,10.76 23,13H21A2,2 0 0,0 19,11H17V10A5,5 0 0,0 12,5C9." +
    "5,5 7.45,6.82 7.06,9.19C6.73,9.07 6.37,9 6,9A3,3 0 0,0 3,12C3,12.35 3.06" +
    ",12.69 3.17,13H1.1L1,12M3,19H5A1,1 0 0,1 6,20A1,1 0 0,1 5,21H3A1,1 0 0,1" +
    " 2,20A1,1 0 0,1 3,19M8,19H21A1,1 0 0,1 22,20A1,1 0 0,1 21,21H8A1,1 0 0,1" +
    " 7,20A1,1 0 0,1 8,19Z",
  ],
  [
    "mdi:weather-rainy",
    "M6,14.03A1,1 0 0,1 7,15.03C7,15.58 6.55,16.03 6,16.03C3.24,16.03 1,13.79" +
    " 1,11.03C1,8.27 3.24,6.03 6,6.03C7,3.68 9.3,2.03 12,2.03C15.43,2.03 18.2" +
    "4,4.69 18.5,8.06L19,8.03A4,4 0 0,1 23,12.03C23,14.23 21.21,16.03 19,16.0" +
    "3H18C17.45,16.03 17,15.58 17,15.03C17,14.47 17.45,14.03 18,14.03H19A2,2 " +
    "0 0,0 21,12.03A2,2 0 0,0 19,10.03H17V9.03C17,6.27 14.76,4.03 12,4.03C9.5" +
    ",4.03 7.45,5.84 7.06,8.21C6.73,8.09 6.37,8.03 6,8.03A3,3 0 0,0 3,11.03A3" +
    ",3 0 0,0 6,14.03M12,14.15C12.18,14.39 12.37,14.66 12.56,14.94C13,15.56 1" +
    "4,17.03 14,18C14,19.11 13.1,20 12,20A2,2 0 0,1 10,18C10,17.03 11,15.56 1" +
    "1.44,14.94C11.63,14.66 11.82,14.4 12,14.15M12,11.03L11.5,11.59C11.5,11.5" +
    "9 10.65,12.55 9.79,13.81C8.93,15.06 8,16.56 8,18A4,4 0 0,0 12,22A4,4 0 0" +
    ",0 16,18C16,16.56 15.07,15.06 14.21,13.81C13.35,12.55 12.5,11.59 12.5,11" +
    ".59",
  ],
  [
    "mdi:weather-pouring",
    "M9,12C9.53,12.14 9.85,12.69 9.71,13.22L8.41,18.05C8.27,18.59 7.72,18.9 7" +
    ".19,18.76C6.65,18.62 6.34,18.07 6.5,17.54L7.78,12.71C7.92,12.17 8.47,11." +
    "86 9,12M13,12C13.53,12.14 13.85,12.69 13.71,13.22L11.64,20.95C11.5,21.5 " +
    "10.95,21.8 10.41,21.66C9.88,21.5 9.56,20.97 9.7,20.43L11.78,12.71C11.92," +
    "12.17 12.47,11.86 13,12M17,12C17.53,12.14 17.85,12.69 17.71,13.22L16.41," +
    "18.05C16.27,18.59 15.72,18.9 15.19,18.76C14.65,18.62 14.34,18.07 14.5,17" +
    ".54L15.78,12.71C15.92,12.17 16.47,11.86 17,12M17,10V9A5,5 0 0,0 12,4C9.5" +
    ",4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,1" +
    "3.08 4.5,13.6V13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.43 4,15.6 3.5,1" +
    "5.32V15.33C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 " +
    "18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12C23,13.5 22.2,14.77 21,15.46V15" +
    ".46C20.5,15.73 19.91,15.57 19.63,15.09C19.36,14.61 19.5,14 20,13.72V13.7" +
    "3C20.6,13.39 21,12.74 21,12A2,2 0 0,0 19,10H17Z",
  ],
  [
    "mdi:weather-lightning",
    "M6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 " +
    "18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16H18A1,1 0 0,1 17,15A1,1 0 " +
    "0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7" +
    ".45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11A3,3 0 0,0 6,14H7A" +
    "1,1 0 0,1 8,15A1,1 0 0,1 7,16H6M12,11H15L13,15H15L11.25,22L12,17H9.5L12," +
    "11Z",
  ],
  [
    "mdi:weather-lightning-rainy",
    "M4.5,13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.44 4,15.6 3.5,15.33V15.3" +
    "3C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.6" +
    "6 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16A1,1 0 0,1 18,15A1,1 0 0" +
    ",1 19,14A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45," +
    "5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,13.08 4.5" +
    ",13.6V13.59M9.5,11H12.5L10.5,15H12.5L8.75,22L9.5,17H7L9.5,11M17.5,18.67C" +
    "17.5,19.96 16.5,21 15.25,21C14,21 13,19.96 13,18.67C13,17.12 15.25,14.5 " +
    "15.25,14.5C15.25,14.5 17.5,17.12 17.5,18.67Z",
  ],
  [
    "mdi:weather-snowy",
    "M6,14A1,1 0 0,1 7,15A1,1 0 0,1 6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 " +
    "9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 1" +
    "9,16H18A1,1 0 0,1 17,15A1,1 0 0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19," +
    "10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3," +
    "3 0 0,0 3,11A3,3 0 0,0 6,14M7.88,18.07L10.07,17.5L8.46,15.88C8.07,15.5 8" +
    ".07,14.86 8.46,14.46C8.85,14.07 9.5,14.07 9.88,14.46L11.5,16.07L12.07,13" +
    ".88C12.21,13.34 12.76,13.03 13.29,13.17C13.83,13.31 14.14,13.86 14,14.4L" +
    "13.41,16.59L15.6,16C16.14,15.86 16.69,16.17 16.83,16.71C16.97,17.24 16.6" +
    "6,17.79 16.12,17.93L13.93,18.5L15.54,20.12C15.93,20.5 15.93,21.15 15.54," +
    "21.54C15.15,21.93 14.5,21.93 14.12,21.54L12.5,19.93L11.93,22.12C11.79,22" +
    ".66 11.24,22.97 10.71,22.83C10.17,22.69 9.86,22.14 10,21.6L10.59,19.41L8" +
    ".4,20C7.86,20.14 7.31,19.83 7.17,19.29C7.03,18.76 7.34,18.21 7.88,18.07Z",
  ],
  [
    "mdi:weather-snowy-rainy",
    "M18.5,18.67C18.5,19.96 17.5,21 16.25,21C15,21 14,19.96 14,18.67C14,17.12" +
    " 16.25,14.5 16.25,14.5C16.25,14.5 18.5,17.12 18.5,18.67M4,17.36C3.86,16." +
    "82 4.18,16.25 4.73,16.11L7,15.5L5.33,13.86C4.93,13.46 4.93,12.81 5.33,12" +
    ".4C5.73,12 6.4,12 6.79,12.4L8.45,14.05L9.04,11.8C9.18,11.24 9.75,10.92 1" +
    "0.29,11.07C10.85,11.21 11.17,11.78 11,12.33L10.42,14.58L12.67,14C13.22,1" +
    "3.83 13.79,14.15 13.93,14.71C14.08,15.25 13.76,15.82 13.2,15.96L10.95,16" +
    ".55L12.6,18.21C13,18.6 13,19.27 12.6,19.67C12.2,20.07 11.54,20.07 11.15," +
    "19.67L9.5,18L8.89,20.27C8.75,20.83 8.18,21.14 7.64,21C7.08,20.86 6.77,20" +
    ".29 6.91,19.74L7.5,17.5L5.26,18.09C4.71,18.23 4.14,17.92 4,17.36M1,11A5," +
    "5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0," +
    "1 23,12A4,4 0 0,1 19,16A1,1 0 0,1 18,15A1,1 0 0,1 19,14A2,2 0 0,0 21,12A" +
    "2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 " +
    "6.37,8 6,8A3,3 0 0,0 3,11C3,11.85 3.35,12.61 3.91,13.16C4.27,13.55 4.26," +
    "14.16 3.88,14.54C3.5,14.93 2.85,14.93 2.47,14.54C1.56,13.63 1,12.38 1,11" +
    "Z",
  ],
  [
    "mdi:weather-hail",
    "M6,14A1,1 0 0,1 7,15A1,1 0 0,1 6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 " +
    "9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 1" +
    "9,16H18A1,1 0 0,1 17,15A1,1 0 0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19," +
    "10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3," +
    "3 0 0,0 3,11A3,3 0 0,0 6,14M10,18A2,2 0 0,1 12,20A2,2 0 0,1 10,22A2,2 0 " +
    "0,1 8,20A2,2 0 0,1 10,18M14.5,16A1.5,1.5 0 0,1 16,17.5A1.5,1.5 0 0,1 14." +
    "5,19A1.5,1.5 0 0,1 13,17.5A1.5,1.5 0 0,1 14.5,16M10.5,12A1.5,1.5 0 0,1 1" +
    "2,13.5A1.5,1.5 0 0,1 10.5,15A1.5,1.5 0 0,1 9,13.5A1.5,1.5 0 0,1 10.5,12Z",
  ],
  [
    "mdi:weather-windy",
    "M4,10A1,1 0 0,1 3,9A1,1 0 0,1 4,8H12A2,2 0 0,0 14,6A2,2 0 0,0 12,4C11.45" +
    ",4 10.95,4.22 10.59,4.59C10.2,5 9.56,5 9.17,4.59C8.78,4.2 8.78,3.56 9.17" +
    ",3.17C9.9,2.45 10.9,2 12,2A4,4 0 0,1 16,6A4,4 0 0,1 12,10H4M19,12A1,1 0 " +
    "0,0 20,11A1,1 0 0,0 19,10C18.72,10 18.47,10.11 18.29,10.29C17.9,10.68 17" +
    ".27,10.68 16.88,10.29C16.5,9.9 16.5,9.27 16.88,8.88C17.42,8.34 18.17,8 1" +
    "9,8A3,3 0 0,1 22,11A3,3 0 0,1 19,14H5A1,1 0 0,1 4,13A1,1 0 0,1 5,12H19M1" +
    "8,18H4A1,1 0 0,1 3,17A1,1 0 0,1 4,16H18A3,3 0 0,1 21,19A3,3 0 0,1 18,22C" +
    "17.17,22 16.42,21.66 15.88,21.12C15.5,20.73 15.5,20.1 15.88,19.71C16.27," +
    "19.32 16.9,19.32 17.29,19.71C17.47,19.89 17.72,20 18,20A1,1 0 0,0 19,19A" +
    "1,1 0 0,0 18,18Z",
  ],
  [
    "mdi:weather-windy-variant",
    "M6,6L6.69,6.06C7.32,3.72 9.46,2 12,2A5.5,5.5 0 0,1 17.5,7.5L17.42,8.45C1" +
    "7.88,8.16 18.42,8 19,8A3,3 0 0,1 22,11A3,3 0 0,1 19,14H6A4,4 0 0,1 2,10A" +
    "4,4 0 0,1 6,6M6,8A2,2 0 0,0 4,10A2,2 0 0,0 6,12H19A1,1 0 0,0 20,11A1,1 0" +
    " 0,0 19,10H15.5V7.5A3.5,3.5 0 0,0 12,4A3.5,3.5 0 0,0 8.5,7.5V8H6M18,18H4" +
    "A1,1 0 0,1 3,17A1,1 0 0,1 4,16H18A3,3 0 0,1 21,19A3,3 0 0,1 18,22C17.17," +
    "22 16.42,21.66 15.88,21.12C15.5,20.73 15.5,20.1 15.88,19.71C16.27,19.32 " +
    "16.9,19.32 17.29,19.71C17.47,19.89 17.72,20 18,20A1,1 0 0,0 19,19A1,1 0 " +
    "0,0 18,18Z",
  ],
  [
    "mdi:cloud-question",
    "M21.86 12.5C21.1 11.63 20.15 11.13 19 11C19 9.05 18.32 7.4 16.96 6.04C15" +
    ".6 4.68 13.95 4 12 4C10.42 4 9 4.47 7.75 5.43S5.67 7.62 5.25 9.15C4 9.43" +
    " 2.96 10.08 2.17 11.1S1 13.28 1 14.58C1 16.09 1.54 17.38 2.61 18.43C3.69" +
    " 19.5 5 20 6.5 20H18.5C19.75 20 20.81 19.56 21.69 18.69C22.56 17.81 23 1" +
    "6.75 23 15.5C23 14.35 22.62 13.35 21.86 12.5M13 17H11V15H13V17M14.8 11.8" +
    "2C14.5 12.21 14.13 12.5 13.67 12.75C13.41 12.91 13.24 13.07 13.15 13.26C" +
    "13.06 13.45 13 13.69 13 14H11C11 13.45 11.11 13.08 11.3 12.82C11.5 12.56" +
    " 11.85 12.25 12.37 11.91C12.63 11.75 12.84 11.56 13 11.32C13.15 11.09 13" +
    ".23 10.81 13.23 10.5C13.23 10.18 13.14 9.94 12.96 9.76C12.78 9.56 12.5 9" +
    ".47 12.2 9.47C11.93 9.47 11.71 9.55 11.5 9.7C11.35 9.85 11.25 10.08 11.2" +
    "5 10.39H9.28C9.23 9.64 9.5 9 10.06 8.59C10.6 8.2 11.31 8 12.2 8C13.14 8 " +
    "13.89 8.23 14.43 8.68S15.24 9.75 15.24 10.5C15.24 11 15.09 11.41 14.8 11" +
    ".82Z",
  ],
]);
// Each condition of a Home Assistant weather entity: its icon and the name
// a mark's read-out shows.
const WEATHER_CONDITIONS = new Map([
  ["sunny", { icon: "mdi:weather-sunny", name: "Sunny" }],
  ["clear-night", { icon: "mdi:weather-night", name: "Clear night" }],
  [
    "partlycloudy",
    { icon: "mdi:weather-partly-cloudy", name: "Partly cloudy" },
  ],
  ["cloudy", { icon: "mdi:weather-cloudy", name: "Cloudy" }],
  ["fog", { icon: "mdi:weather-fog", name: "Fog" }],
  ["rainy", { icon: "mdi:weather-rainy", name: "Rainy" }],
  ["pouring", { icon: "mdi:weather-pouring", name: "Pouring" }],
  ["lightning", { icon: "mdi:weather-lightning", name: "Lightning" }],
  [
    "lightning-rainy",
    { icon: "mdi:weather-lightning-rainy", name: "Lightning and rain" },
  ],
  ["snowy", { icon: "mdi:weather-snowy", name: "Snowy" }],
  ["snowy-rainy", { icon: "mdi:weather-snowy-rainy", name: "Snow and rain" }],
  ["hail", { icon: "mdi:weather-hail", name: "Hail" }],
  ["windy", { icon: "mdi:weather-windy", name: "Windy" }],
  [
    "windy-variant",
    { icon: "mdi:weather-windy-variant", name: "Windy and cloudy" },
  ],
]);
const GENERIC_WEATHER_ICON = "mdi:cloud-question";
const WEATHER_ICON_PX = 14;
// A mark's temperature follows its icon after MARK_GAP_PX, in text
// MARK_FONT_PX high, so the whole mark stays WEATHER_ICON_PX across the
// gutter. The minus sign is U+2212.
const MARK_GAP_PX = 1;
const MARK_FONT_PX = 11;
const MINUS = "−";

// The hourly forecast subscription (see followWeather). A subscription
// error is retried at most once WEATHER_RETRY_MS. A subscription that
// sends no message within FIRST_MESSAGE_MS of opening, or whose entity's
// `last_updated` moves more than LIVENESS_MS past the value recorded with
// its latest message, is dead; it is reopened for that at most once per
// LIVENESS_MS. That is three push intervals of an integration that
// writes its state about every minute and pushes a forecast about
// every 10 minutes.
const WEATHER_RETRY_MS = 60000;
const FIRST_MESSAGE_MS = 60000;
const LIVENESS_MS = 30 * 60000;
// home-assistant-js-websocket's ERR_CONNECTION_LOST: a request it rejects
// because the connection dropped.
const ERR_CONNECTION_LOST = 3;

// Timed events take these colors (see assignPalette): each `color` at the
// ring's outer edge, blending into the darker `inner` at its inner edge. White
// names reach 4.7:1 or more on both, and each `color` is at least 3:1 against
// the dial. Every pair is at least 37 degrees of hue apart, and none is within
// 40 degrees of the trips' orange-brown (--transit, hue 32). Six are enough: an
// event never has more than five neighbors that were colored before it (see
// assignPalette).
const EVENT_PALETTE = [
  { color: "#4f5fe8", inner: "#4451bb" }, // blue
  { color: "#9f42e9", inner: "#813abc" }, // violet
  { color: "#db2753", inner: "#b02549" }, // crimson
  { color: "#687b1e", inner: "#576620" }, // olive
  { color: "#208352", inner: "#206c48" }, // green
  { color: "#127f8f", inner: "#156977" }, // teal
];

// Overlapping events move into concentric rings, at most this many.
const RING_CAP = 4;

// The dial geometry, in CSS pixels, whatever the dial's size. The rings fill
// the band between the center (a disc with the day's ring around it, 90 px
// across together) and the numbers, whose middles lie on the circle
// NUMBER_INSET_PX in from the dial's edge.
const DIAL_MAX_PX = 380;
const NUMBER_INSET_PX = 51;
const NUMBER_CLEARANCE_PX = GUTTER_PX + 44;
const CENTER_PX = 45;
const DAY_RING_PX = 3;
const CENTER_CLEARANCE_PX = 50;
const RING_GAP_PX = 2;
// Wedges have corners of this radius, less on a small one (see wedgePath),
// and two that meet are WEDGE_GAP_PX apart, unless that would leave one
// narrower than WEDGE_KEEP_PX at its outer edge (see gapWedges).
const CORNER_PX = 8;
const WEDGE_GAP_PX = 2;
const WEDGE_KEEP_PX = 2;
// The dark edge of a wedge that lies on a trip (see cutout).
const CUTOUT_PX = 1;
// The white outline of an event in progress, inside its edge, or outside it
// on a wedge narrower than OUTLINE_ROOM_PX at its outer edge.
const OUTLINE_PX = 1.5;
const OUTLINE_ROOM_PX = 6;
// The sizes of an event's name (see nameLayout), the smallest first: the height
// of the text and of a line of it, and how far the lines keep from the wedge's
// inner and outer edge (`ends`) and from its sides.
const NAME_SIZES = [
  { px: 8, line: 9.5, ends: 2.5, sides: 1.5 },
  { px: 9, line: 10.5, ends: 2.5, sides: 1.5 },
  { px: 10, line: 12, ends: 4, sides: 2 },
  { px: 11, line: 13, ends: 4, sides: 2 },
  { px: 12, line: 14, ends: 4, sides: 2 },
];
// A level name has at most LEVEL_LINES lines, any other NAME_LINES. A cut name
// shows at least NAME_MIN_CHARS characters before its ellipsis.
const LEVEL_LINES = 3;
const NAME_LINES = 6;
const NAME_MIN_CHARS = 3;
const ELLIPSIS = "…";
// Places for a name are tried this far apart.
const NAME_STEP_PX = 0.5;
const NAME_STEP_DEG = 0.5;
// A title is cut to this many characters before it is laid out, more than any
// wedge has room for, so a long summary costs no more.
const NAME_MAX_CHARS = 1000;
// Just below a quarter turn, a name's angle is taken as the turn itself.
const TURN_SNAP_DEG = 0.02;
// Text is measured at this height (see textWidths).
const METER_PX = 12;
// The places where a word may be cut are measured this many at a time, and for
// this many words.
const CUT_STEP = 8;
// Where nothing is laid out (a card not in the page), a character is taken to
// be this many ems wide.
const TEXT_EM_ESTIMATE = 0.55;
// A wedge is at least this wide at its ring's inner edge, where the room
// beside it allows (see ringWedges).
const MIN_WEDGE_ARC_PX = 2;
// A zero-duration event is a radial bar this wide (down to the minimum
// beside a very short wedge), kept this far from the wedges beside it.
const PIN_HALF_WIDTH_PX = 2;
const PIN_MIN_HALF_WIDTH_PX = 0.75;
const PIN_CLEARANCE_PX = 1;
// A wedge too short to be cut along the bars beside it takes the part of
// its band beyond this share of the band's width, and those bars shrink
// into the part within it (see splitBand).
const SPLIT_SHARE = 2 / 3;
// The light edge of bars and arrowheads, half of it outside their color.
const MARK_EDGE_PX = 1.5;
// The "+N" mark of an overflow stretch is a disc of at most this radius.
const MARK_RADIUS_PX = 9;

function compareText(a, b) {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

// Start, then end, then summary, then the calendar's position in `entities`.
function chronologically(a, b) {
  return (
    a.start - b.start ||
    a.end - b.end ||
    compareText(a.summary, b.summary) ||
    a.calendarIndex - b.calendarIndex
  );
}

const isZeroDuration = (event) => event.start.getTime() === event.end.getTime();

// Each starts strictly before the other ends: back-to-back events, and a
// zero-duration event at another event's start or end, do not overlap.
function overlaps(a, b) {
  return a.start < b.end && b.start < a.end;
}

// Puts each timed event (in chronological order) into the outermost ring
// holding no event it overlaps. An event with no free ring is overflow
// (`ring` null): it renders no wedge, only a "+N" mark.
function placeInRings(timed) {
  const rings = Array.from({ length: RING_CAP }, () => []);
  for (const event of timed) {
    const ring = rings.findIndex(
      (held) => !held.some((other) => overlaps(event, other))
    );
    event.ring = ring === -1 ? null : ring;
    if (ring !== -1) rings[ring].push(event);
  }
}

// Overflow events whose intervals touch or overlap form one stretch.
function overflowStretches(timed) {
  const overflow = timed
    .filter((event) => event.ring === null)
    .sort((a, b) => a.start - b.start || a.end - b.end);
  const stretches = [];
  for (const event of overflow) {
    const last = stretches[stretches.length - 1];
    if (last && event.start <= last.end) {
      last.events.push(event);
      if (event.end > last.end) last.end = event.end;
    } else {
      stretches.push({ start: event.start, end: event.end, events: [event] });
    }
  }
  return stretches;
}

// Gives each wedge (in chronological order) a palette index that differs
// from every neighbor colored before it: the previous wedge in time, the
// previous wedge in its ring, and the wedges it overlaps. When the first
// event starts at or before the dial's midnight, a wedge reaching the next
// midnight also avoids the first event's index, since the two meet at the
// top of the dial. At most five indexes are ever avoided: with three earlier
// wedges overlapping, the previous wedge in time is one of them or is the
// previous wedge in the event's ring, so six fills always leave one free.
function assignPalette(wedges, dayStart, dayEnd) {
  const wrapsToFirst = wedges.length > 0 && wedges[0].start <= dayStart;
  const lastInRing = new Map();
  for (const [i, event] of wedges.entries()) {
    const previous = i > 0 ? wedges[i - 1].paletteIndex : -1;
    const avoid = new Set([previous]);
    if (lastInRing.has(event.ring)) {
      avoid.add(lastInRing.get(event.ring).paletteIndex);
    }
    for (const other of wedges.slice(0, i)) {
      if (overlaps(event, other)) avoid.add(other.paletteIndex);
    }
    if (wrapsToFirst && i > 0 && event.end >= dayEnd) {
      avoid.add(wedges[0].paletteIndex);
    }
    let index = (previous + 1) % EVENT_PALETTE.length;
    while (avoid.has(index)) index = (index + 1) % EVENT_PALETTE.length;
    event.paletteIndex = index;
    lastInRing.set(event.ring, event);
  }
}

// A calendar answer's events; throws on any answer not shaped as Home
// Assistant's `calendar.get_events` response.
function eventsOfAnswer(answer) {
  const response = answer && answer.response;
  if (!response || typeof response !== "object") {
    throw new Error("the answer has no response");
  }
  const events = [];
  for (const entry of Object.values(response)) {
    if (!entry || !Array.isArray(entry.events)) {
      throw new Error("the response has no event list");
    }
    for (const event of entry.events) events.push(parseEvent(event));
  }
  return events;
}

// A bound of an all-day event: Home Assistant gives a bare date.
const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

// An event bound: a bare date is that day's local midnight (the Date
// constructor would read it as UTC midnight), anything else an instant.
function parseBound(text) {
  const m = DATE_ONLY.exec(text);
  if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return new Date(text);
}

function parseEvent(event) {
  if (!event || typeof event.summary !== "string") {
    throw new Error("an event has no summary");
  }
  if (typeof event.start !== "string" || typeof event.end !== "string") {
    throw new Error("an event has no valid start and end");
  }
  const start = parseBound(event.start);
  const end = parseBound(event.end);
  if (isNaN(start) || isNaN(end) || end < start) {
    throw new Error("an event has no valid start and end");
  }
  // Date-only bounds mark an all-day event, even on a 23-hour day.
  const allDay = DATE_ONLY.test(event.start) && DATE_ONLY.test(event.end);
  return { summary: event.summary, start, end, allDay };
}

// An all-day event shows as a badge, not a wedge. The rule reads the
// event's whole interval, also for an event carried over midnight.
const isAllDay = (event) =>
  event.allDay || event.end - event.start >= ALL_DAY_MS;

// Whether an event shares part of the day `dayStart` up to `dayEnd`: a
// stretch of positive length, or for a zero-duration event its instant.
// An event ending at `dayStart` does not.
function touchesDay(event, dayStart, dayEnd) {
  if (isZeroDuration(event)) {
    return event.start >= dayStart && event.start < dayEnd;
  }
  return event.start < dayEnd && event.end > dayStart;
}

// The local midnight starting the day of `date`, and the next one.
function dayStartOf(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function nextDayStart(dayStart) {
  return new Date(
    dayStart.getFullYear(),
    dayStart.getMonth(),
    dayStart.getDate() + 1
  );
}

// A timestamp as Home Assistant writes one: an ISO 8601 date and time
// with seconds optional, a fraction optional and the offset required.
const ISO_INSTANT =
  /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/;

// The instant (milliseconds) `value` names, or null when `value` is not
// such a timestamp. The Date parser alone would take "Sunday 5" as a date
// in 2001 and roll February 30 over into March.
function parseInstant(value) {
  if (typeof value !== "string") return null;
  const m = ISO_INSTANT.exec(value);
  if (!m) return null;
  // Without seconds, `second` is NaN, which no bound refuses.
  const [year, month, day, hour, minute, second] = m.slice(1, 7).map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day ||
    hour > 23 ||
    minute > 59 ||
    second > 59
  ) {
    return null;
  }
  const instant = new Date(value).getTime();
  return isNaN(instant) ? null : instant;
}

// The time on the dial day (`dayStart` up to `dayEnd`) of a sun event
// that `value` (a `sun.sun` `next_rising`, `next_setting`, `next_dawn` or
// `next_dusk`) names, or null when `value` is not a valid timestamp (see
// parseInstant). Home Assistant gives the next occurrence, which is
// tomorrow's once today's has passed, so the instant moves back (or
// forward) by whole steps of 24 hours of absolute time. Across a
// daylight-saving change that keeps the sun's real time, where the same
// wall-clock time would be an hour off. On a 23-hour day, an instant that
// lands in no hour of it gives null.
function sunTimeOnDay(value, dayStart, dayEnd) {
  const instant = parseInstant(value);
  if (instant === null) return null;
  const steps = Math.floor((instant - dayStart.getTime()) / DAY_MS);
  const onDay = new Date(instant - steps * DAY_MS);
  return onDay < dayEnd ? onDay : null;
}

// The wake-up alarm on the dial day that starts at `dayStart`, from the
// `input_datetime` state `value` (see ALARM_TIME): its `hours` and
// `minutes`, and `at`, the instant its time of day falls on that day,
// whatever day the alarm is meant for. Null when `value` names no valid
// time. A time that does not exist on the day (a spring-forward gap) falls
// on the first instant after the gap: the Date setters move such a time on
// by the gap's length, so the instant is found where the clock's offset
// changed.
function alarmTimeOnDay(value, dayStart) {
  const match = typeof value === "string" ? ALARM_TIME.exec(value) : null;
  if (!match) return null;
  const [hours, minutes, seconds] = match.slice(1).map(Number);
  if (hours > 23 || minutes > 59 || seconds > 59) return null;
  const at = new Date(dayStart);
  at.setHours(hours, minutes, seconds, 0);
  const shown =
    at.getHours() === hours &&
    at.getMinutes() === minutes &&
    at.getSeconds() === seconds;
  if (!shown) {
    const offset = at.getTimezoneOffset();
    let [before, after] = [at.getTime() - GAP_SEARCH_MS, at.getTime()];
    while (after - before > 1) {
      const mid = Math.floor((before + after) / 2);
      if (new Date(mid).getTimezoneOffset() === offset) after = mid;
      else before = mid;
    }
    at.setTime(after);
  }
  return { at, hours, minutes };
}

// ---------------------------------------------------------------------------
// Weather: the forecast hours and the graphs' widths and colors
// ---------------------------------------------------------------------------

// A forecast value as a finite number, else null: only finite numbers
// reach a style the card builds.
const finiteOf = (value) =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

// The dial day's forecast hours (`dayStart` up to `dayEnd`) of `forecast`,
// the latest message's list: each entry whose `datetime` (see
// parseInstant) starts an hour on the dial day that has not ended (it ends
// at or after `now`), in order of start, with its temperature in °C
// (converted from °F when `fahrenheit`) and that temperature as a whole
// degree (see wholeDegrees), and its chance of precipitation clamped to
// 0-100 %, each null when missing or not a number (a °F reading too large
// to convert counts as one), and its condition, null when missing or not
// text.
function forecastHours(forecast, dayStart, dayEnd, now, fahrenheit) {
  if (!Array.isArray(forecast)) return [];
  const hours = [];
  for (const entry of forecast) {
    if (!entry || typeof entry !== "object") continue;
    const start = parseInstant(entry.datetime);
    if (start === null || start < dayStart || start >= dayEnd) continue;
    if (start + HOUR_MS < now) continue;
    const reading = finiteOf(entry.temperature);
    const chance = finiteOf(entry.precipitation_probability);
    const celsius = finiteOf(
      reading === null || !fahrenheit ? reading : ((reading - 32) * 5) / 9
    );
    hours.push({
      start,
      temperature: celsius,
      whole: celsius === null ? null : wholeDegrees(reading, fahrenheit),
      chance: chance === null ? null : Math.min(100, Math.max(0, chance)),
      condition: typeof entry.condition === "string" ? entry.condition : null,
    });
  }
  return hours.sort((a, b) => a.start - b.start);
}

// sRGB channels (0-255) of an HSL color: hue in degrees, saturation and
// lightness 0-1.
function hslChannels(hue, saturation, lightness) {
  const chroma = (1 - Math.abs(2 * lightness - 1)) * saturation;
  const sector = (hue % 360) / 60;
  const x = chroma * (1 - Math.abs((sector % 2) - 1));
  const [r, g, b] = [
    [chroma, x, 0],
    [x, chroma, 0],
    [0, chroma, x],
    [0, x, chroma],
    [x, 0, chroma],
    [chroma, 0, x],
  ][Math.floor(sector)];
  const m = lightness - chroma / 2;
  return [r, g, b].map((v) => (v + m) * 255);
}

// WCAG relative luminance of sRGB channels (0-255).
function luminance(channels) {
  const [r, g, b] = channels.map((v) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const hexColor = (channels) =>
  "#" +
  channels
    .map((v) =>
      Math.round(Math.min(255, Math.max(0, v)))
        .toString(16)
        .padStart(2, "0")
    )
    .join("");

// The relative luminance of the temperature graph's color for `celsius`
// (within COLD_C to HOT_C; see TEMPERATURE_LUMINANCE).
function temperatureLuminance(celsius) {
  const k = TEMPERATURE_LUMINANCE.findIndex(([at]) => celsius <= at);
  if (k <= 0) return TEMPERATURE_LUMINANCE[0][1];
  const [[c0, l0], [c1, l1]] = TEMPERATURE_LUMINANCE.slice(k - 1, k + 1);
  return l0 + ((l1 - l0) * (celsius - c0)) / (c1 - c0);
}

// The temperature graph's color for `celsius` (see COLD_C): the
// lightness is found by bisection, since luminance rises with it.
function temperatureColor(celsius) {
  const shown = Math.min(HOT_C, Math.max(COLD_C, celsius));
  const hue = COLD_HUE * (1 - (shown - COLD_C) / (HOT_C - COLD_C));
  const target = temperatureLuminance(shown);
  let [low, high] = [0, 1];
  for (let k = 0; k < 24; k++) {
    const mid = (low + high) / 2;
    const lum = luminance(hslChannels(hue, TEMPERATURE_SATURATION, mid));
    if (lum < target) low = mid;
    else high = mid;
  }
  return hexColor(hslChannels(hue, TEMPERATURE_SATURATION, (low + high) / 2));
}

// The dial arcs of `hours` (in order of start, see forecastHours), each hour
// with its `a0` to `a1`: the wall-clock hour from its start, or less when the
// next one starts sooner. When two start at the same time (a fall-back day's
// repeated hour), only the later one shows.
function hourArcs(hours) {
  const shown = [
    ...new Map(hours.map((hour) => [angleOf(new Date(hour.start)), hour])),
  ];
  return shown.map(([a0, hour], k) => {
    const next = k + 1 < shown.length ? shown[k + 1][0] : 360;
    return { ...hour, a0, a1: Math.min(a0 + 15, next) };
  });
}

// One graph of `arcs` (see hourArcs) as parts { from, to, v0, v1 }, in order:
// between its two angles a part goes over from the value `v0` to `v1`. Each
// hour has its value at its middle. Between two middles the graph eases from
// one to the other (see eased); before the first middle of an unbroken run and
// after its last one it stays level. A missing value or hour breaks it.
function graphParts(arcs, valueOf) {
  const parts = [];
  let last = null;
  for (const arc of arcs) {
    const value = valueOf(arc);
    if (value === null) {
      last = null;
      continue;
    }
    const middle = (arc.a0 + arc.a1) / 2;
    if (last && Math.abs(last.a1 - arc.a0) < 1e-6) {
      const end = parts.pop();
      parts.push({ from: end.from, to: middle, v0: end.v1, v1: value });
    } else {
      parts.push({ from: arc.a0, to: middle, v0: value, v1: value });
    }
    parts.push({ from: middle, to: arc.a1, v0: value, v1: value });
    last = arc;
  }
  return parts;
}

// The value of a graph's `part` at `share` of its way: smoothstep, so level at
// both ends and never beyond either value.
const eased = ({ v0, v1 }, share) =>
  v0 + (v1 - v0) * share * share * (3 - 2 * share);

// The area between the circle of radius `base` and the graph that touching
// `parts` draw `reachOf(value)` px outward of it.
function graphPath(center, base, parts, reachOf) {
  const radius = (value) => base + reachOf(value);
  const first = parts[0];
  const last = parts[parts.length - 1];
  const edge = parts.map((part) => {
    if (part.v0 === part.v1) {
      return arcTo(center, radius(part.v0), part.from, part.to);
    }
    return Array.from({ length: EASE_STEPS }, (_, k) => {
      const share = (k + 1) / EASE_STEPS;
      const at = part.from + (part.to - part.from) * share;
      return `L ${point(center, radius(eased(part, share)), at)}`;
    }).join(" ");
  });
  return [
    `M ${point(center, base, first.from)}`,
    `L ${point(center, radius(first.v0), first.from)}`,
    ...edge,
    `L ${point(center, base, last.to)}`,
    arcTo(center, base, last.to, first.from),
    "Z",
  ].join(" ");
}

// The gradient, across the dial from the part's one end to the other, that
// gives every angle of the temperature graph's `part` its own temperature's
// color.
function temperatureGradient(center, base, part, id) {
  const [x1, y1] = polar(center, base, part.from);
  const [x2, y2] = polar(center, base, part.to);
  const count = Math.min(
    GRAPH_MAX_STOPS,
    Math.ceil(Math.abs(part.v1 - part.v0) / GRAPH_STOP_C)
  );
  const half = (part.to - part.from) / 2;
  const stops = Array.from({ length: count + 1 }, (_, k) => {
    const share = k / count;
    const along =
      Math.sin(toRadians((2 * share - 1) * half)) / Math.sin(toRadians(half));
    return svg`<stop
      offset=${((1 + along) / 2).toFixed(4)}
      stop-color=${temperatureColor(eased(part, share))}
    ></stop>`;
  });
  return svg`<linearGradient
    id=${id}
    gradientUnits="userSpaceOnUse"
    x1=${fixed(x1)}
    y1=${fixed(y1)}
    x2=${fixed(x2)}
    y2=${fixed(y2)}
  >${stops}</linearGradient>`;
}

// The temperature graph of `arcs`, outward from the circle of radius `base`:
// COLDEST_PX at the lowest temperature shown to WARMEST_PX at the highest, and
// WARMEST_PX when they are equal.
function temperatureGraph(center, base, arcs) {
  const parts = graphParts(arcs, (arc) => arc.temperature);
  const low = Math.min(...parts.map((part) => part.v0));
  const high = Math.max(...parts.map((part) => part.v0));
  const reachOf = (celsius) =>
    high === low
      ? WARMEST_PX
      : COLDEST_PX +
        ((WARMEST_PX - COLDEST_PX) * (celsius - low)) / (high - low);
  return parts.map((part, k) => {
    const level = part.v0 === part.v1;
    const id = `temperature-${k}`;
    const next = parts[k + 1];
    const [at, value] = [part.to, part.v1];
    const lap =
      next && next.from === at
        ? [{ from: at, to: at + GRAPH_LAP_DEG, v0: value, v1: value }]
        : [];
    return svg`${
      level ? "" : temperatureGradient(center, base, part, id)
    }<path
      d=${graphPath(center, base, [part, ...lap], reachOf)}
      fill=${level ? temperatureColor(part.v0) : `url(#${id})`}
    ></path>`;
  });
}

// The precipitation graph of `arcs`, inward from the circle of radius `base`:
// RAIN_PX at 100 %. A chance of 0 % draws nothing.
function rainGraph(center, base, arcs) {
  const runs = [];
  for (const part of graphParts(arcs, (arc) => arc.chance)) {
    if (part.v0 === 0 && part.v1 === 0) continue;
    const run = runs[runs.length - 1];
    if (run && run[run.length - 1].to === part.from) run.push(part);
    else runs.push([part]);
  }
  return runs.map(
    (run) => svg`<path
      d=${graphPath(center, base, run, (chance) => (-RAIN_PX * chance) / 100)}
      fill=${RAIN_COLOR}
    ></path>`
  );
}

// Whether a rejected subscribe failed because the connection dropped:
// home-assistant-js-websocket rejects with ERR_CONNECTION_LOST bare, or as
// a result message's error.
function connectionLost(error) {
  if (error === ERR_CONNECTION_LOST) return true;
  if (!error || typeof error !== "object") return false;
  return (
    error.code === ERR_CONNECTION_LOST ||
    Boolean(error.error && error.error.code === ERR_CONNECTION_LOST)
  );
}

// Calls a subscription's unsubscribe function, ignoring any failure (one
// that has already failed may fail to close).
function closeQuietly(unsubscribe) {
  if (typeof unsubscribe !== "function") return;
  try {
    Promise.resolve(unsubscribe()).catch(() => {});
  } catch {
    // Already closed or failed: nothing to do.
  }
}

// ---------------------------------------------------------------------------
// Dial geometry: angles in degrees clockwise from the top (00:00), radii in
// pixels from the dial's center.
// ---------------------------------------------------------------------------

function angleOf(date) {
  return (
    (date.getHours() + date.getMinutes() / 60 + date.getSeconds() / 3600) * 15
  );
}

const toRadians = (degrees) => (degrees * Math.PI) / 180;
const toDegrees = (radians) => (radians * 180) / Math.PI;
const asinDegrees = (ratio) => toDegrees(Math.asin(Math.min(1, ratio)));
const fixed = (n) => n.toFixed(2);

function polar(center, radius, degrees) {
  const a = toRadians(degrees);
  return [center + radius * Math.sin(a), center - radius * Math.cos(a)];
}

function point(center, radius, degrees) {
  const [x, y] = polar(center, radius, degrees);
  return `${fixed(x)} ${fixed(y)}`;
}

// The arc of radius `r` between the angles `a0` and `a1`, either way round and
// a full turn at most, going on from the path's current point: two half arcs,
// so that a full turn works too.
function arcTo(center, r, a0, a1) {
  const half = `A ${fixed(r)} ${fixed(r)} 0 0 ${a1 > a0 ? 1 : 0}`;
  const middle = point(center, r, (a0 + a1) / 2);
  return `${half} ${middle} ${half} ${point(center, r, a1)}`;
}

// The arc of arcTo as a path of its own, for a stroke.
const arcPath = (center, r, a0, a1) =>
  `M ${point(center, r, a0)} ${arcTo(center, r, a0, a1)}`;

// The ring bands, outermost first: `count` rings of equal width between the
// center display and the numbers.
function ringBands(size, count) {
  const outer = size / 2 - NUMBER_CLEARANCE_PX;
  const inner = Math.min(CENTER_CLEARANCE_PX, outer - 4 * count);
  const width = (outer - inner - RING_GAP_PX * (count - 1)) / count;
  return Array.from({ length: count }, (_, k) => {
    const rb = outer - k * (width + RING_GAP_PX);
    return { inner: rb - width, outer: rb };
  });
}

// How far a zero-duration bar and its clearance reach from the bar's
// center line, in degrees at radius r, for a bar `half` wide either side.
function pinReach(pin, r, half = pin.half) {
  return asinDegrees((half + PIN_CLEARANCE_PX) / r);
}

// A wedge's start and end angles at radius r: its own angles, cut back
// along the zero-duration bars beside it (each `halfOf(pin)` wide either
// side, by default its own width).
function edgesAt(shape, r, halfOf = (pin) => pin.half) {
  let [start, end] = [shape.a0, shape.a1];
  for (const { pin, at } of shape.before) {
    start = Math.max(start, at + pinReach(pin, r, halfOf(pin)));
  }
  for (const { pin, at } of shape.after) {
    end = Math.min(end, at - pinReach(pin, r, halfOf(pin)));
  }
  return [start, end];
}

// A wedge's width in pixels along the band's outer edge, between its cuts.
function outerArcPx(shape, band, halfOf) {
  const [start, end] = edgesAt(shape, band.outer, halfOf);
  return toRadians(end - start) * band.outer;
}

// The zero-duration bars of one ring (`entries` in chronological order,
// each with its angle `a0`). Bars that would touch (at one instant, or
// minutes apart) split the ring's band between them, the earliest
// innermost, each still at its own time. Each bar's `group` lists the
// bars sharing its band, itself included (see splitBand).
function ringPins(entries, band) {
  const pins = entries.map((entry, order) => ({
    kind: "pin",
    event: entry.event,
    order,
    at: entry.a0,
    half: PIN_HALF_WIDTH_PX,
    inner: band.inner,
    outer: band.outer,
  }));
  const touching = asinDegrees(
    (2 * PIN_HALF_WIDTH_PX + RING_GAP_PX) / band.inner
  );
  const groups = [];
  const byAngle = [...pins].sort((a, b) => a.at - b.at || a.order - b.order);
  for (const pin of byAngle) {
    const last = groups[groups.length - 1];
    if (last && pin.at - last[last.length - 1].at < touching) last.push(pin);
    else groups.push([pin]);
  }
  if (groups.length > 1) {
    const last = groups[groups.length - 1];
    if (groups[0][0].at + 360 - last[last.length - 1].at < touching) {
      groups[0] = [...groups.pop(), ...groups[0]];
    }
  }
  for (const group of groups) {
    for (const pin of group) pin.group = group;
    if (group.length < 2) continue;
    group.sort((a, b) => a.order - b.order);
    const length =
      (band.outer - band.inner - RING_GAP_PX * (group.length - 1)) /
      group.length;
    for (const [k, pin] of group.entries()) {
      pin.inner = band.inner + k * (length + RING_GAP_PX);
      pin.outer = pin.inner + length;
    }
  }
  return pins;
}

// The wedges of one ring (`entries` with their angles `a0` to `a1`) beside
// that ring's bars (`pins`). A wedge narrower than MIN_WEDGE_ARC_PX at the
// band's inner edge widens into free room only: ahead first, then back,
// never onto a ring-mate or a bar. A bar at a wedge's start or end cuts the
// wedge's edge along the bar, PIN_CLEARANCE_PX clear of it (`before` and
// `after`). Where that leaves the wedge narrower than MIN_WEDGE_ARC_PX at
// the outer edge, the bars beside it narrow, down to
// PIN_MIN_HALF_WIDTH_PX. A wedge still too short for that is not cut:
// it keeps its own angles in the outer part of the band (beyond its
// `inner` radius), and the bars beside it shrink into the inner part (see
// splitBand), so the two never share any area.
function ringWedges(entries, pins, band) {
  const wedges = entries.map((entry) => ({
    kind: "wedge",
    event: entry.event,
    a0: entry.a0,
    a1: entry.a1,
    inner: band.inner,
    before: [],
    after: [],
  }));
  const bars = pins.flatMap((pin) =>
    [-360, 0, 360].map((turn) => ({ pin, at: pin.at + turn }))
  );
  const footprint = (pin) => pinReach(pin, band.inner);
  const minimum = toDegrees(MIN_WEDGE_ARC_PX / band.inner);
  const byAngle = [...wedges].sort((a, b) => a.a0 - b.a0 || a.a1 - b.a1);
  for (const wedge of byAngle) {
    const need = minimum - (wedge.a1 - wedge.a0);
    if (need <= 0) continue;
    let ahead = 360 - wedge.a1;
    let behind = wedge.a0;
    for (const other of byAngle) {
      if (other === wedge) continue;
      if (other.a0 >= wedge.a1) ahead = Math.min(ahead, other.a0 - wedge.a1);
      if (other.a1 <= wedge.a0) behind = Math.min(behind, wedge.a0 - other.a1);
    }
    for (const { pin, at } of bars) {
      const reach = footprint(pin);
      if (at >= wedge.a1) ahead = Math.min(ahead, at - reach - wedge.a1);
      if (at <= wedge.a0) behind = Math.min(behind, wedge.a0 - at - reach);
    }
    const forward = Math.min(need, Math.max(0, ahead));
    wedge.a1 += forward;
    wedge.a0 -= Math.min(need - forward, Math.max(0, behind));
  }
  for (const wedge of wedges) {
    for (const bar of bars) {
      const reach = footprint(bar.pin);
      if (bar.at <= wedge.a0 && wedge.a0 - bar.at < reach) {
        wedge.before.push(bar);
      }
      if (bar.at >= wedge.a1 && bar.at - wedge.a1 < reach) {
        wedge.after.push(bar);
      }
    }
  }
  const cut = (wedge) => wedge.before.length > 0 || wedge.after.length > 0;
  const narrowest = () => PIN_MIN_HALF_WIDTH_PX;
  const split = new Set(
    wedges.filter(
      (wedge) =>
        cut(wedge) &&
        outerArcPx(wedge, band, narrowest) < MIN_WEDGE_ARC_PX
    )
  );
  for (const wedge of wedges) {
    if (!cut(wedge) || split.has(wedge)) continue;
    const sides =
      Number(wedge.before.length > 0) + Number(wedge.after.length > 0);
    const short = MIN_WEDGE_ARC_PX - outerArcPx(wedge, band);
    if (short <= 0) continue;
    for (const { pin } of [...wedge.before, ...wedge.after]) {
      pin.half = Math.max(
        PIN_MIN_HALF_WIDTH_PX,
        Math.min(pin.half, PIN_HALF_WIDTH_PX - short / sides)
      );
    }
  }
  // Narrowing shares a bar between the wedges on both its sides, so one of
  // them can still come out short.
  for (const wedge of wedges) {
    if (cut(wedge) && outerArcPx(wedge, band) <= 0) split.add(wedge);
  }
  splitBand([...split], band);
  return wedges;
}

// Gives each wedge of `split` the outer part of `band` beyond
// SPLIT_SHARE of its width, uncut, and shrinks the bars beside those
// wedges, each toward the band's inner edge, into the part below it with
// RING_GAP_PX to spare. Every bar of a bar's `group` shrinks with it, even
// one beyond the wedge's reach, so bars that split the band between them
// keep their order and stay apart.
function splitBand(split, band) {
  if (split.length === 0) return;
  const width = band.outer - band.inner;
  const edge = band.inner + width * SPLIT_SHARE;
  const scale = (edge - RING_GAP_PX / 2 - band.inner) / width;
  const shrunk = new Set();
  for (const wedge of split) {
    const beside = [...wedge.before, ...wedge.after];
    for (const pin of beside.flatMap((bar) => bar.pin.group)) {
      if (shrunk.has(pin)) continue;
      shrunk.add(pin);
      pin.inner = band.inner + (pin.inner - band.inner) * scale;
      pin.outer = band.inner + (pin.outer - band.inner) * scale;
    }
    wedge.inner = edge + RING_GAP_PX / 2;
    wedge.before = [];
    wedge.after = [];
  }
}

// Each event's shape, ring by ring, from its angles on the dial
// (`entries`: { event, a0, a1 }): a bar (`kind` "pin") for a zero-duration
// event, a wedge (`kind` "wedge") for any other. No two shapes of a ring
// share any area.
function ringShapes(entries, bands) {
  const shapes = new Map();
  for (const [ring, band] of bands.entries()) {
    const inRing = entries.filter((entry) => entry.event.ring === ring);
    const pins = ringPins(
      inRing.filter((entry) => isZeroDuration(entry.event)),
      band
    );
    const wedges = ringWedges(
      inRing.filter((entry) => !isZeroDuration(entry.event)),
      pins,
      band
    );
    for (const shape of [...pins, ...wedges]) shapes.set(shape.event, shape);
  }
  return shapes;
}

// The part of `band` a wedge `shape` takes: all of it, or its outer part
// when the wedge was too short to cut (see splitBand).
function wedgeBand(band, shape) {
  return { inner: shape.inner, outer: band.outer };
}

// The angles a zero-duration bar spans at its inner end, where it is widest.
function pinSpan(pin) {
  const reach = asinDegrees(pin.half / pin.inner);
  return { a0: pin.at - reach, a1: pin.at + reach };
}

// Gives each wedge of `items` ({ shape, band, ring }, `ring` null for a trip)
// its `gaps`: the px its start and its end draw back from their radials,
// toward WEDGE_GAP_PX between two wedges that meet, in one ring (across 00:00
// too) or a trip and an event. Each gives half of what is missing between the
// two at the event's inner edge, but keeps WEDGE_KEEP_PX at its own outer
// edge, or all of its width when it has less.
function gapWedges(items) {
  const gapOf = (item, side) => {
    let least = WEDGE_GAP_PX;
    for (const other of items) {
      if (other === item) continue;
      const pair = [item, other].filter(({ ring }) => ring !== null);
      if (pair.length === 0) continue;
      if (pair.length === 2 && item.ring !== other.ring) continue;
      const apart =
        side === "a0"
          ? item.shape.a0 - other.shape.a1
          : other.shape.a0 - item.shape.a1;
      // Sides at one angle, however they were rounded, are 0 px apart.
      const degrees = (((apart + 1e-6) % 360) + 360) % 360;
      least = Math.min(least, toRadians(degrees) * pair[0].band.inner);
    }
    return (WEDGE_GAP_PX - least) / 2;
  };
  for (const item of items) {
    const { shape, band } = item;
    const gaps = [gapOf(item, "a0"), gapOf(item, "a1")];
    const spare = Math.max(0, outerArcPx(shape, band) - WEDGE_KEEP_PX);
    const share = Math.min(1, spare / Math.max(gaps[0] + gaps[1], 1e-9));
    shape.gaps = gaps.map((gap) => gap * share);
  }
}

// Whether a wedge, less its gaps, is too narrow at its outer edge for an
// outline inside its edge (see OUTLINE_ROOM_PX).
const isThin = (shape, band) =>
  outerArcPx(shape, band) - shape.gaps[0] - shape.gaps[1] < OUTLINE_ROOM_PX;

// The id of the gradient that fills an event's wedge (see ringFills).
const eventFillId = ({ ring, paletteIndex }) =>
  `event-${ring}-${paletteIndex}`;

// The two sides of a wedge `shape` for wedgePath, `inset` px further in than
// it is drawn. A side is the lines that bound it, each { at, offset }: the line
// parallel to the radial at `at`, `offset` px toward the wedge from it. There
// is one for the wedge's own angle, less its gap, and one for each bar that
// cuts the side. The end's angles are mirrored, so that both sides are read
// alike: clockwise into the wedge.
function wedgeSides(shape, inset) {
  const cut = (sign) => ({ pin, at }) => ({
    at: sign * at,
    offset: pin.half + PIN_CLEARANCE_PX + inset,
  });
  const [start, end] = shape.gaps;
  return [
    [{ at: shape.a0, offset: start + inset }, ...shape.before.map(cut(1))],
    [{ at: -shape.a1, offset: end + inset }, ...shape.after.map(cut(-1))],
  ];
}

// Where a wedge's `side` lies at radius `r`, `inside` px into the wedge: the
// innermost of its lines there, as { line, at }.
function sideAt(side, r, inside = 0) {
  let found = null;
  for (const line of side) {
    const at = line.at + asinDegrees((line.offset + inside) / r);
    if (!found || at > found.at) found = { line, at };
  }
  return found;
}

// The points [radius, degrees] at which `side` turns from one of its lines to
// another between radii `low` and `high`, from the center out.
function sideTurns(side, low, high) {
  const turns = [];
  for (const [k, a] of side.entries()) {
    for (const b of side.slice(k + 1)) {
      const sin = Math.sin(toRadians(a.at - b.at));
      if (Math.abs(sin) < 1e-9) continue;
      const cos = Math.cos(toRadians(a.at - b.at));
      const r = Math.hypot((b.offset - a.offset * cos) / sin, a.offset);
      const { at } = sideAt(side, r);
      const onBoth = [a, b].every(
        (line) => Math.abs(sideAt([line], r).at - at) < 1e-6
      );
      if (onBoth && r > low && r < high) turns.push([r, at]);
    }
  }
  return turns.sort((a, b) => a[0] - b[0]);
}

// The largest value up to `most` for which `fits`, which holds from 0 up to
// some value, still holds.
function largest(most, fits) {
  if (fits(most)) return most;
  let [low, high] = [0, most];
  for (let step = 0; step < 24; step++) {
    const middle = (low + high) / 2;
    if (fits(middle)) low = middle;
    else high = middle;
  }
  return low;
}

// The round corners of a wedge `shape` in its part of the ring (see wedgeBand),
// `inset` px inside the wedge as it is drawn (outside it when negative): its
// two sides (see wedgeSides) and, for the corners at its outer and at its inner
// edge, how far from the dial's center the middle of the arc lies and the
// arc's radius: CORNER_PX, less where the wedge has no room for that. Where the
// sides meet, the wedge starts further out than its inner edge.
function wedgeCorners({ inner, outer }, shape, inset) {
  const sides = wedgeSides(shape, inset);
  const top = outer - inset;
  const open = (r, inside = 0) => {
    const [start, end] = sides.map((side) => sideAt(side, r, inside).at);
    return start < -end;
  };
  const low = top - largest(top - inner - inset, (depth) => open(top - depth));
  const most = Math.max(0, Math.min(CORNER_PX - inset, (top - low) / 2));
  const outerCorner = largest(most, (c) => open(top - c, c));
  const innerCorner = largest(most, (c) => open(low + c, c));
  return {
    sides,
    corners: [
      [top - outerCorner, outerCorner],
      [low + innerCorner, innerCorner],
    ],
  };
}

// The outline of a wedge `shape` in its part of the ring, `inset` px inside the
// wedge as it is drawn: an annular sector with round corners (see
// wedgeCorners).
function wedgePath(center, band, shape, inset = 0) {
  const { sides, corners } = wedgeCorners(band, shape, inset);
  const [[outerCircle, outerCorner], [innerCircle, innerCorner]] = corners;
  const [top, low] = [outerCircle + outerCorner, innerCircle - innerCorner];
  // The corner of radius `c` around a point `r` px from the center at each
  // side: where it leaves the round edge and where it reaches the side.
  const corner = (side, r, c) => {
    const { line, at } = sideAt(side, r, c);
    const along = Math.max(0, r ** 2 - (line.offset + c) ** 2);
    // Never 0, where the side has no angle: a tiny dial's rings reach its center.
    const s = Math.max(0.01, Math.sqrt(along + line.offset ** 2));
    return { edge: at, side: [s, sideAt([line], s).at] };
  };
  const [startOut, endOut] = sides.map((side) =>
    corner(side, outerCircle, outerCorner)
  );
  const [startIn, endIn] = sides.map((side) =>
    corner(side, innerCircle, innerCorner)
  );
  const at = ([r, degrees], sign = 1) => point(center, r, sign * degrees);
  const round = (c, to) =>
    c < 0.01 ? `L ${to}` : `A ${fixed(c)} ${fixed(c)} 0 0 1 ${to}`;
  const turns = (side, from, to) => sideTurns(side, from.side[0], to.side[0]);
  return [
    `M ${at([top, startOut.edge])}`,
    arcTo(center, top, startOut.edge, -endOut.edge),
    round(outerCorner, at(endOut.side, -1)),
    ...turns(sides[1], endIn, endOut)
      .reverse()
      .map((turn) => `L ${at(turn, -1)}`),
    `L ${at(endIn.side, -1)}`,
    round(innerCorner, at([low, endIn.edge], -1)),
    arcTo(center, low, -endIn.edge, startIn.edge),
    round(innerCorner, at(startIn.side)),
    ...turns(sides[0], startIn, startOut).map((turn) => `L ${at(turn)}`),
    `L ${at(startOut.side)}`,
    round(outerCorner, at([top, startOut.edge])),
    "Z",
  ].join(" ");
}

// The corners of a zero-duration bar, centered on its angle across its part
// of the band, about a dial center at (center, center).
function pinCorners(center, pin) {
  const a = toRadians(pin.at);
  const [tx, ty] = [Math.cos(a), Math.sin(a)];
  const [xi, yi] = polar(center, pin.inner, pin.at);
  const [xo, yo] = polar(center, pin.outer, pin.at);
  const corner = (x, y, side) => [
    x + side * pin.half * tx,
    y + side * pin.half * ty,
  ];
  return [
    corner(xi, yi, -1),
    corner(xo, yo, -1),
    corner(xo, yo, 1),
    corner(xi, yi, 1),
  ];
}

// A zero-duration bar (see pinCorners).
function pinPath(center, pin) {
  const [first, ...rest] = pinCorners(center, pin).map(
    ([x, y]) => `${fixed(x)} ${fixed(y)}`
  );
  return `M ${first} ${rest.map((p) => `L ${p}`).join(" ")} Z`;
}

// Half the width of the continuation arrowhead in `band`.
function arrowHalf(band) {
  return Math.max(1, Math.min(6, (band.outer - band.inner) / 2 - 2.5));
}

// The corners of an arrowhead pointing clockwise, ending just before angle
// `end`, as [radius, degrees] pairs.
function continuationCorners(band, start, end) {
  const mid = (band.inner + band.outer) / 2;
  const half = arrowHalf(band);
  const arcPx = toRadians(end - start) * mid;
  const gap = Math.min(2, arcPx / 4);
  const length = Math.max(1, Math.min(8, arcPx - gap - 2));
  const tip = end - toDegrees(gap / mid);
  const base = end - toDegrees((gap + length) / mid);
  return [
    [mid - half, base],
    [mid, tip],
    [mid + half, base],
  ];
}

// The arrowhead of continuationCorners.
function continuationPath(center, band, start, end) {
  const [first, ...rest] = continuationCorners(band, start, end).map(
    ([r, degrees]) => point(center, r, degrees)
  );
  return `M ${first} ${rest.map((p) => `L ${p}`).join(" ")} Z`;
}

// The radius of a "+N" mark's disc in `band`.
function markRadius(band) {
  const room = (band.outer - band.inner) / 2 - 1;
  return Math.max(2, Math.min(MARK_RADIUS_PX, room));
}

// The angles at which the "+N" marks sit in `band`: each at its stretch's
// middle angle (`angles`), except that marks whose discs would come within
// 2 px of each other move apart along the ring, evenly around the middle
// of their run (across 00:00 too).
function spreadMarks(angles, band) {
  const count = angles.length;
  if (count < 2) return [...angles];
  const apart =
    2 * asinDegrees((markRadius(band) + 1) / ((band.inner + band.outer) / 2));
  const order = angles.map((_, i) => i).sort((i, j) => angles[i] - angles[j]);
  const out = new Array(count);
  const evenly = () => {
    order.forEach((i, k) => {
      out[i] = (angles[order[0]] + (360 * k) / count) % 360;
    });
    return out;
  };
  if (count * apart >= 360) return evenly();
  // Open the circle at the widest gap between marks.
  let open = 0;
  let widest = -Infinity;
  for (let k = 0; k < count; k++) {
    const gap =
      k === 0
        ? angles[order[0]] + 360 - angles[order[count - 1]]
        : angles[order[k]] - angles[order[k - 1]];
    if (gap > widest) [widest, open] = [gap, k];
  }
  const line = order.map((_, k) => order[(open + k) % count]);
  const runs = [];
  const first = (run) => run.sum / run.size - ((run.size - 1) * apart) / 2;
  for (const [k, i] of line.entries()) {
    runs.push({ size: 1, sum: angles[i] + (open + k >= count ? 360 : 0) });
    while (runs.length > 1) {
      const [a, b] = runs.slice(-2);
      if (first(a) + a.size * apart <= first(b)) break;
      runs.splice(-2, 2, { size: a.size + b.size, sum: a.sum + b.sum });
    }
  }
  const placed = runs.flatMap((run) =>
    Array.from({ length: run.size }, (_, j) => first(run) + j * apart)
  );
  if (placed[count - 1] - placed[0] > 360 - apart) return evenly();
  line.forEach((i, k) => {
    out[i] = ((placed[k] % 360) + 360) % 360;
  });
  return out;
}

// ---------------------------------------------------------------------------
// Names: the lines of text in the events' wedges (docs/drawing-rules.md
// "Names"). Geometry is about the dial's center, x right and y down. A line of
// text turned by `turn` degrees runs along u = (cos turn, sin turn), and
// v = (-sin turn, cos turn) points down across it. Widths of text are in ems.
// ---------------------------------------------------------------------------

let graphemeSegmenter;

// The characters (graphemes) of `text`.
function graphemes(text) {
  if (graphemeSegmenter === undefined) {
    graphemeSegmenter =
      typeof Intl !== "undefined" && Intl.Segmenter
        ? new Intl.Segmenter(undefined, { granularity: "grapheme" })
        : null;
  }
  if (!graphemeSegmenter) return Array.from(text);
  return Array.from(graphemeSegmenter.segment(text), (part) => part.segment);
}

// A summary's title: its runs of whitespace collapsed to one space, and
// trimmed, and cut to NAME_MAX_CHARS characters.
function titleText(summary) {
  const title = String(summary).replace(/\s+/g, " ").trim();
  return graphemes(title).slice(0, NAME_MAX_CHARS).join("").trimEnd();
}

// A title (see titleText) to break into lines: its characters, where each of
// its words starts and ends among them, and widths. `measure(texts)` gives the
// width of each text on a line of its own. So words are measured whole and a cut
// one with its ellipsis, each as it shows: a letter at the end of a text may have
// another form than before the next letter (Arabic).
// - `places[i]`: the width of all that stands before word i.
// - `span(i, j)`: the width of words i to j - 1.
// - `cut(i, k)`: the width of the first k characters of word i and an ellipsis.
function titleWords(text, measure) {
  const chars = graphemes(text);
  const [starts, ends] = [[0], []];
  chars.forEach((ch, k) => {
    if (ch !== " ") return;
    ends.push(k);
    starts.push(k + 1);
  });
  ends.push(chars.length);
  const word = (i, k) => chars.slice(starts[i], starts[i] + k).join("");
  // For each word, the widths that cut() gives, as far as they are measured.
  const cuts = starts.map(() => []);
  // What cut() needs next for word i and the words near it, as [word, k].
  const nextCuts = (i) => {
    const near = [...starts.keys()].slice(i - (i % CUT_STEP)).slice(0, CUT_STEP);
    return near.flatMap((j) => {
      const known = cuts[j].length;
      const count = Math.min(CUT_STEP, ends[j] - starts[j] - known);
      return Array.from({ length: count }, (_, n) => [j, known + n + 1]);
    });
  };
  const cutText = ([i, k]) => word(i, k) + ELLIPSIS;
  const keep = (next, widths) =>
    next.forEach(([i], n) => cuts[i].push(widths[n]));
  // Each call of `measure` makes the page lay out, so one gives all that most
  // titles need.
  const next = nextCuts(0);
  const [space, ...widths] = measure([
    " ",
    ...starts.map((from, i) => word(i, ends[i] - from)),
    ...next.map(cutText),
  ]);
  keep(next, widths.splice(starts.length));
  const cut = (i, k) => {
    while (cuts[i].length < k) {
      const more = nextCuts(i);
      keep(more, measure(more.map(cutText)));
    }
    return cuts[i][k - 1];
  };
  const places = [0];
  widths.forEach((width, i) => places.push(places[i] + width + space));
  const span = (i, j) => places[j] - places[i] - space;
  return { chars, starts, ends, places, span, cut };
}

// Words `i` to `j` - 1 of `title` as text.
const wordsText = ({ chars, starts, ends }, i, j) =>
  chars.slice(starts[i], ends[j - 1]).join("");

// The number of the word after the last one that a line `room` wide holds, from
// word `i` on: `i` itself when it holds none.
function fitWords({ starts, span }, i, room) {
  let j = i;
  while (j < starts.length && span(i, j + 1) <= room) j++;
  return j;
}

// How many characters of word `i` show with an ellipsis in `room`: the most, as
// one more can take less room, where it changes the form of the last. The whole
// word counts, unless the title ends with it.
function fitCut({ starts, ends, cut }, i, room) {
  const most = ends[i] - starts[i] - (i === starts.length - 1 ? 1 : 0);
  let fits = 0;
  // Past CUT_STEP that do not fit, no more are tried.
  for (let k = 1; k <= most && k - fits <= CUT_STEP; k++) {
    if (cut(i, k) <= room) fits = k;
  }
  return fits;
}

// How many of the title's characters show once a last line `room` wide holds
// what fits from word `i` on: all of them, else those before an ellipsis, a
// space before it not counted. 0 when the line holds nothing.
function fitLast(title, i, room) {
  const { chars, starts, places, span } = title;
  if (span(i, starts.length) <= room) return chars.length;
  for (let j = fitWords(title, i, room); j >= i; j--) {
    const count = fitCut(title, j, room - (places[j] - places[i]));
    if (count > 0) return starts[j] + count;
  }
  return 0;
}

// The most of `title` that exactly rooms.length lines show, line k at most
// rooms[k] wide: every line but the last holds whole words, and only the last
// may cut one. The word each line starts with (`first`) and how many of the
// title's characters show (`count`), or null when a line stays empty.
function fillLines(title, rooms) {
  const last = rooms.length - 1;
  const first = [0];
  // The last word that line k may start with, so that each line after it
  // gets a word.
  const latest = rooms.map((_, k) => title.starts.length - 1 - last + k);
  if (latest[0] < 0) return null;
  let k = 0;
  // Each line takes all the words it can. When the next one then has no room
  // for a word, it starts a word earlier: `latest` only ever shrinks, so this
  // ends.
  while (k >= 0) {
    const i = first[k];
    if (k === last) {
      const count = fitLast(title, i, rooms[k]);
      if (count > 0) return { first, count };
    } else {
      const next = Math.min(fitWords(title, i, rooms[k]), latest[k + 1]);
      if (next > i) {
        first[++k] = next;
        continue;
      }
    }
    latest[k] = i - 1;
    first.length = k--;
  }
  return null;
}

// The texts of the lines that fillLines found.
function linesText(title, { first, count }) {
  const { chars, starts } = title;
  const last = first.length - 1;
  const rest = chars.slice(starts[first[last]], count).join("");
  return first.map((i, k) =>
    k < last
      ? wordsText(title, i, first[k + 1])
      : rest + (count < chars.length ? ELLIPSIS : "")
  );
}

// The ways to break the whole title into `count` lines at most `room` wide:
// each line's text and width, the ways with the narrowest lines first.
function titleBreaks(title, count, room) {
  const { starts, span } = title;
  const words = starts.length;
  const found = [];
  const add = (i, lines) => {
    const left = count - lines.length;
    for (let j = left > 1 ? i + 1 : words; j <= words - left + 1; j++) {
      const width = span(i, j);
      if (width > room) return;
      const next = [...lines, { text: wordsText(title, i, j), width }];
      if (left > 1) add(j, next);
      else found.push(next);
    }
  };
  add(0, []);
  const widest = (lines) => Math.max(...lines.map(({ width }) => width));
  return found.sort((a, b) => widest(a) - widest(b));
}

// The offsets of the middles of `count` lines `pitch` apart about their
// common middle, in reading order.
const lineOffsets = (count, pitch) =>
  Array.from({ length: count }, (_, k) => (k - (count - 1) / 2) * pitch);

// What lines of text keep out of: a convex region of the points (x, y) with
// x * nx + y * ny < d for each of its `planes`, with its corners.
function block(planes) {
  const corners = [];
  for (const [k, a] of planes.entries()) {
    for (const b of planes.slice(k + 1)) {
      const cross = a.nx * b.ny - a.ny * b.nx;
      if (Math.abs(cross) < 1e-9) continue;
      const x = (a.d * b.ny - b.d * a.ny) / cross;
      const y = (a.nx * b.d - b.nx * a.d) / cross;
      if (planes.every((p) => p.nx * x + p.ny * y <= p.d + 1e-6)) {
        corners.push([x, y]);
      }
    }
  }
  return { planes, corners };
}

// The block of a convex shape with corners `points`, `edge` px larger all
// round, with its middle: the angle it lies at, its place, and how far the
// shape reaches from it.
function shapeBlock(points, edge) {
  const [mx, my] = [0, 1].map(
    (axis) => points.reduce((sum, p) => sum + p[axis], 0) / points.length
  );
  const planes = points.map(([x, y], k) => {
    const [x1, y1] = points[(k + 1) % points.length];
    const length = Math.hypot(x1 - x, y1 - y);
    const out = (y1 - y) * (x - mx) + (x - x1) * (y - my) > 0 ? 1 : -1;
    const nx = (out * (y1 - y)) / length;
    const ny = (out * (x - x1)) / length;
    return { nx, ny, d: nx * x + ny * y + edge };
  });
  const { corners } = block(planes);
  return {
    planes,
    corners,
    at: pointDegrees([mx, my]),
    middle: [mx, my],
    reach: Math.max(...corners.map(([x, y]) => Math.hypot(x - mx, y - my))),
  };
}

// The blocks at the round corners of a wedge `shape` in `band`, seen `inset` px
// inside it (see wedgeCorners): each lies beyond the straight line that touches
// the middle of the corner's arc.
function cornerBlocks(band, shape, inset) {
  const { sides, corners } = wedgeCorners(band, shape, inset);
  return corners.flatMap(([r, c], end) =>
    sides.map((side, k) => {
      const way = k === 0 ? 1 : -1;
      const { line, at } = sideAt(side, r, c);
      const [x, y] = polar(0, r, way * at);
      // Out of the corner: as far along the radius as away from the side.
      const [rx, ry] = polar(0, end === 0 ? 1 : -1, way * at);
      const a = toRadians(way * line.at);
      const [ox, oy] = [rx - way * Math.cos(a), ry - way * Math.sin(a)];
      const scale = c / Math.hypot(ox, oy);
      const [nx, ny] = [ox * scale, oy * scale];
      const points = [
        [1, 0.5],
        [2, 0.5],
        [2, -0.5],
        [1, -0.5],
      ].map(([out, across]) => [
        x + out * nx - across * ny,
        y + out * ny + across * nx,
      ]);
      return shapeBlock(points, 0);
    })
  );
}

// The block of the "+N" mark at angle `at` in `band`, as overflowMark draws
// it: a polygon around its disc.
function markBlock(at, band) {
  const [x, y] = polar(0, (band.inner + band.outer) / 2, at);
  const sides = 16;
  const reach = (markRadius(band) + 0.5) / Math.cos(Math.PI / sides);
  const points = Array.from({ length: sides }, (_, k) => {
    const [dx, dy] = polar(0, reach, (360 * k) / sides);
    return [x + dx, y + dy];
  });
  return shapeBlock(points, 0);
}

// The blocks beside a wedge `shape`, one for each line of its two `sides`
// (see wedgeSides): from the line back to the middle of what the wedge leaves
// of the turn. So together they hold everything beside the wedge, also when it
// takes more than half the dial.
function sideBlocks(shape, sides) {
  const half = (360 - (shape.a1 - shape.a0)) / 2;
  // The points before (`way` 1) or after (-1) the ray at angle `at`, and up
  // to `d` px beyond it.
  const beside = (at, way, d) => {
    const a = toRadians(at);
    return { nx: way * Math.cos(a), ny: way * Math.sin(a), d };
  };
  return sides.flatMap((lines, k) => {
    const way = k === 0 ? 1 : -1;
    return lines.map((line) => {
      const at = way * line.at;
      return block([
        beside(at, way, line.offset),
        beside(at - way * half, -way, 1),
        // Not on the far side of the dial's center.
        beside(at - (way * half) / 2 + 90, 1, 10),
      ]);
    });
  });
}

// Where a wedge `shape` has room for a name of one of NAME_SIZES: between two
// radii and two sides, inside its round `corners` (see cornerBlocks) and clear
// of `blocks`. The white outline, `edge` px, counts as the wedge's edge.
function nameArea(size, band, shape, corners, blocks, edge) {
  const sides = wedgeSides(shape, size.sides + edge);
  // The angles between which the wedge is free at radius `r`.
  const from = (r) => sideAt(sides[0], r).at;
  const to = (r) => -sideAt(sides[1], r).at;
  const inner = band.inner + size.ends + edge;
  const outer = band.outer - size.ends - edge;
  const mid = (band.inner + band.outer) / 2;
  return {
    size,
    shape,
    inner,
    outer,
    mid,
    middle: (from(mid) + to(mid)) / 2,
    from,
    to,
    blocks,
    around: [...corners, ...blocks],
    beside: [...sideBlocks(shape, sides), ...corners, ...blocks],
  };
}

// The angles at which a slanted or curved name is tried in `area`: the
// wedge's middle, then those NAME_STEP_DEG apart on either side of it.
function nameAngles({ middle, shape }) {
  const angles = [middle];
  for (let k = 1; k * NAME_STEP_DEG < 360; k++) {
    for (const at of [middle - k * NAME_STEP_DEG, middle + k * NAME_STEP_DEG]) {
      if (at > shape.a0 && at < shape.a1) angles.push(at);
    }
  }
  return angles;
}

// `stretches` ([from, to] each) without what lies between `low` and `high`.
function without(stretches, low, high) {
  const left = [];
  for (const [from, to] of stretches) {
    if (Math.min(low, to) > from) left.push([from, Math.min(low, to)]);
    if (Math.max(high, from) < to) left.push([Math.max(high, from), to]);
  }
  return left;
}

// The longest stretch centered on `at` that lies within one of `stretches`.
function roomAround(stretches, at) {
  for (const [from, to] of stretches) {
    if (from < at && at < to) return 2 * Math.min(at - from, to - at);
  }
  return 0;
}

// The part of a line of text along (ux, uy), its box between `top` and `bottom`
// across it, that the block `one` takes, or null.
function blockSpan(one, ux, uy, top, bottom) {
  const { planes, corners, middle, reach } = one;
  if (middle) {
    const across = middle[1] * ux - middle[0] * uy;
    if (across + reach < top || across - reach > bottom) return null;
  }
  let [from, to] = [Infinity, -Infinity];
  for (const across of [top, bottom]) {
    let [low, high] = [-1e6, 1e6];
    for (const { nx, ny, d } of planes) {
      const slope = nx * ux + ny * uy;
      const rest = d - (ny * ux - nx * uy) * across;
      if (Math.abs(slope) < 1e-9) {
        if (rest <= 0) high = -1e6;
      } else if (slope > 0) high = Math.min(high, rest / slope);
      else low = Math.max(low, rest / slope);
    }
    if (low < high) [from, to] = [Math.min(from, low), Math.max(to, high)];
  }
  for (const [x, y] of corners) {
    const across = y * ux - x * uy;
    if (across <= top || across >= bottom) continue;
    const along = x * ux + y * uy;
    [from, to] = [Math.min(from, along), Math.max(to, along)];
  }
  return from < to ? [from, to] : null;
}

// Where a straight line of text has room in `area`: the stretches along it,
// when it is turned by `turn` degrees and its middle runs `across` px down
// from the dial's center.
function lineStretches(area, turn, across) {
  const { inner, outer, beside, size } = area;
  const [top, bottom] = [across - size.line / 2, across + size.line / 2];
  const far = Math.max(-top, bottom);
  if (far >= outer) return [];
  const reach = Math.sqrt(outer * outer - far * far);
  let free = [[-reach, reach]];
  const near = Math.max(0, top, -bottom);
  if (near < inner) {
    const hole = Math.sqrt(inner * inner - near * near);
    free = without(free, -hole, hole);
  }
  const a = toRadians(turn);
  const [ux, uy] = [Math.cos(a), Math.sin(a)];
  for (const one of beside) {
    const span = blockSpan(one, ux, uy, top, bottom);
    if (span) free = without(free, ...span);
  }
  return free;
}

// The angles that a block takes between the radii `low` and `high`, or null.
function blockTurn({ planes, corners, at }, low, high) {
  let [from, to] = [Infinity, -Infinity];
  const add = (x, y) => {
    const off = signedDegrees(pointDegrees([x, y]), at);
    [from, to] = [Math.min(from, off), Math.max(to, off)];
  };
  for (const [x, y] of corners) {
    const r = Math.hypot(x, y);
    if (r > low && r < high) add(x, y);
  }
  for (const r of [low, high]) {
    for (const { nx, ny, d } of planes) {
      if (Math.abs(d) >= r) continue;
      const along = Math.sqrt(r * r - d * d);
      for (const s of [-along, along]) {
        const [x, y] = [nx * d - ny * s, ny * d + nx * s];
        if (planes.every((p) => p.nx * x + p.ny * y <= p.d + 1e-6)) add(x, y);
      }
    }
  }
  return from < to ? [at + from, at + to] : null;
}

// Where a line of text on the circle of radius `r` has room in `area`: the
// stretches of angles.
function circleStretches(area, r) {
  const { inner, outer, from, to, around, size } = area;
  const [low, high] = [r - size.line / 2, r + size.line / 2];
  if (low < inner || high > outer) return [];
  let free = from(low) < to(low) ? [[from(low), to(low)]] : [];
  for (const one of around) {
    const span = blockTurn(one, low, high);
    if (span) free = without(free, ...span);
  }
  return free;
}

// The place nearest to `x` for the common middle of lines `widths` wide, each
// in one of its `stretches`, or null.
function commonMiddle(stretches, widths, x) {
  let places = [[-Infinity, Infinity]];
  for (const [k, width] of widths.entries()) {
    places = places.flatMap(([from, to]) =>
      stretches[k]
        .map(([low, high]) => [
          Math.max(from, low + width / 2),
          Math.min(to, high - width / 2),
        ])
        .filter(([low, high]) => low <= high)
    );
  }
  let nearest = null;
  for (const [from, to] of places) {
    const near = Math.max(from, Math.min(to, x));
    if (nearest === null || Math.abs(near - x) < Math.abs(nearest - x)) {
      nearest = near;
    }
  }
  return nearest;
}

// The whole title on level lines in `area`: on the fewest lines, up to
// LEVEL_LINES, as near to the wedge's middle as they fit, NAME_STEP_PX by
// NAME_STEP_PX down the dial; or null. Each line is { text, width, x, y }
// with its middle, in px.
function levelName(area, title) {
  const { size, shape, inner, outer } = area;
  const [mx, my] = polar(0, area.mid, area.middle);
  // How far the wedge reaches: to its corners, or to the dial's top, right,
  // bottom or left when it lies across it.
  const turns = [90, 180, 270].filter((at) => at > shape.a0 && at < shape.a1);
  const corners = [shape.a0, ...turns, shape.a1].flatMap((at) => [
    polar(0, inner, at),
    polar(0, outer, at),
  ]);
  const [xs, ys] = [0, 1].map((axis) => corners.map((p) => p[axis]));
  const wide = Math.max(...xs) - Math.min(...xs);
  const reach = Math.max(my - Math.min(...ys), Math.max(...ys) - my);
  // The lines' middles lie on a grid of a quarter of a pixel, so lines that
  // are tried at several heights share their stretches.
  const known = new Map();
  const stretchesAt = (quarter) => {
    if (!known.has(quarter)) {
      known.set(quarter, lineStretches(area, 0, my + quarter / 4));
    }
    return known.get(quarter);
  };
  const most = Math.min(LEVEL_LINES, title.starts.length);
  for (let count = 1; count <= most; count++) {
    const breaks = titleBreaks(title, count, wide / size.px);
    if (breaks.length === 0) continue;
    const offsets = lineOffsets(count, size.line);
    let best = null;
    for (let k = 0; k * NAME_STEP_PX <= (best ? best.off : reach); k++) {
      for (const down of k ? [-k * NAME_STEP_PX, k * NAME_STEP_PX] : [0]) {
        const free = offsets.map((y) => stretchesAt(4 * (down + y)));
        if (free.some((stretches) => stretches.length === 0)) continue;
        for (const lines of breaks) {
          const widths = lines.map(({ width }) => width * size.px);
          const x = commonMiddle(free, widths, mx);
          if (x === null) continue;
          const off = Math.hypot(x - mx, down);
          if (!best || off < best.off) best = { off, lines, x, y: my + down };
        }
      }
    }
    if (!best) continue;
    return {
      size,
      turn: 0,
      lines: best.lines.map(({ text, width }, k) => ({
        text,
        width: width * size.px,
        x: best.x,
        y: best.y + offsets[k],
      })),
    };
  }
  return null;
}

// Whether `found` shows more of the title than `best`, or as much on fewer
// lines.
const showsMore = (found, best) =>
  !best ||
  found.count > best.count ||
  (found.count === best.count && found.first.length < best.first.length);

// The title on lines along the radius in `area`, centered on the ring's middle:
// the most of it, `least` characters or more, on the fewest lines, at the angle
// nearest to the wedge's middle; or null. Lines run from the center out on the
// right half of the dial and toward it on the left half, so none is upside
// down. They are those of levelName, turned by `turn` degrees.
function slantedName(area, title, least) {
  const { size, mid } = area;
  const whole = title.chars.length;
  const offsets = Array.from({ length: NAME_LINES }, (_, k) =>
    lineOffsets(k + 1, size.line)
  );
  let best = null;
  for (const angle of nameAngles(area)) {
    const at = snapTurn(angle) % 360;
    const [turn, x] = at < 180 ? [at - 90, mid] : [at + 90, -mid];
    const known = new Map();
    const roomAt = (y) => {
      if (!known.has(y)) {
        known.set(y, roomAround(lineStretches(area, turn, y), x) / size.px);
      }
      return known.get(y);
    };
    const most =
      best && best.count === whole
        ? best.first.length - 1
        : Math.min(NAME_LINES, title.starts.length);
    for (let count = 1; count <= most; count++) {
      const rooms = offsets[count - 1].map(roomAt);
      // More lines would lie over the same place.
      if (rooms.some((room) => room === 0)) break;
      const found = fillLines(title, rooms);
      if (!found || found.count < least || !showsMore(found, best)) continue;
      best = { ...found, turn, x };
      if (found.count === whole) break;
    }
    if (best && best.count === whole && best.first.length === 1) break;
  }
  if (!best) return null;
  const { count, first, turn, x } = best;
  return {
    size,
    count,
    turn,
    lines: linesText(title, best).map((text, k) => ({
      text,
      width: lineWidth(title, best, k) * size.px,
      x,
      y: offsets[first.length - 1][k],
    })),
  };
}

// The width of line `k` of those that fillLines found.
function lineWidth(title, { first, count }, k) {
  const { chars, starts, places, span, cut } = title;
  const i = first[k];
  if (k < first.length - 1) return span(i, first[k + 1]);
  if (count === chars.length) return span(i, starts.length);
  let j = i;
  while (starts[j + 1] < count) j++;
  return places[j] - places[i] + cut(j, count - starts[j]);
}

// Which of the circles `first` to `last` hold the most of `title` when the
// first line lies on the first and the last on the last of them, any two lines
// `gap` circles or more apart, and circle i has room for rooms[i]: the circles
// of up to `most` lines, or null when they can't show `least` characters.
function chooseCircles(title, rooms, first, last, gap, most, least) {
  const words = title.starts.length;
  // For the line set last and each circle: the most words set when that line
  // lies there or before it, and the circle it then lies on.
  let set = new Int32Array(last + 1).fill(fitWords(title, 0, rooms[first]));
  const placed = [new Int32Array(last + 1).fill(first)];
  let best = null;
  for (let count = 2; count <= most; count++) {
    if (last - first < (count - 1) * gap) break;
    // Another line follows, so it keeps a word.
    const done = Math.min(set[last - gap], words - 1);
    const shown = done > 0 ? fitLast(title, done, rooms[last]) : 0;
    if (shown >= least && (!best || shown > best.shown)) best = { shown, count };
    if (shown === title.chars.length) break;
    const [next, where] = [new Int32Array(last + 1), new Int32Array(last + 1)];
    for (let i = first + (count - 1) * gap; i <= last - gap; i++) {
      [next[i], where[i]] = [next[i - 1], where[i - 1]];
      const start = set[i - gap];
      const end = start > 0 ? fitWords(title, start, rooms[i]) : 0;
      if (end > start && end > next[i]) [next[i], where[i]] = [end, i];
    }
    set = next;
    placed.push(where);
  }
  if (!best) return null;
  const circles = [last];
  for (let k = best.count - 2; k >= 0; k--) {
    circles.unshift(placed[k][circles[0] - gap]);
  }
  return circles;
}

// The title on lines along circles about the dial's center in `area`: the most
// of it, `least` characters or more, on the fewest lines; or null. The lines
// are centered on one angle, the outermost and innermost as far out and in
// from the ring's middle, and those between evenly, or where they have the
// most room. On the dial's lower half they run counter-clockwise with their
// tops toward the center, else clockwise with their tops outward, so none is
// upside down. Each line is { text, width, radius, at, way }, `way` 1 for
// clockwise.
function curvedName(area, title, least) {
  const { size, mid, blocks } = area;
  const gap = Math.ceil(size.line);
  const spare = (area.outer - area.inner - size.line - gap) / 2;
  const whole = title.chars.length;
  const known = new Map();
  const stretchesAt = (r) => {
    if (!known.has(r)) known.set(r, circleStretches(area, r));
    return known.get(r);
  };
  // What the angle `turn` holds on the circle of radius `r`, half the dial at
  // most.
  const roomIn = (turn, r) => (toRadians(Math.min(turn, 180)) * r) / size.px;
  // The lines of two or more lie on circles 1 px apart, from the furthest
  // that the first line may lie on to the furthest for the last.
  const steps = Math.floor(spare);
  const far = gap / 2 + steps;
  const radii =
    steps < 0
      ? []
      : Array.from({ length: gap + 2 * steps + 1 }, (_, i) => mid + far - i);
  // Calls `each` with the circles that the lines take for each distance
  // between the first and the last, the closest first. Circle i of `rooms` is
  // the i-th in reading order.
  const arrangements = (rooms, most, needed, each) => {
    for (let k = steps; k >= 0; k--) {
      const last = radii.length - 1 - k;
      const args = [k, last, gap, most(), needed()];
      const circles = chooseCircles(title, rooms, ...args);
      if (circles) each(circles, k);
    }
  };
  let best = null;
  const most = () =>
    best && best.count === whole
      ? best.first.length - 1
      : Math.min(NAME_LINES, title.starts.length);
  const needed = () => (best ? best.count : least);
  // Without anything in its way, a line has the most room at the middle.
  for (const angle of blocks.length ? nameAngles(area) : [area.middle]) {
    if (most() < 1) break;
    const at = snapTurn(angle);
    const way = isLowerHalf(at) ? -1 : 1;
    const room = (r) => roomIn(roomAround(stretchesAt(r), at), r);
    const consider = (own) => {
      const found = fillLines(title, own.map(room));
      if (found && found.count >= least && showsMore(found, best)) {
        best = { ...found, at, way, radii: own };
      }
    };
    consider([mid]);
    if (most() < 2 || radii.length === 0) continue;
    const ordered = way > 0 ? radii : [...radii].reverse();
    arrangements(ordered.map(room), most, needed, (circles) => {
      const own = circles.map((i) => ordered[i]);
      const [from, to] = [own[0], own[own.length - 1]];
      const apart = (to - from) / (own.length - 1);
      const even = own.map((_, k) => from + k * apart);
      consider(even);
      consider(own);
    });
  }
  if (!best) return null;
  return {
    size,
    count: best.count,
    lines: linesText(title, best).map((text, k) => ({
      text,
      width: lineWidth(title, best, k) * size.px,
      radius: best.radii[k],
      at: best.at,
      way: best.way,
    })),
  };
}

// Whether a curved line at angle `at` lies on the dial's lower half.
const isLowerHalf = (at) => at >= 90 && at < 270;

// `at`, or the quarter turn it lies just below, so that rounding never turns a
// name the wrong way round.
function snapTurn(at) {
  const turn = Math.ceil(at / 90) * 90;
  return turn - at < TURN_SNAP_DEG ? turn : at;
}

// How a wedge shows its event's name `title` (see titleWords): the whole of it
// on level lines (levelName), else on lines along the radius or on a curve
// (slantedName and curvedName), else the most of it there, cut; always at the
// largest size that shows as much, and along the radius when both ways do. Null
// when not even NAME_MIN_CHARS characters fit. A name that fits at one size
// fits at each smaller one, so the sizes are tried from the smallest up to the
// first that fails.
function nameLayout(title, band, shape, blocks, outlined) {
  const edge = outlined ? OUTLINE_PX : 0;
  const corners = cornerBlocks(band, shape, edge);
  const largest = (find) => {
    let best = null;
    for (const size of NAME_SIZES) {
      const area = nameArea(size, band, shape, corners, blocks, edge);
      const found = find(area, best ? best.count : NAME_MIN_CHARS);
      if (!found) break;
      best = found;
    }
    return best;
  };
  return (
    largest((area) => levelName(area, title)) ||
    largest((area, least) => {
      const slanted = slantedName(area, title, least);
      if (slanted && slanted.count === title.chars.length) return slanted;
      const more = slanted ? slanted.count + 1 : least;
      return curvedName(area, title, more) || slanted;
    })
  );
}

// ---------------------------------------------------------------------------
// Trips: the leave-time sensors of `transit_entities`
// (docs/drawing-rules.md "Travel time"), each drawn as a transit wedge and a
// travel icon, in the wedge where it fits, else in the gutter.
// ---------------------------------------------------------------------------

// The text of an attribute or a name as a tooltip shows it, or null when
// it is missing, blank or (for the mode) `unknown`, so it is left out.
function shownText(value, unknown = false) {
  if (typeof value !== "string" || value.trim() === "") return null;
  if (unknown && value.trim().toLowerCase() === "unknown") return null;
  return value;
}

// One trip's line in a tooltip: its real leave time, the duration and
// mode, and the person, each left out when missing ("Leave 7:45 · 20 min
// drive · Ada").
function tripLine(trip) {
  const minutes = String(trip.leaveAt.getMinutes()).padStart(2, "0");
  const parts = [`Leave ${trip.leaveAt.getHours()}:${minutes}`];
  const how = [trip.duration, trip.mode].filter((part) => part !== null);
  if (how.length > 0) parts.push(how.join(" "));
  if (trip.person !== null) parts.push(trip.person);
  return parts.join(" · ");
}

const byLeaveTime = (a, b) => a.leave - b.leave || a.order - b.order;

// The tooltip lines of `trips`, by leave time.
function tripLines(trips) {
  return [...trips].sort(byLeaveTime).map(tripLine);
}

// A merged icon shows the icon its trips share, else the generic one.
function sharedIcon(trips) {
  const icon = trips[0].icon;
  return trips.every((trip) => trip.icon === icon) ? icon : GENERIC_TRAVEL_ICON;
}

// Whether two trips' parts of the dial day (`a0` to `a1`) overlap or meet,
// 00:00 and 24:00 being one place on the dial.
function windowsMeet(a, b) {
  if (a.a0 <= b.a1 && b.a0 <= a.a1) return true;
  return (a.a1 >= 360 && b.a0 <= 0) || (b.a1 >= 360 && a.a0 <= 0);
}

// A box in the gutter of a dial `size` across, at angle `degrees` and turned
// with it: `depth` px along the radius, from EDGE_ICON_INSET_PX inside the
// dial's edge, and across the radius between `start` and `end` px off the radial
// at `degrees` (later round the dial is positive), as four corners relative to
// the dial's center (x right, y down).
function gutterBox(size, start, end, depth, degrees) {
  const outer = size / 2 - EDGE_ICON_INSET_PX;
  const inner = outer - depth;
  const a = toRadians(degrees);
  const [c, s] = [Math.cos(a), Math.sin(a)];
  return [
    [start, -outer],
    [end, -outer],
    [end, -inner],
    [start, -inner],
  ].map(([x, y]) => [x * c - y * s, x * s + y * c]);
}

// The box of an edge icon `px` across, at angle `degrees` on a dial `size`
// across: its own square in the gutter (see gutterBox), centered on the
// radial at `degrees`.
const edgeIconBox = (size, px, degrees) =>
  gutterBox(size, -px / 2, px / 2, px, degrees);

// Whether an icon in the gutter is turned a half turn in place, so that its top
// points toward the dial's center and it does not show upside down on the lower
// half of the dial: when its `anchor` is after 06:00 and before 18:00. The
// anchor is the angle of the time it marks (for a travel icon, see trips),
// which an icon moved off another one no longer sits at.
const isTurned = (anchor) => anchor > 90 && anchor < 270;

// The style that turns the glyph of a gutter icon anchored at `anchor`. The
// rotation of the element around the glyph is the icon's place, and the
// turn is about the glyph's own center, so its box stays where it is.
const turnStyle = (anchor) =>
  isTurned(anchor) ? "transform: rotate(180deg)" : "";

// The distance between a point and the segment with ends `p` and `q`.
function segmentDistance([x, y], [px, py], [qx, qy]) {
  const [dx, dy] = [qx - px, qy - py];
  const length2 = dx * dx + dy * dy;
  const t =
    length2 > 0
      ? Math.max(0, Math.min(1, ((x - px) * dx + (y - py) * dy) / length2))
      : 0;
  return Math.hypot(x - (px + t * dx), y - (py + t * dy));
}

// The gap between two convex boxes: the distance between them when they
// are apart, else zero or less (how far they reach into each other along
// the edge normal that parts them soonest). Boxes overlap when it is at
// most zero.
function boxGap(a, b) {
  let gap = -Infinity;
  for (const box of [a, b]) {
    for (const [k, [x0, y0]] of box.entries()) {
      const [x1, y1] = box[(k + 1) % box.length];
      const length = Math.hypot(x1 - x0, y1 - y0);
      if (length === 0) continue;
      const [nx, ny] = [(y0 - y1) / length, (x1 - x0) / length];
      const along = (points) => points.map(([x, y]) => x * nx + y * ny);
      const [pa, pb] = [along(a), along(b)];
      gap = Math.max(
        gap,
        Math.min(...pb) - Math.max(...pa),
        Math.min(...pa) - Math.max(...pb)
      );
    }
  }
  if (gap <= 0) return gap;
  let distance = Infinity;
  for (const [from, to] of [
    [a, b],
    [b, a],
  ]) {
    for (const p of from) {
      for (const [k, q] of to.entries()) {
        distance = Math.min(
          distance,
          segmentDistance(p, q, to[(k + 1) % to.length])
        );
      }
    }
  }
  return distance;
}

// `items` in groups, each in their order: items for which `joined(a, b)`
// holds, directly or through a chain of such pairs, share a group.
function chains(items, joined) {
  const root = items.map((_, k) => k);
  const find = (k) => (root[k] === k ? k : (root[k] = find(root[k])));
  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      if (joined(items[i], items[j])) root[find(i)] = find(j);
    }
  }
  const groups = new Map();
  for (const [k, item] of items.entries()) {
    const key = find(k);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return [...groups.values()];
}

// How far along the gutter, in degrees, an edge icon `px` across sits from
// one `fixedPx` across when their boxes are TRAVEL_GAP_PX apart, on a dial
// `size` across.
function edgeClearance(size, px, fixedPx) {
  const fixedBox = edgeIconBox(size, fixedPx, 0);
  const gap = (degrees) => boxGap(edgeIconBox(size, px, degrees), fixedBox);
  let [near, far] = [0, 90];
  for (let step = 0; step < 50; step++) {
    const mid = (near + far) / 2;
    if (gap(mid) < TRAVEL_GAP_PX) near = mid;
    else far = mid;
  }
  return far;
}

// *a* minus *b* on the dial, in degrees within (-180, 180].
function signedDegrees(a, b) {
  const d = (((a - b) % 360) + 360) % 360;
  return d > 180 ? d - 360 : d;
}

// The angle of a point (x right, y down from the dial's center), clockwise
// from the top.
const pointDegrees = ([x, y]) => (toDegrees(Math.atan2(x, -y)) + 360) % 360;

// The alarm icon's angle on a dial `size` across: `angle` (its time),
// unless its box there overlaps the box of a sun icon at one of the
// angles `suns`. Then the sun icon keeps its place, and the alarm icon
// moves along the gutter away from the first one it overlaps (later on a
// tie), just far enough that their boxes are TRAVEL_GAP_PX apart.
function placeAlarm(angle, suns, size) {
  const box = edgeIconBox(size, ALARM_ICON_PX, angle);
  for (const sun of suns) {
    if (boxGap(box, edgeIconBox(size, SUN_ICON_PX, sun)) > 0) continue;
    const away = signedDegrees(angle, sun) < -TIE_DEG ? -1 : 1;
    const clearance = edgeClearance(size, ALARM_ICON_PX, SUN_ICON_PX);
    return (sun + away * clearance + 360) % 360;
  }
  return angle;
}

// The obstacles that the sun and alarm icons (`fixed`, each { angle, px }
// in its final place) make for the travel icons on a dial `size` across.
// Icons whose boxes are less than TRAVEL_ICON_PX + OBSTACLE_GAP_PX apart,
// directly or through a chain, are one obstacle, and an icon far from the
// others is one on its own. Each is { boxes, start, end }: its icons'
// boxes and the angles of their earliest and latest corners.
function edgeObstacles(fixed, size) {
  const items = fixed.map(({ angle, px }) => ({
    angle,
    box: edgeIconBox(size, px, angle),
  }));
  const reach = TRAVEL_ICON_PX + OBSTACLE_GAP_PX;
  const near = (a, b) => boxGap(a.box, b.box) < reach;
  return chains(items, near).map((members) => {
    const ref = members[0].angle;
    let [lo, hi] = [Infinity, -Infinity];
    for (const { box } of members) {
      for (const corner of box) {
        const d = signedDegrees(pointDegrees(corner), ref);
        [lo, hi] = [Math.min(lo, d), Math.max(hi, d)];
      }
    }
    return {
      boxes: members.map((m) => m.box),
      start: (ref + lo + 360) % 360,
      end: (ref + hi + 360) % 360,
    };
  });
}

// The travel icons that sit in their trips' wedges on a dial `size` across,
// each { trip, angle, box }: a level box WEDGE_ICON_PX across, its middle at the
// middle angle of the wedge, WEDGE_ICON_IN_PX inside its outer edge. A trip
// gets one when the circle in the box is WEDGE_ICON_CLEAR_PX or more from both
// sides of its wedge and the box overlaps none of a trip before it, by leave
// time.
function layoutWedgeIcons(trips, size) {
  const [band] = ringBands(size, 1);
  const r = band.outer - WEDGE_ICON_IN_PX;
  const half = WEDGE_ICON_PX / 2;
  const icons = [];
  for (const trip of [...trips].sort(byLeaveTime)) {
    const angle = (trip.a0 + trip.a1) / 2;
    const side = Math.min(90, (trip.a1 - trip.a0) / 2);
    if (r * Math.sin(toRadians(side)) < half + WEDGE_ICON_CLEAR_PX) continue;
    const [x, y] = polar(0, r, angle);
    const box = [
      [x - half, y - half],
      [x + half, y - half],
      [x + half, y + half],
      [x - half, y + half],
    ];
    if (icons.every((icon) => boxGap(box, icon.box) > 0)) {
      icons.push({ trip, angle, box });
    }
  }
  return icons;
}

// The travel icons in the gutter, those of `trips`, on a dial `size` across,
// beside the sun and alarm icons `fixed` (see edgeObstacles), which keep
// their places. Each icon is { trips, angle }:
//   1. icons whose boxes overlap, directly or through a chain of overlaps,
//      merge into one at the anchor of their earliest trip;
//   2. an icon on an obstacle (its box overlaps a box of it, or it lies
//      between the obstacle's ends, in a gap between its icons) moves
//      along the gutter to the obstacle's end nearer that anchor (the
//      later end on a tie), just far enough that it is TRAVEL_GAP_PX clear
//      of every box of the obstacle. A lone sun icon's ends lie either
//      side of its time, so such an icon moves away from it, later on a
//      tie;
//   3. icons that now overlap merge again, at their earliest trip's
//      anchor, and steps 2 and 3 repeat until nothing overlaps.
function layoutTravelIcons(trips, fixed, size) {
  const boxAt = (degrees) => edgeIconBox(size, TRAVEL_ICON_PX, degrees);
  const obstacles = edgeObstacles(fixed, size);
  const gapTo = (degrees, obstacle) => {
    const box = boxAt(degrees);
    return Math.min(...obstacle.boxes.map((b) => boxGap(box, b)));
  };
  const on = (degrees, obstacle) => {
    const along = signedDegrees(degrees, obstacle.start);
    const span = signedDegrees(obstacle.end, obstacle.start);
    return (along > 0 && along < span) || gapTo(degrees, obstacle) <= 0;
  };
  // Just past the obstacle's end in direction `dir` (1 later, -1 earlier).
  const clearOf = (obstacle, dir) => {
    const end = dir > 0 ? obstacle.end : obstacle.start;
    let [near, far] = [0, 90];
    for (let step = 0; step < 50; step++) {
      const mid = (near + far) / 2;
      if (gapTo(end + dir * mid, obstacle) < TRAVEL_GAP_PX) near = mid;
      else far = mid;
    }
    return (end + dir * far + 360) % 360;
  };
  const merge = (icons) => {
    const placed = icons.map((icon) => ({ icon, box: boxAt(icon.angle) }));
    const overlap = (a, b) => boxGap(a.box, b.box) <= 0;
    return chains(placed, overlap).map((members) => {
      if (members.length === 1) return members[0].icon;
      const merged = members.flatMap((m) => m.icon.trips).sort(byLeaveTime);
      return { trips: merged, angle: merged[0].anchor };
    });
  };
  let icons = merge(
    trips.map((trip) => ({ trips: [trip], angle: trip.anchor }))
  );
  for (let round = 0; round < TRAVEL_LAYOUT_ROUNDS; round++) {
    let moved = false;
    for (const icon of icons) {
      for (const obstacle of obstacles) {
        if (!on(icon.angle, obstacle)) continue;
        const anchor = icon.trips[0].anchor;
        const toStart = Math.abs(signedDegrees(anchor, obstacle.start));
        const toEnd = Math.abs(signedDegrees(anchor, obstacle.end));
        icon.angle = clearOf(obstacle, toEnd <= toStart + TIE_DEG ? 1 : -1);
        moved = true;
      }
    }
    const merged = merge(icons);
    if (!moved && merged.length === icons.length) break;
    icons = merged;
  }
  return icons;
}

// ---------------------------------------------------------------------------
// Weather marks: a condition icon and a temperature in the gutter
// ---------------------------------------------------------------------------

// Whether a forecast hour (see forecastHours) starts on the hour at 00,
// 03, ..., 21 o'clock, and so takes a weather mark.
function isMarkHour(hour) {
  const at = new Date(hour.start);
  return (
    at.getHours() % MARK_EVERY_HOURS === 0 &&
    at.getMinutes() === 0 &&
    at.getSeconds() === 0 &&
    at.getMilliseconds() === 0
  );
}

// A finite forecast `reading` in °C (converted from °F when `fahrenheit`)
// rounded to a whole degree, halves up (-0.5 to 0, 1.5 to 2, -1.5 to -1).
// It is worked out exactly, in integers, from the reading's decimal form
// (its shortest digits, as String gives them): converting in floating
// point moves some halves off .5 (32.9 °F, exactly 0.5 °C, comes out
// 0.4999999999999992), and adding 0.5 can carry a value just below a
// half over. The result is never -0.
function wholeDegrees(reading, fahrenheit) {
  const [, sign, digits, fraction = "", exponent = "0"] =
    /^(-?)(\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(String(reading));
  const places = fraction.length - Number(exponent);
  let numerator = BigInt(digits + fraction) * (sign ? -1n : 1n);
  let denominator = 1n;
  if (places < 0) numerator *= 10n ** BigInt(-places);
  else denominator = 10n ** BigInt(places);
  if (fahrenheit) {
    numerator = (numerator - 32n * denominator) * 5n;
    denominator *= 9n;
  }
  // floor(n / d + 1/2) = floor((2n + d) / 2d), d > 0; BigInt division
  // truncates, so step down for a negative inexact quotient.
  const top = 2n * numerator + denominator;
  const bottom = 2n * denominator;
  const quotient = top / bottom;
  return Number(top % bottom < 0n ? quotient - 1n : quotient);
}

// A whole degree with a real minus sign when below zero: "−1", "0".
const wholeText = (whole) => (whole < 0 ? `${MINUS}${-whole}` : `${whole}`);

// A mark's read-out: the hour of its start `at`, the condition's name (see
// WEATHER_CONDITIONS; any other value as given), the temperature `whole`
// in °C and the chance of precipitation as a whole percent (halves up),
// each left out when missing, for
// example "15:00 · Snowy · −1 °C · 83 % precipitation".
function markReadout(hour, at, whole) {
  const parts = [`${at.getHours()}:00`];
  const known = WEATHER_CONDITIONS.get(hour.condition);
  const name = known ? known.name : shownText(hour.condition);
  if (name !== null) parts.push(name);
  if (whole !== null) parts.push(`${wholeText(whole)} °C`);
  if (hour.chance !== null)
    parts.push(`${Math.round(hour.chance)} % precipitation`);
  return parts.join(" · ");
}

// The temperature that an hour's weather mark shows, or null when it is missing.
const markText = ({ whole }) => (whole === null ? null : `${wholeText(whole)}°`);

// The weather mark of a forecast hour that takes one (see isMarkHour):
// its `angle` (the hour's start), its `icon` (see WEATHER_CONDITIONS), its
// temperature `text`, which is `textWidth` px wide (see markText; without one
// the icon stands alone), and its read-out `line`.
// The icon and the temperature sit side by side along the gutter,
// `width` px in all, and the pair is `shift` px later round the dial than
// centered on the radial at `angle`: then the mean of the icon's center
// and the temperature's center, the mark's position, is at `angle`. The
// pair turns as one (see isTurned); in a turned pair the temperature comes
// first, and the shift is earlier.
function weatherMark(hour, textWidth) {
  const at = new Date(hour.start);
  const angle = angleOf(at);
  const text = markText(hour);
  const offset = text === null ? 0 : (textWidth - WEATHER_ICON_PX) / 4;
  const known = WEATHER_CONDITIONS.get(hour.condition);
  return {
    angle,
    icon: known ? known.icon : GENERIC_WEATHER_ICON,
    text,
    line: markReadout(hour, at, hour.whole),
    width:
      text === null
        ? WEATHER_ICON_PX
        : WEATHER_ICON_PX + MARK_GAP_PX + textWidth,
    shift: isTurned(angle) ? -offset : offset,
  };
}

// The marks of `marks` (see weatherMark, in order of start) that show on a
// dial `size` across beside the edge icons `fixed` (the sun and alarm icons
// and the travel icons in the gutter, each { angle, px } in its final place):
// a mark whose box (both its icon and its temperature) overlaps the box of
// one of them, or of an earlier mark that shows, is left out. Nothing moves.
function weatherMarksShown(marks, fixed, size) {
  const taken = fixed.map(({ angle, px }) => edgeIconBox(size, px, angle));
  const shown = [];
  for (const mark of marks) {
    const box = gutterBox(
      size,
      mark.shift - mark.width / 2,
      mark.shift + mark.width / 2,
      WEATHER_ICON_PX,
      mark.angle
    );
    if (taken.some((other) => boxGap(box, other) <= 0)) continue;
    taken.push(box);
    shown.push(mark);
  }
  return shown;
}

// ---------------------------------------------------------------------------
// The configuration. An error thrown here is what the dashboard shows in the
// card's place, so it names the option and what the option expects.
// ---------------------------------------------------------------------------

const ENTITY_ID = /^\w+\.\w+$/;
const CALENDAR_ID = /^calendar\.\w+$/;

const isEntityId = (value) =>
  typeof value === "string" && ENTITY_ID.test(value);
const isCalendarId = (value) =>
  typeof value === "string" && CALENDAR_ID.test(value);

// The calendars of `entities`.
function calendarIds(entities) {
  if (
    !Array.isArray(entities) ||
    entities.length === 0 ||
    !entities.every(isCalendarId)
  ) {
    throw new Error(
      '"entities" must be a list with at least one calendar. Each entry is ' +
        'only the calendar\'s entity ID, for example "calendar.home"'
    );
  }
  return entities;
}

// The entries of `transit_entities` as { entityId, name }: each is a
// sensor's entity ID, or a mapping with `entity` and an optional `name`
// (the person whose trip it is, null when none is given).
function transitEntries(entries) {
  if (entries === undefined) return [];
  const read = (entry) => {
    if (isEntityId(entry)) return { entityId: entry, name: null };
    if (!entry || !isEntityId(entry.entity)) return null;
    const name = entry.name;
    return {
      entityId: entry.entity,
      name: shownText(typeof name === "number" ? String(name) : name),
    };
  };
  const isList = Array.isArray(entries);
  const list = isList ? entries.map(read) : [null];
  const wrong = list.indexOf(null);
  if (wrong >= 0) {
    throw new Error(
      '"transit_entities" must be a list. Each entry is the entity ID of a ' +
        'leave-time sensor, or a mapping with "entity" and optionally "name"' +
        (isList ? `. Entry ${wrong + 1} is neither` : "")
    );
  }
  return list;
}

// The 24 hours' numbers, upright, their middles on the circle NUMBER_INSET_PX
// in from the dial's edge.
const HOUR_NUMBERS = Array.from({ length: 24 }, (_, hour) => {
  const step = hour % 6 === 0 ? "sixth" : hour % 3 === 0 ? "third" : "";
  const [x, y] = polar(0, 1, hour * 15);
  const place = (share) =>
    `calc(50% + (50% - ${NUMBER_INSET_PX}px) * ${share.toFixed(5)})`;
  return html`<div
    class="hour ${step}"
    style="left: ${place(x)}; top: ${place(y)}"
  >${hour}</div>`;
});

class SectographCard extends LitElement {
  static get properties() {
    return {
      _hass: { state: true },
      _config: { state: true },
      _failedCalendars: { state: true },
      _selection: { state: true },
      _size: { state: true },
      _forecast: { state: true },
      now: { state: true },
      data: { state: true },
    };
  }

  // The configuration a card chosen in Home Assistant's card picker starts
  // with: every calendar the picker offers (`entities` holds the entities
  // this dashboard does not use yet, `entitiesFallback` those it uses),
  // else every calendar there is. An installation without calendars gets
  // an empty list, for which setConfig says that a calendar is needed.
  static getStubConfig(hass, entities, entitiesFallback) {
    const offered = [...entities, ...entitiesFallback].filter(isCalendarId);
    const calendars = offered.length
      ? offered
      : Object.keys(hass.states).filter(isCalendarId);
    return { entities: [...new Set(calendars)].sort() };
  }

  setConfig(config) {
    const calendars = calendarIds(config.entities);
    this._transitEntities = transitEntries(config.transit_entities);
    this._config = { hide_full_day_events: false, show_sun: true, ...config };
    // Per calendar, in `entities` order: its last-known answer (`known`:
    // the dial day it answered for and its events), whether its latest
    // request failed, and the request in flight (`pending`).
    this._calendars = calendars.map((entity, index) => ({
      entity,
      index,
      known: null,
      failed: false,
      pending: null,
    }));
    this._refreshedAt = undefined;
    this._signature = undefined;
    this.data = undefined;
    this._failedCalendars = [];
    this._selection = null;
    this.configureWeather(config.weather_entity);
    this.setDay(new Date());
    if (this._hass) this.tick();
  }

  // The forecast subscription's state for `weather_entity` (see
  // followWeather), kept while the entity stays the same. A new entity, or
  // none, closes the old subscription and drops its forecast; any new
  // configuration lets a `forecast_not_supported` entity be asked again.
  configureWeather(entity) {
    const named = typeof entity === "string" && entity !== "" ? entity : null;
    if (this._weather && this._weather.entity === named) {
      this._weather.stopped = false;
      return;
    }
    this.leaveWeather();
    this._forecast = null;
    this._weather = named && {
      entity: named,
      // The hass.connection the subscription belongs to, and whether
      // hass.connected was last seen true.
      conn: null,
      connected: true,
      // The connection whose "ready" event sets `reopen`.
      listening: null,
      onReady: null,
      // The subscription: { conn, socket, unsubscribe, closed, openedAt,
      // messaged } (see subscribeWeather).
      sub: null,
      // A reconnect, a returning entity or liveness asked for a new
      // subscription; triggers within one tick count once.
      reopen: false,
      absent: false,
      stopped: false,
      failed: false,
      retryAt: 0,
      livenessAt: null,
      // The entity's `last_updated` (ms) when the latest message came.
      updatedAt: null,
    };
  }

  // Home Assistant sets `hass` on every state change, so each time is also
  // a chance to follow the day and refresh (see tick).
  set hass(hass) {
    this._hass = hass;
    this.tick();
  }

  setDay(now) {
    this.now = now;
    this.today = dayStartOf(now);
    this.tomorrow = nextDayStart(this.today);
  }

  // Follows the clock: on a new day (within a tick of midnight, or when
  // the card comes back after midnight) the dial moves to it and every
  // calendar is asked for it; otherwise the calendars are asked again
  // once REFRESH_MS has passed since the last time. Each calendar keeps
  // at most one request in flight per dial day.
  tick() {
    if (!this._config) return;
    const now = new Date();
    const newDay = dayStartOf(now).getTime() !== this.today.getTime();
    if (newDay) this.setDay(now);
    else this.now = now;
    if (!this._hass) return;
    this.followWeather(now);
    if (
      newDay ||
      this._refreshedAt === undefined ||
      now - this._refreshedAt >= REFRESH_MS
    ) {
      this.refresh(now);
    }
    this.updateFailed(now);
  }

  refresh(now) {
    this._refreshedAt = now.getTime();
    for (const calendar of this._calendars) this.request(calendar, now);
    // With no calendars there is no answer to wait for.
    this.rebuild();
  }

  // Asks one calendar for the dial day, unless a request for that day is
  // already in flight (a request left unanswered for REFRESH_MS is
  // replaced). A replaced request's answer is ignored.
  request(calendar, now) {
    const day = this.today.getTime();
    const pending = calendar.pending;
    if (pending && pending.day === day && now - pending.since < REFRESH_MS) {
      return;
    }
    const request = { day, since: now.getTime() };
    calendar.pending = request;
    this.fetchCalendar(calendar.entity, this.today, this.tomorrow)
      .then((result) => this.settle(calendar, request, result))
      .catch((error) => {
        console.error("sectograph-card: loading events failed", error);
      });
  }

  // A calendar's answer: its events become its last-known ones, or, when
  // the request failed, it keeps its last-known events and is listed.
  settle(calendar, request, result) {
    if (calendar.pending !== request) return;
    calendar.pending = null;
    if (result.failed) {
      calendar.failed = true;
    } else {
      calendar.known = { day: request.day, events: result.events };
      calendar.failed = false;
    }
    if (!this._calendars.includes(calendar)) return;
    this.rebuild();
    this.updateFailed(new Date());
  }

  // The failure notice lists each calendar whose latest request failed,
  // and, from ROLLOVER_GRACE_MS after midnight, each one that has not yet
  // answered for the new dial day.
  updateFailed(now) {
    const day = this.today.getTime();
    const late = now - day >= ROLLOVER_GRACE_MS;
    const failed = this._calendars
      .filter(
        (calendar) =>
          calendar.failed ||
          (late && calendar.known !== null && calendar.known.day !== day)
      )
      .map((calendar) => calendar.entity);
    if (failed.join("\n") !== (this._failedCalendars || []).join("\n")) {
      this._failedCalendars = failed;
    }
  }

  // Home Assistant's masonry layout counts in rows of about 50 px; the dial
  // is at most 380 px tall.
  getCardSize() {
    return 8;
  }

  connectedCallback() {
    super.connectedCallback();
    this._onPage = true;
    this.startClock();
    this.observeDial();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._onPage = false;
    this.stopClock();
    this.unobserveDial();
    this.leaveWeather();
  }

  // The font that names now show in, which their layout holds for: the font
  // family and how many of the page's fonts have loaded, or null while the card
  // is hidden, when nothing can be measured.
  nameFont() {
    if (!this.isConnected || typeof document === "undefined") return null;
    if (this.getClientRects().length === 0) return null;
    const loaded = this.pageFonts().filter(({ status }) => status === "loaded");
    return `${loaded.length} ${getComputedStyle(this).fontFamily}`;
  }

  pageFonts() {
    return typeof document === "undefined" || !document.fonts
      ? []
      : [...document.fonts];
  }

  // Draws again as each font that is loading now arrives or fails, as names may
  // then be wider or narrower (see nameFont). Each font tells it itself, as Safari
  // sends no `loadingdone` and can resolve `document.fonts.ready` too early.
  // Each font is waited for once, so a render never waits for itself.
  awaitFonts() {
    this._awaited = this._awaited || new WeakSet();
    const update = () => this.requestUpdate();
    for (const font of this.pageFonts()) {
      if (font.status !== "loading" || this._awaited.has(font)) continue;
      this._awaited.add(font);
      font.loaded.then(update, update);
    }
  }

  // Keeps the forecast subscription (one `weather/subscribe_forecast`,
  // hourly, through hass.connection) while the card is on the page, on
  // every tick and every new `hass`:
  // - A new hass.connection object supersedes the subscription opened on
  //   the old one, which is closed; so does a reconnect of the same
  //   object, seen as hass.connected turning true again or as the
  //   connection's "ready" event (Home Assistant dropped the old one with
  //   its socket, so the card only forgets it; see closeSubscription).
  // - While the entity is missing or unavailable the card holds no
  //   subscription and shows no forecast; when it returns, it subscribes
  //   again (and asks a `forecast_not_supported` entity again).
  // - A subscription is dead when it sends no message within
  //   FIRST_MESSAGE_MS of opening, or the entity's `last_updated` moves
  //   more than LIVENESS_MS past the value recorded with its latest
  //   message (Home Assistant's timestamps only, never the browser's
  //   clock); it is reopened for that at most once per LIVENESS_MS.
  // - Every reopen keeps the current forecast until the new
  //   subscription's first message or error, and the triggers of one tick
  //   reopen once.
  // - After a subscription error (not a dropped connection, which the
  //   reconnect recovers) it subscribes again at most once per
  //   WEATHER_RETRY_MS, never after `forecast_not_supported`.
  followWeather(now) {
    const w = this._weather;
    if (!w || !this._onPage) return;
    const hass = this._hass;
    const conn = hass.connection || null;
    if (conn !== w.conn) {
      this.dropSubscription(w);
      this.listenForReady(w, conn);
      w.conn = conn;
    }
    const connected = hass.connected !== false;
    if (connected && !w.connected) w.reopen = true;
    w.connected = connected;
    const state = hass.states[w.entity];
    if (!state || state.state === "unavailable") {
      this.dropSubscription(w);
      this._forecast = null;
      w.absent = true;
      w.reopen = false;
      return;
    }
    if (w.absent) {
      w.absent = false;
      w.stopped = false;
      w.reopen = true;
    }
    if (!connected || !conn || typeof conn.subscribeMessage !== "function") {
      return;
    }
    const at = now.getTime();
    if (w.sub && !w.reopen && this.weatherDead(w, state, at)) {
      if (w.livenessAt === null || at - w.livenessAt >= LIVENESS_MS) {
        w.livenessAt = at;
        w.reopen = true;
      }
    }
    if (w.reopen) {
      w.reopen = false;
      this.dropSubscription(w);
    }
    if (w.sub || w.stopped || at < w.retryAt) return;
    this.subscribeWeather(w, conn, at);
  }

  weatherDead(w, state, at) {
    if (!w.sub.messaged) return at - w.sub.openedAt >= FIRST_MESSAGE_MS;
    const updated = parseInstant(state.last_updated);
    return (
      updated !== null &&
      w.updatedAt !== null &&
      updated - w.updatedAt > LIVENESS_MS
    );
  }

  // Opens a subscription, which owns its messages and its answer only
  // while it is the current one (`w.sub`, of the current `_weather`):
  // superseded, or left when the card leaves the page, it ignores its
  // messages and is closed as soon as its open request resolves. The
  // library's own re-subscription is off, since its failures may go
  // unreported; the reconnect handling here replaces it.
  subscribeWeather(w, conn, at) {
    const sub = {
      conn,
      socket: undefined,
      unsubscribe: null,
      closed: false,
      openedAt: at,
      messaged: false,
    };
    w.sub = sub;
    const current = () => this._weather === w && w.sub === sub && !sub.closed;
    const message = {
      type: "weather/subscribe_forecast",
      forecast_type: "hourly",
      entity_id: w.entity,
    };
    let request;
    try {
      request = conn.subscribeMessage(
        (event) => {
          if (current()) this.weatherMessage(w, sub, event);
        },
        message,
        { resubscribe: false }
      );
    } catch (error) {
      request = Promise.reject(error);
    }
    Promise.resolve(request).then(
      (unsubscribe) => {
        // The socket that answered is the one the subscription is open on.
        sub.socket = conn.socket;
        sub.unsubscribe = unsubscribe;
        if (!current()) this.closeSubscription(sub);
      },
      (error) => {
        if (current()) this.weatherFailed(w, sub, error);
      }
    );
  }

  // The latest message is the forecast (`forecast: null`, or anything but
  // a list, holds no forecast hours).
  weatherMessage(w, sub, event) {
    sub.messaged = true;
    const state = this._hass && this._hass.states[w.entity];
    w.updatedAt = state ? parseInstant(state.last_updated) : null;
    w.failed = false;
    w.retryAt = 0;
    const forecast = event && event.forecast;
    this._forecast = Array.isArray(forecast) ? forecast : [];
  }

  // A subscription error drops the forecast, and the next subscribe waits
  // WEATHER_RETRY_MS. A rejection while the connection is down, or for a
  // dropped connection, is no error: the forecast stays, and the
  // reconnect subscribes again at its next tick, with no wait.
  weatherFailed(w, sub, error) {
    w.sub = null;
    sub.closed = true;
    if (this._hass.connected === false || connectionLost(error)) return;
    w.retryAt = new Date().getTime() + WEATHER_RETRY_MS;
    this._forecast = null;
    if (error && error.code === "forecast_not_supported") w.stopped = true;
    if (!w.failed) {
      w.failed = true;
      console.warn(`sectograph-card: no forecast from ${w.entity}`, error);
    }
  }

  // Closes the current subscription (a pending one closes when its open
  // request resolves); the forecast stays.
  dropSubscription(w) {
    const sub = w.sub;
    if (!sub) return;
    w.sub = null;
    this.closeSubscription(sub);
  }

  // Marks a subscription closed and calls its unsubscribe only while its
  // connection still runs on the socket that answered it. Past a reconnect
  // of the same connection object Home Assistant has dropped it with the
  // old socket, and in home-assistant-js-websocket 9.4.0 command ids
  // restart on each socket while the unsubscribe keeps its old id, so
  // calling it would cancel whichever subscription the new socket gave
  // that id.
  closeSubscription(sub) {
    sub.closed = true;
    const unsubscribe = sub.unsubscribe;
    sub.unsubscribe = null;
    if (unsubscribe && sub.conn.socket === sub.socket) {
      closeQuietly(unsubscribe);
    }
  }

  listenForReady(w, conn) {
    if (w.listening && typeof w.listening.removeEventListener === "function") {
      w.listening.removeEventListener("ready", w.onReady);
    }
    w.listening = null;
    if (!conn || typeof conn.addEventListener !== "function") return;
    w.onReady = () => {
      w.reopen = true;
    };
    conn.addEventListener("ready", w.onReady);
    w.listening = conn;
  }

  // Off the page the card holds no subscription and listens to no
  // connection; back on it, it subscribes again on its first tick.
  leaveWeather() {
    const w = this._weather;
    if (!w) return;
    this.dropSubscription(w);
    this.listenForReady(w, null);
    w.conn = null;
    w.reopen = false;
  }

  updated() {
    this.observeDial();
    this.awaitFonts();
  }

  // Shown again (say, after a view switch overnight), the card catches up
  // with the clock at once, then ticks every TICK_MS.
  startClock() {
    this.stopClock();
    this.tick();
    this._clock = window.setInterval(() => this.tick(), TICK_MS);
  }

  stopClock() {
    if (this._clock === undefined) return;
    window.clearInterval(this._clock);
    this._clock = undefined;
  }

  // The rings are laid out in pixels, so the card follows the dial's
  // rendered width (380 px until it is first measured).
  observeDial() {
    if (typeof ResizeObserver === "undefined" || !this.renderRoot) return;
    const dial = this.renderRoot.querySelector(".outer-clock");
    if (dial === this._observedDial) return;
    this.unobserveDial();
    if (!dial) return;
    this._observedDial = dial;
    this._resizeObserver = new ResizeObserver((entries) => {
      const width = entries[entries.length - 1].contentRect.width;
      if (width > 0 && Math.abs(width - this.dialSize()) > 0.5) {
        this._size = width;
      }
    });
    this._resizeObserver.observe(dial);
  }

  unobserveDial() {
    if (this._resizeObserver) this._resizeObserver.disconnect();
    this._resizeObserver = undefined;
    this._observedDial = undefined;
  }

  dialSize() {
    return this._size || DIAL_MAX_PX;
  }

  // One calendar's events between `dayStart` and `dayEnd`, or `failed` when
  // the request fails or the answer is malformed.
  fetchCalendar(entity, dayStart, dayEnd) {
    return this._hass
      .callWS({
        type: "call_service",
        domain: "calendar",
        service: "get_events",
        target: { entity_id: entity },
        service_data: {
          start_date_time: dayStart.toLocaleDateString("sv-SE"),
          end_date_time: dayEnd.toLocaleDateString("sv-SE"),
        },
        return_response: true,
      })
      .then((answer) => ({ events: eventsOfAnswer(answer) }))
      .catch((error) => {
        console.warn(`sectograph-card: could not load ${entity}`, error);
        return { events: [], failed: true };
      });
  }

  // The dial's events from each calendar's last-known answer. A calendar
  // that answered for another day (the day before, until it answers for
  // the new one) shows only its events that touch the dial day, each with
  // its whole interval for order, rings, colors and the all-day rule; the
  // drawing clips it to the dial day (see span). Nothing shows until every
  // calendar has answered or failed once. When the events change, a press
  // selection is cleared, so it never lists an event no longer shown.
  rebuild() {
    if (!this.data && this._calendars.some((c) => !c.known && !c.failed)) {
      return;
    }
    const day = this.today.getTime();
    const events = [];
    for (const calendar of this._calendars) {
      if (!calendar.known) continue;
      const carried = calendar.known.day !== day;
      for (const event of calendar.known.events) {
        if (carried && !touchesDay(event, this.today, this.tomorrow)) continue;
        events.push({ ...event, calendarIndex: calendar.index });
      }
    }
    const signature = JSON.stringify([
      day,
      events.map((e) => [
        e.summary,
        e.start.getTime(),
        e.end.getTime(),
        e.allDay,
        e.calendarIndex,
      ]),
    ]);
    if (this.data && signature === this._signature) return;
    if (this._signature !== undefined && signature !== this._signature) {
      this._selection = null;
    }
    this._signature = signature;
    const timed = events.filter((event) => !isAllDay(event));
    timed.sort(chronologically);
    placeInRings(timed);
    const wedges = timed.filter((event) => event.ring !== null);
    assignPalette(wedges, this.today, this.tomorrow);
    this.data = {
      wedges,
      stretches: overflowStretches(timed),
      allDay: events.filter(isAllDay),
    };
  }

  // The center: the time and the day on a near-black disc, and around it the
  // day's ring, coral from the top clockwise to now and gray for the rest. In
  // the first minute of the day it is gray but for a round dot at the top.
  clock() {
    const weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const hours = this.now.getHours();
    const minutes = this.now.getMinutes();
    const mm = String(minutes).padStart(2, "0");
    const radius = CENTER_PX - DAY_RING_PX / 2;
    const gone =
      hours === 0 && minutes === 0
        ? svg`<circle
            class="day-dot"
            cx=${CENTER_PX}
            cy=${DAY_RING_PX / 2}
            r=${DAY_RING_PX / 2}
          ></circle>`
        : svg`<path
            class="day-gone"
            d=${arcPath(CENTER_PX, radius, 0, angleOf(this.now))}
          ></path>`;
    return html`<div class="wrapper">
      <svg viewBox="0 0 ${2 * CENTER_PX} ${2 * CENTER_PX}">
        <circle
          class="day-ring"
          cx=${CENTER_PX}
          cy=${CENTER_PX}
          r=${radius}
        ></circle>
        ${gone}
      </svg>
      <div class="clock">
        <h2 class="time">${hours}:${mm}</h2>
        <div class="day">
          ${weekdays[this.now.getDay()]} ${this.now.getDate()}
        </div>
      </div>
    </div>`;
  }

  // The coral hand, from the ring around the center to the circle of the day
  // and night line, where it ends in a dot, with or without a line there. It
  // ends clear of the gutter, so it never paints over an edge icon.
  hand() {
    const size = this.dialSize();
    const center = size / 2;
    const [from, to] = [center - CENTER_PX, LINE_INSET_PX];
    const line = (kind, width) => svg`<line
      class=${kind}
      x1=${fixed(center)}
      y1=${fixed(from)}
      x2=${fixed(center)}
      y2=${fixed(to)}
      stroke-width=${width}
    ></line>`;
    const dot = (kind, across) => svg`<circle
      class=${kind}
      cx=${fixed(center)}
      cy=${fixed(to)}
      r=${across / 2}
    ></circle>`;
    return html`<svg
      class="hand"
      viewBox="0 0 ${fixed(size)} ${fixed(size)}"
      style="transform: rotate(${angleOf(this.now)}deg)"
    >
      ${line("hand-edge", HAND_PX + 2 * HAND_EDGE_PX)}
      ${dot("hand-edge", HAND_DOT_PX + 2 * HAND_DOT_EDGE_PX)}
      ${line("hand-line", HAND_PX)} ${dot("hand-line", HAND_DOT_PX)}
    </svg>`;
  }

  // The dial day's sun times as `sun.sun` gives them: `rise` and `set`,
  // plus `dawn` and `dusk` when both are valid and dawn < rise < set <
  // dusk (else null). Null altogether when the card sets `show_sun:
  // false`, or `sun.sun` is missing or lacks a valid `next_rising` or
  // `next_setting`. Read on every render, so the line and the sun markers
  // follow the dial day as the events do.
  sky() {
    if (this._config.show_sun === false) return null;
    const sun = this._hass.states[SUN_ENTITY];
    const attributes = sun && sun.attributes;
    if (!attributes) return null;
    const onDay = (value) => sunTimeOnDay(value, this.today, this.tomorrow);
    const rise = onDay(attributes.next_rising);
    const set = onDay(attributes.next_setting);
    if (!rise || !set) return null;
    const dawn = onDay(attributes.next_dawn);
    const dusk = onDay(attributes.next_dusk);
    const twilight = dawn && dusk && dawn < rise && rise < set && set < dusk;
    return twilight
      ? { rise, set, dawn, dusk }
      : { rise, set, dawn: null, dusk: null };
  }

  // The day and night line: gold from sunrise to sunset and indigo from dusk to
  // dawn, its round ends at those times, with a dot in the middle of each
  // twilight. Without a usable dawn and dusk the two meet at sunrise and
  // sunset, LINE_GAP_PX apart. None without the sun times (see sky).
  skyLine(sky) {
    if (!sky) return null;
    const size = this.dialSize();
    const center = size / 2;
    const radius = center - LINE_INSET_PX;
    const pxOf = (degrees) => toRadians(degrees) * radius;
    const gap = sky.dawn ? 0 : toDegrees(LINE_GAP_PX / 2 / radius);
    // From one time clockwise to the next, across 00:00 too.
    const between = (from, to) => {
      const [a0, a1] = [angleOf(from), angleOf(to)];
      return [a0 + gap, (a1 < a0 ? a1 + 360 : a1) - gap];
    };
    const dot = (color, at, across) => {
      const [x, y] = polar(center, radius, at);
      return svg`<circle
        cx=${fixed(x)}
        cy=${fixed(y)}
        r=${fixed(across / 2)}
        fill=${color}
      ></circle>`;
    };
    const line = (color, [a0, a1]) => {
      const length = pxOf(a1 - a0);
      if (length <= 0) return "";
      if (length <= LINE_PX) return dot(color, (a0 + a1) / 2, length);
      const cap = toDegrees(LINE_PX / 2 / radius);
      return svg`<path
        d=${arcPath(center, radius, a0 + cap, a1 - cap)}
        stroke=${color}
        stroke-width=${LINE_PX}
        stroke-linecap="round"
        fill="none"
      ></path>`;
    };
    const twilight = ([a0, a1]) =>
      pxOf(a1 - a0) >= TWILIGHT_DOT_PX + 2 * TWILIGHT_CLEAR_PX
        ? dot(TWILIGHT_COLOR, (a0 + a1) / 2, TWILIGHT_DOT_PX)
        : "";
    const { rise, set, dawn, dusk } = sky;
    return html`<svg
      class="sky-line"
      viewBox="0 0 ${fixed(size)} ${fixed(size)}"
    >
      ${line(NIGHT_COLOR, between(dusk || set, dawn || rise))}
      ${line(DAY_COLOR, between(rise, set))}
      ${dawn ? twilight(between(dawn, rise)) : ""}
      ${dawn ? twilight(between(set, dusk)) : ""}
    </svg>`;
  }

  // The dial day's forecast hours from the latest message (see
  // forecastHours), read in the weather entity's `temperature_unit`.
  forecastHours() {
    const w = this._weather;
    if (!w || !this._forecast) return [];
    const state = this._hass.states[w.entity];
    if (!state) return [];
    const unit = state.attributes && state.attributes.temperature_unit;
    return forecastHours(
      this._forecast,
      this.today.getTime(),
      this.tomorrow.getTime(),
      this.now.getTime(),
      unit === "°F"
    );
  }

  // The weather graphs, inward of the day and night line: the temperature
  // outward and the chance of precipitation inward from the circle
  // GRAPH_INSET_PX in from the dial's edge, for the dial day's forecast hours
  // that have not ended (see temperatureGraph and rainGraph). None without one.
  // A graph stays as it was drawn until its hours or the dial's size change, so
  // a tick builds nothing anew.
  weatherGraphs() {
    const hours = this.forecastHours();
    if (!hours.length) return null;
    const size = this.dialSize();
    const key = JSON.stringify([
      size,
      hours.map((hour) => [hour.start, hour.temperature, hour.chance]),
    ]);
    if (!this._graphs || this._graphs.key !== key) {
      const center = size / 2;
      const base = center - GRAPH_INSET_PX;
      const arcs = hourArcs(hours);
      const drawing = html`<svg
        class="weather-graphs"
        viewBox="0 0 ${fixed(size)} ${fixed(size)}"
      >
        ${rainGraph(center, base, arcs)}
        ${temperatureGraph(center, base, arcs)}
      </svg>`;
      this._graphs = { key, drawing };
    }
    return this._graphs.drawing;
  }

  // The sunrise and sunset markers: one each at the dial day's sunrise and
  // sunset, in the gutter, clear of the day and night line, the numbers
  // and the rings. Sunrise shows mdi:weather-sunset-up and sunset
  // mdi:weather-sunset-down (see SUN_ICONS), so the two differ in shape and
  // not only in color. Hovering over a marker shows its name and time, and
  // pressing it shows them below the dial, so they render after the rings,
  // whose <svg> would otherwise take the pointer. None without the sun
  // times (see sky).
  sunMarkers(sky) {
    if (!sky) return null;
    const marker = (kind, at) => {
      const { icon, name, path } = SUN_ICONS[kind];
      const minutes = String(at.getMinutes()).padStart(2, "0");
      const text = `${name} ${at.getHours()}:${minutes}`;
      const angle = angleOf(at);
      return html`<div
        class="sun-marker"
        data-kind=${kind}
        style="transform: rotate(${angle}deg)"
      >
        <div
          class="sun-glyph"
          style=${turnStyle(angle)}
          title=${text}
          @click=${() => this.select([text])}
        >
          <svg viewBox="0 0 24 24" data-icon=${icon}>
            ${svg`<title>${text}</title><path d=${path}></path>`}
          </svg>
        </div>
      </div>`;
    };
    return [marker("rise", sky.rise), marker("set", sky.set)];
  }

  // The part of [start, end) on the dial day, as angles.
  span(start, end) {
    const a0 = start <= this.today ? 0 : angleOf(start);
    const a1 = end >= this.tomorrow ? 360 : angleOf(end);
    return [a0, Math.max(a0, a1)];
  }

  eventState(event) {
    if (event.end <= this.now) return "past";
    if (event.start < this.now) return "active";
    return "upcoming";
  }

  select(summaries) {
    const same =
      this._selection && this._selection.join("\n") === summaries.join("\n");
    this._selection = same ? null : summaries;
  }

  // The trips of `transit_entities`, in configuration order: each sensor
  // whose state (the leave time) and `event_start_time` are valid
  // timestamps (see parseInstant), leaving before that start, with a
  // window sharing a stretch of the dial day. A trip's `a0` to `a1` is its
  // window's part of the day as angles, and `a0` is also its *anchor*: the
  // leave time's angle, or 00:00 when it leaves the day before. Its
  // `person` is the `name` its entry gives. `mode`, `duration` and
  // `person` are null when left out of tooltips.
  trips() {
    if (!this._hass) return [];
    const trips = [];
    for (const [order, entry] of this._transitEntities.entries()) {
      const state = this._hass.states[entry.entityId];
      if (!state) continue;
      const attributes = state.attributes || {};
      const leave = parseInstant(state.state);
      const start = parseInstant(attributes.event_start_time);
      if (leave === null || start === null || start <= leave) continue;
      const [leaveAt, startAt] = [new Date(leave), new Date(start)];
      if (startAt <= this.today || leaveAt >= this.tomorrow) continue;
      const [a0, a1] = this.span(leaveAt, startAt);
      if (a1 <= a0) continue;
      const mode = attributes.travel_mode;
      trips.push({
        order,
        leave,
        leaveAt,
        a0,
        a1,
        anchor: a0,
        past: startAt < this.now,
        mode: shownText(mode, true),
        icon: TRAVEL_MODE_ICONS.get(mode) || GENERIC_TRAVEL_ICON,
        duration: shownText(attributes.travel_duration),
        person: entry.name,
      });
    }
    return trips;
  }

  // What a shape lies on in place of the trips beneath it: the dial's own
  // surface along the path `d` and CUTOUT_PX around it. So a trip never shows
  // through a past event or a past trip over it, and shapes that overlap stay
  // apart by a dark edge.
  cutout(d) {
    return svg`<path class="cutout" d=${d}></path>`;
  }

  // One wedge per trip, beneath the events: `trips` as { trip, shape, band },
  // the longer part of the dial under the shorter, each over a cutout where it
  // lies on another. Hovering over a wedge lists every trip whose wedge meets
  // it (see windowsMeet), its own included, and pressing it shows that list
  // below the dial.
  transitWedges(trips, center) {
    const longest = [...trips].sort(
      (a, b) => b.trip.a1 - b.trip.a0 - (a.trip.a1 - a.trip.a0)
    );
    return longest.map(({ trip, shape, band }, k) => {
      const d = wedgePath(center, band, shape);
      const lines = tripLines(
        trips.map((item) => item.trip).filter((t) => windowsMeet(trip, t))
      );
      const covers = longest
        .slice(0, k)
        .some((under) => windowsMeet(trip, under.trip));
      return svg`${covers ? this.cutout(d) : ""}<path
        class="event transit ${trip.past ? "past" : ""}"
        d=${d}
        @click=${() => this.select(lines)}
      ><title>${lines.join("\n")}</title></path>`;
    });
  }

  // The wake-up alarm, when the card names both `alarm_time_entity` and
  // `alarm_switch_entity`, the switch's state is exactly `on` and the time
  // entity holds a valid time (see alarmTimeOnDay): { anchor, angle, text },
  // the angle of that time of day on the dial day, its icon's angle, moved
  // off a sun icon at the angles `suns` it would overlap (see placeAlarm),
  // and its tooltip ("Wake-up alarm 6:30"). Null otherwise. Read on every
  // render, so the icon follows either entity as soon as Home Assistant
  // sets `hass`.
  alarm(suns) {
    const timeEntity = this._config.alarm_time_entity;
    const switchEntity = this._config.alarm_switch_entity;
    if (!timeEntity || !switchEntity) return null;
    const toggle = this._hass.states[switchEntity];
    if (!toggle || toggle.state !== "on") return null;
    const time = this._hass.states[timeEntity];
    const alarm = time ? alarmTimeOnDay(time.state, this.today) : null;
    if (!alarm) return null;
    const minutes = String(alarm.minutes).padStart(2, "0");
    const anchor = angleOf(alarm.at);
    return {
      anchor,
      angle: placeAlarm(anchor, suns, this.dialSize()),
      text: `${ALARM_ICON.name} ${alarm.hours}:${minutes}`,
    };
  }

  // The alarm icon (mdi:alarm, see ALARM_ICON) in the gutter, at the
  // alarm's angle (see alarm). Hovering over it shows its tooltip, and
  // pressing it shows that below the dial; like the sun markers, it
  // renders after the rings. None without the alarm.
  alarmMarker(alarm) {
    if (!alarm) return null;
    return html`<div
      class="alarm-marker"
      style="transform: rotate(${alarm.angle}deg)"
    >
      <div
        class="alarm-glyph"
        style=${turnStyle(alarm.anchor)}
        title=${alarm.text}
        @click=${() => this.select([alarm.text])}
      >
        <svg viewBox="0 0 24 24" data-icon=${ALARM_ICON.icon}>
          ${svg`<title>${alarm.text}</title><path
            d=${ALARM_ICON.path}
          ></path>`}
        </svg>
      </div>
    </div>`;
  }

  // The travel icons, which render after the rings, as the sun markers do:
  // those in their wedges (see layoutWedgeIcons), turned back level and dimmed
  // with the wedge once the trip is past, and those in the gutter (see
  // layoutTravelIcons), each turned by the anchor of its earliest trip, the
  // first in its `trips` (see isTurned).
  travelIcons(inWedges, inGutter) {
    return [
      ...inWedges.map(({ trip, angle }) =>
        this.travelIcon(
          [trip],
          angle,
          `transform: rotate(${-angle}deg)`,
          trip.past ? "in-wedge past" : "in-wedge"
        )
      ),
      ...inGutter.map(({ trips, angle }) =>
        this.travelIcon(trips, angle, turnStyle(trips[0].anchor), "")
      ),
    ];
  }

  // The travel icon of `trips` at `angle`, its glyph turned in place by `turn`.
  // It shows its trip's mode icon, or for a merged icon the mode its trips
  // share (else the generic icon). Hovering over it lists its trips, and
  // pressing it shows them below the dial.
  travelIcon(trips, angle, turn, place) {
    const name = sharedIcon(trips);
    const lines = tripLines(trips);
    const text = lines.join("\n");
    return html`<div
      class="travel-icon ${place}"
      style="transform: rotate(${angle}deg)"
    >
      <div
        class="travel-glyph"
        style=${turn}
        title=${text}
        @click=${() => this.select(lines)}
      >
        <svg viewBox="0 0 24 24" data-icon=${name}>
          ${svg`<title>${text}</title><path
            d=${TRAVEL_ICONS.get(name)}
          ></path>`}
        </svg>
      </div>
    </div>`;
  }

  // The weather marks in the gutter: one for each of the dial day's
  // forecast hours that has not ended and starts at 00, 03, ..., 21
  // o'clock (see forecastHours and isMarkHour), at the hour's start,
  // showing the condition's icon and the temperature (see weatherMark).
  // The edge icons `placed` (the sun and alarm icons and the travel icons in
  // the gutter, each { angle, px } in its final place) keep their places: a
  // mark that would overlap one, or an earlier mark, is left out (see
  // weatherMarksShown).
  // Hovering over a mark shows its read-out, and pressing it shows that
  // below the dial; like the sun markers, the marks render after the
  // rings. None without a forecast hour that takes one.
  weatherMarks(placed) {
    const hours = this.forecastHours().filter(isMarkHour);
    if (!hours.length) return null;
    const texts = hours.map((hour) => markText(hour) || "");
    const widths = this.textWidths(texts, "weather-temp", "");
    const marks = hours.map((hour, k) =>
      weatherMark(hour, widths[k] * MARK_FONT_PX)
    );
    return weatherMarksShown(marks, placed, this.dialSize()).map(
      (mark) => html`<div
        class="weather-mark"
        style="width: ${fixed(mark.width)}px; left: calc(50% - ${fixed(
          mark.width / 2
        )}px); transform: rotate(${mark.angle}deg)"
      >
        <div
          class="weather-glyph"
          style="left: ${fixed(mark.shift)}px; ${turnStyle(mark.angle)}"
          title=${mark.line}
          @click=${() => this.select([mark.line])}
        >
          <svg viewBox="0 0 24 24" data-icon=${mark.icon}>
            ${svg`<title>${mark.line}</title><path
              d=${WEATHER_ICONS.get(mark.icon)}
            ></path>`}
          </svg>
          ${mark.text === null
            ? null
            : html`<span class="weather-temp">${mark.text}</span>`}
        </div>
      </div>`
    );
  }

  // The width of each of `texts`, in ems, as the page lays it out on a line of its
  // own in a `spanClass` span. The hidden spans sit in the card, inside a holder
  // of class `holderClass` (for a name, the event's state, as an event in progress
  // has a bold one). Their computed width is exact in every browser and leaves out
  // any scaling around the card, unlike the boxes of ranges and elements. Where
  // nothing is laid out (the card not in the page), widths are estimated.
  textWidths(texts, spanClass, holderClass) {
    const estimate = (text) => graphemes(text).length * TEXT_EM_ESTIMATE;
    if (!this.isConnected || typeof document === "undefined") {
      return texts.map(estimate);
    }
    const holder = document.createElement("span");
    holder.className = holderClass;
    const spans = texts.map((text) => {
      const span = document.createElement("span");
      span.className = spanClass;
      span.setAttribute(
        "style",
        "position: absolute; left: 0; top: 0; visibility: hidden; " +
          `width: auto; white-space: pre; font-size: ${METER_PX}px;`
      );
      span.textContent = text;
      holder.appendChild(span);
      return span;
    });
    this.renderRoot.appendChild(holder);
    try {
      return spans.map((span, k) => {
        // "auto" in a card that is not displayed.
        const width = parseFloat(getComputedStyle(span).width);
        return Number.isNaN(width) ? estimate(texts[k]) : width / METER_PX;
      });
    } finally {
      holder.remove();
    }
  }

  // A wedge, or a bar for a zero-duration event, along the path `d`. `blocks`
  // are what its name keeps clear of besides its own arrowhead (see rings).
  // `trackId` names the tracks of a curved name, unique in the card.
  eventWedge(event, center, ring, shape, d, blocks, trackId) {
    const { color } = EVENT_PALETTE[event.paletteIndex];
    const pick = () => this.select([event.summary]);
    if (shape.kind === "pin") {
      return svg`<g
        class="event bar ${this.eventState(event)}"
        data-ring=${event.ring}
        style="--event-fill: ${color}"
        @click=${pick}
      ><title>${event.summary}</title><path d=${d}></path></g>`;
    }
    const band = wedgeBand(ring, shape);
    const continues = event.end >= this.tomorrow;
    // The arrowhead keeps inside the wedge's edges at its innermost point.
    const arrow = edgesAt(
      shape,
      (band.inner + band.outer) / 2 - arrowHalf(band)
    );
    const around = continues
      ? [
          ...blocks,
          shapeBlock(
            continuationCorners(band, ...arrow).map(([r, degrees]) =>
              polar(0, r, degrees)
            ),
            MARK_EDGE_PX / 2
          ),
        ]
      : blocks;
    const state = this.eventState(event);
    const name = this.eventName(event.summary, band, shape, around, state);
    return svg`<g
      class="event ${state}"
      data-ring=${event.ring}
      style="--event-fill: ${color}"
      @click=${pick}
    ><title>${event.summary}</title><path
      d=${d}
      fill=${`url(#${eventFillId(event)})`}
    ></path>${
      state === "active" && !isThin(shape, band)
        ? this.outline(center, band, shape, OUTLINE_PX / 2)
        : ""
    }${
      continues
        ? svg`<path
            class="continues"
            d=${continuationPath(center, band, ...arrow)}
          ></path>`
        : ""
    }${name ? this.nameLines(name, event.summary, center, trackId) : ""}</g>`;
  }

  // The white outline of an event in progress, its middle `inset` px inside
  // the wedge's edge: inside its color, or outside it on a thin wedge (see
  // isThin), where it lies on the wedges beside it.
  outline(center, band, shape, inset) {
    return svg`<path
      class="outline"
      d=${wedgePath(center, band, shape, inset)}
      fill="none"
    ></path>`;
  }

  // The gradients that shapes in the rings are filled with: the dial's own
  // surface (see cutout) and, for each ring, each color that its wedges take.
  ringFills(wedges, bands, center) {
    const used = new Map(wedges.map((event) => [eventFillId(event), event]));
    const across = (id, r, from, stops) => svg`<radialGradient
      id=${id}
      gradientUnits="userSpaceOnUse"
      cx=${fixed(center)}
      cy=${fixed(center)}
      r=${fixed(r)}
    ><stop offset=${from.toFixed(4)} stop-color=${stops[0]}></stop
      ><stop offset="1" stop-color=${stops[1]}></stop></radialGradient>`;
    return svg`<defs>${across("dial-surface", center, 0, [
      DIAL_CENTER,
      DIAL_EDGE,
    ])}${[...used].map(([id, { ring, paletteIndex }]) => {
      const { color, inner } = EVENT_PALETTE[paletteIndex];
      const band = bands[ring];
      return across(id, band.outer, band.inner / band.outer, [inner, color]);
    })}</defs>`;
  }

  // How a wedge shows its event's name (see nameLayout). The layout of the
  // render before is taken over as long as the name, whether the event is in
  // progress, the wedge, its ring, what the name keeps clear of and the font stay
  // the same. Only the names of this render are kept for the next (see rings).
  eventName(summary, band, shape, blocks, state) {
    const text = titleText(summary);
    if (text === "") return null;
    const active = state === "active";
    const cuts = (bars) => bars.map(({ pin, at }) => [at, pin.half]);
    const key = JSON.stringify([
      this._nameFont,
      text,
      active,
      band,
      [shape.a0, shape.a1, shape.gaps, cuts(shape.before), cuts(shape.after)],
      blocks.map(({ corners }) => corners),
    ]);
    if (!this._names.has(key)) {
      const kept = this._namesBefore.get(key);
      this._names.set(
        key,
        kept === undefined
          ? this.measuredName(text, band, shape, blocks, active)
          : kept
      );
    }
    return this._names.get(key);
  }

  measuredName(text, band, shape, blocks, active) {
    const title = titleWords(text, (texts) =>
      this.textWidths(texts, "label", active ? "active" : "")
    );
    return nameLayout(title, band, shape, blocks, active);
  }

  // The lines of a name (see nameLayout), one element each in reading order. A
  // curved line is SVG text on its track, which sits in <defs> so that it paints
  // nothing, and is a little longer than the text, so that no letter falls off
  // its end. A straight one is a line of HTML in a turned box.
  nameLines({ size, turn, lines }, summary, center, trackId) {
    return lines.map((line, k) => {
      const { text, width } = line;
      if (line.radius !== undefined) {
        const { radius, at, way } = line;
        const half = Math.min(90, toDegrees((width / 2 + 1) / radius));
        const id = `${trackId}-${k}`;
        const d = arcPath(center, radius, at - way * half, at + way * half);
        return svg`<defs><path id=${id} d=${d}></path></defs
          ><text
            class="label-arc"
            style=${`font-size: ${size.px}px`}
            text-anchor="middle"
            dominant-baseline="central"
          ><textPath href=${`#${id}`} startOffset="50%"
            >${text}</textPath></text>`;
      }
      const middle = `translate(${fixed(center)} ${fixed(center)})`;
      return svg`<foreignObject
        x=${fixed(line.x - width / 2)}
        y=${fixed(line.y - size.line / 2)}
        width=${fixed(width)}
        height=${fixed(size.line)}
        transform=${`${middle} rotate(${turn.toFixed(4)})`}
      ><div
        class="label"
        style=${`font-size: ${size.px}px; line-height: ${size.line}px`}
        title=${summary}
      >${text}</div></foreignObject>`;
    });
  }

  overflowMark(stretch, at, center, band) {
    const [x, y] = polar(center, (band.inner + band.outer) / 2, at);
    const summaries = stretch.events.map((event) => event.summary);
    return svg`<g
      class="overflow-mark"
      data-ring=${RING_CAP - 1}
      @click=${() => this.select(summaries)}
    ><title>${summaries.join(", ")}</title><circle
      cx=${fixed(x)}
      cy=${fixed(y)}
      r=${fixed(markRadius(band))}
    ></circle><text
      x=${fixed(x)}
      y=${fixed(y)}
      text-anchor="middle"
      dominant-baseline="central"
    >+${stretch.events.length}</text></g>`;
  }

  rings(trips, wedgeIcons) {
    const size = this.dialSize();
    const center = size / 2;
    const { wedges, stretches } = this.data;
    const used = stretches.length
      ? RING_CAP
      : Math.max(0, ...wedges.map((event) => event.ring + 1));
    const bands = ringBands(size, Math.max(1, used));
    const innermost = bands[bands.length - 1];
    const band = { inner: innermost.inner, outer: bands[0].outer };
    const shapes = ringShapes(
      wedges.map((event) => {
        const [a0, a1] = this.span(event.start, event.end);
        return { event, a0, a1 };
      }),
      bands
    );
    const tripShapes = trips.map((trip) => ({
      trip,
      shape: {
        a0: trip.a0,
        a1: trip.a1,
        inner: band.inner,
        before: [],
        after: [],
      },
      band,
      ring: null,
    }));
    const eventShapes = [...shapes.values()]
      .filter((shape) => shape.kind === "wedge")
      .map((shape) => ({
        shape,
        band: wedgeBand(bands[shape.event.ring], shape),
        ring: shape.event.ring,
      }));
    gapWedges([...tripShapes, ...eventShapes]);
    const paths = new Map(
      [...shapes].map(([event, shape]) => [
        event,
        shape.kind === "pin"
          ? pinPath(center, shape)
          : wedgePath(center, wedgeBand(bands[event.ring], shape), shape),
      ])
    );
    const markAngles = spreadMarks(
      stretches.map((stretch) => {
        const [a0, a1] = this.span(stretch.start, stretch.end);
        return (a0 + a1) / 2;
      }),
      innermost
    );
    // What names keep clear of besides arrowheads: the "+N" marks in the
    // innermost ring, and in each ring that reaches in to them the travel icons
    // whose trips meet the event. A bar lies beside the wedges of its ring.
    const marks = markAngles.map((at) => markBlock(at, innermost));
    const iconReach = WEDGE_ICON_IN_PX + WEDGE_ICON_PX / Math.SQRT2;
    const icons = wedgeIcons.map(({ trip, box }) => ({
      trip,
      block: shapeBlock(box, 0),
    }));
    const blocksFor = (event) => {
      const ring = event.ring;
      const reached = bands[ring].outer > band.outer - iconReach;
      return [
        ...(ring === RING_CAP - 1 ? marks : []),
        ...icons
          .filter(({ trip }) => reached && windowsMeet(trip, shapes.get(event)))
          .map((icon) => icon.block),
      ];
    };
    // The names of the render before, to take over (see eventName).
    this._namesBefore = this._names || new Map();
    this._names = new Map();
    this._nameFont = this.nameFont();
    const draw = (event) =>
      this.eventWedge(
        event,
        center,
        bands[event.ring],
        shapes.get(event),
        paths.get(event),
        blocksFor(event),
        `label-track-${wedges.indexOf(event)}`
      );
    // An event over a trip lies on a cutout, except in progress: it hides the
    // trip then, and its outline is its edge.
    const onTrip = wedges.filter((event) => {
      if (this.eventState(event) === "active") return false;
      const shape = shapes.get(event);
      const { a0, a1 } = shape.kind === "pin" ? pinSpan(shape) : shape;
      return trips.some((trip) => windowsMeet(trip, { a0, a1 }));
    });
    // The outlines of thin wedges lie on the wedges beside them.
    const outlined = eventShapes.filter(
      ({ shape, band: own }) =>
        this.eventState(shape.event) === "active" && isThin(shape, own)
    );
    // Trips lie beneath the events. Zero-duration marks go after the
    // wedges and "+N" marks last, so each stays on top of (and reachable
    // over) whatever it touches.
    return html`<svg
      class="rings"
      viewBox="0 0 ${fixed(size)} ${fixed(size)}"
    >
      ${this.ringFills(wedges, bands, center)}
      ${this.transitWedges(tripShapes, center)}
      ${onTrip.map((event) => this.cutout(paths.get(event)))}
      ${wedges.filter((event) => !isZeroDuration(event)).map(draw)}
      ${outlined.map(({ shape, band: own }) =>
        this.outline(center, own, shape, -OUTLINE_PX / 2)
      )}
      ${wedges.filter(isZeroDuration).map(draw)}
      ${stretches.map((stretch, k) =>
        this.overflowMark(stretch, markAngles[k], center, innermost)
      )}
    </svg>`;
  }

  allDayBadges() {
    if (this._config.hide_full_day_events) return null;
    return this.data.allDay.map(
      (event) => html`<div class="full-day-event">${event.summary}</div>`
    );
  }

  selection() {
    if (!this._selection) return null;
    return html`<div class="selection" role="status">
      ${this._selection.join(", ")}
    </div>`;
  }

  calendarErrors() {
    if (!this._failedCalendars || this._failedCalendars.length === 0) {
      return null;
    }
    const names = this._failedCalendars.map((entity) => {
      const state = this._hass && this._hass.states[entity];
      return (state && state.attributes.friendly_name) || entity;
    });
    return html`<div class="calendar-error" role="status">
      Could not load ${names.join(", ")}
    </div>`;
  }

  static get styles() {
    return css`
      :host {
        --near-black: #0e0f12;
        --edge: #c3c7cf;
        --quiet: #a3a8b3;
        --coral: #ff5b50;
        --transit: #a8702f;
        --sun: #ffe066;
        --travel: #ffe4c4;
        --alarm: #a8dcff;
        --weather: #eeeeee;
      }
      .rings,
      .sky-line,
      .weather-graphs,
      .hand {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
      }
      .sky-line,
      .weather-graphs,
      .hand {
        pointer-events: none;
      }
      .event {
        fill: var(--event-fill);
        cursor: pointer;
      }
      .event.past {
        opacity: 0.42;
      }
      .event.transit {
        fill: var(--transit);
      }
      .event.transit.past {
        opacity: 0.35;
      }
      .cutout {
        fill: url(#dial-surface);
        stroke: url(#dial-surface);
        stroke-width: ${2 * CUTOUT_PX};
        stroke-linejoin: round;
        pointer-events: none;
      }
      .outline {
        stroke: white;
        stroke-width: ${OUTLINE_PX};
        stroke-linejoin: round;
        pointer-events: none;
      }
      .bar path {
        stroke: white;
        stroke-width: ${MARK_EDGE_PX};
        stroke-linejoin: round;
        paint-order: stroke;
      }
      .continues {
        fill: var(--event-fill);
        stroke: white;
        stroke-width: ${MARK_EDGE_PX};
        stroke-linejoin: round;
      }
      .rings foreignObject {
        overflow: visible;
      }
      .label,
      .label-arc {
        font-weight: 500;
        text-rendering: geometricPrecision;
      }
      .active .label,
      .active .label-arc {
        font-weight: bold;
      }
      .label {
        color: white;
        white-space: nowrap;
        text-align: center;
      }
      .label-arc {
        fill: white;
      }
      .overflow-mark {
        cursor: pointer;
      }
      .overflow-mark circle {
        fill: var(--near-black);
        stroke: white;
        stroke-width: 1;
      }
      /* On a small dial the text is larger than its disc, so it brings the
         disc's color along. */
      .overflow-mark text {
        fill: white;
        stroke: var(--near-black);
        stroke-width: 3;
        stroke-linejoin: round;
        paint-order: stroke;
        font-size: 10px;
        font-weight: bold;
      }
      .wrapper {
        position: absolute;
        width: ${2 * CENTER_PX}px;
        height: ${2 * CENTER_PX}px;
        z-index: 3;
        pointer-events: none;
      }
      .wrapper svg {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
      }
      .day-ring {
        fill: var(--near-black);
        stroke: #343741;
        stroke-width: ${DAY_RING_PX};
      }
      .day-gone {
        fill: none;
        stroke: var(--coral);
        stroke-width: ${DAY_RING_PX};
      }
      .day-dot {
        fill: var(--coral);
      }
      .outer-clock {
        max-width: 380px;
        aspect-ratio: 1/1;
        margin: 0 auto;
        background: radial-gradient(
          closest-side,
          ${unsafeCSS(DIAL_CENTER)},
          ${unsafeCSS(DIAL_EDGE)}
        );
        position: relative;
        display: grid;
        place-items: center;
        border-radius: 50%;
        overflow: hidden;
      }
      .full-day-event {
        padding: 2px 10px;
        border-radius: 12px;
        background-color: var(--near-black);
        border: 1px solid var(--edge);
        position: absolute;
        top: 30%;
        display: flex;
        justify-content: center;
        color: white;
        z-index: 1;
        pointer-events: none;
      }
      .hand {
        z-index: 2;
      }
      .hand-edge {
        fill: ${unsafeCSS(DIAL_EDGE)};
        stroke: ${unsafeCSS(DIAL_EDGE)};
      }
      .hand-line {
        fill: var(--coral);
        stroke: var(--coral);
      }
      circle.hand-edge,
      circle.hand-line {
        stroke: none;
      }
      .sun-marker {
        height: 100%;
        width: ${SUN_ICON_PX}px;
        position: absolute;
        left: calc(50% - ${SUN_ICON_PX / 2}px);
        display: flex;
        justify-content: center;
        pointer-events: none;
      }
      .sun-glyph {
        margin-top: ${EDGE_ICON_INSET_PX}px;
        width: ${SUN_ICON_PX}px;
        height: ${SUN_ICON_PX}px;
        cursor: pointer;
        pointer-events: auto;
      }
      .sun-glyph svg {
        display: block;
        width: 100%;
        height: 100%;
        fill: var(--sun);
      }
      .alarm-marker {
        height: 100%;
        width: ${ALARM_ICON_PX}px;
        position: absolute;
        left: calc(50% - ${ALARM_ICON_PX / 2}px);
        display: flex;
        justify-content: center;
        pointer-events: none;
      }
      .alarm-glyph {
        margin-top: ${EDGE_ICON_INSET_PX}px;
        width: ${ALARM_ICON_PX}px;
        height: ${ALARM_ICON_PX}px;
        cursor: pointer;
        pointer-events: auto;
      }
      .alarm-glyph svg {
        display: block;
        width: 100%;
        height: 100%;
        fill: var(--alarm);
      }
      .travel-icon {
        height: 100%;
        width: ${TRAVEL_ICON_PX}px;
        position: absolute;
        left: calc(50% - ${TRAVEL_ICON_PX / 2}px);
        display: flex;
        justify-content: center;
        pointer-events: none;
      }
      .travel-glyph {
        margin-top: ${EDGE_ICON_INSET_PX}px;
        width: ${TRAVEL_ICON_PX}px;
        height: ${TRAVEL_ICON_PX}px;
        cursor: pointer;
        pointer-events: auto;
      }
      .travel-glyph svg {
        display: block;
        width: 100%;
        height: 100%;
        fill: var(--travel);
      }
      .travel-icon.in-wedge .travel-glyph {
        margin-top: ${NUMBER_CLEARANCE_PX + WEDGE_ICON_IN_PX - WEDGE_ICON_PX / 2}px;
        width: ${WEDGE_ICON_PX}px;
        height: ${WEDGE_ICON_PX}px;
      }
      .travel-icon.past {
        opacity: 0.35;
      }
      .weather-mark {
        height: 100%;
        position: absolute;
        display: flex;
        justify-content: center;
        pointer-events: none;
      }
      .weather-glyph {
        position: relative;
        flex: none;
        display: flex;
        align-items: center;
        gap: ${MARK_GAP_PX}px;
        margin-top: ${EDGE_ICON_INSET_PX}px;
        height: ${WEATHER_ICON_PX}px;
        color: var(--weather);
        cursor: pointer;
        pointer-events: auto;
      }
      .weather-glyph svg {
        display: block;
        flex: none;
        width: ${WEATHER_ICON_PX}px;
        height: ${WEATHER_ICON_PX}px;
        fill: var(--weather);
      }
      .weather-temp {
        font-size: ${MARK_FONT_PX}px;
        line-height: ${WEATHER_ICON_PX}px;
        text-rendering: geometricPrecision;
        white-space: nowrap;
      }
      .clock {
        position: absolute;
        inset: 0;
        display: grid;
        align-content: center;
        text-align: center;
      }
      .time {
        margin: 0;
        color: white;
        font-size: 26px;
        font-weight: 500;
        line-height: 26px;
        letter-spacing: -0.5px;
      }
      .day {
        color: var(--quiet);
        font-size: 12px;
        line-height: 14px;
      }
      .hour {
        position: absolute;
        transform: translate(-50%, -50%);
        color: #8d929d;
        font-size: 10px;
        line-height: 1;
        pointer-events: none;
      }
      .hour.third {
        color: var(--edge);
        font-size: 13px;
        font-weight: 500;
      }
      .hour.sixth {
        color: white;
        font-size: 16px;
        font-weight: 500;
      }
      .selection {
        margin-top: 8px;
        text-align: center;
        font-size: 14px;
        overflow-wrap: anywhere;
      }
      .calendar-error {
        margin-top: 8px;
        text-align: center;
        font-size: 13px;
        color: var(--warning-color, #ffa600);
      }
    `;
  }

  render() {
    if (!this._hass || !this.data) return html``;
    const sky = this.sky();
    const trips = this.trips();
    // A travel icon sits in its trip's wedge where it fits. The others go to
    // the gutter, where the edge icons lay out in order, each layer yielding
    // to those before it: the sun icons, then the alarm icon (off the sun
    // icons), then the travel icons (off both), then the weather marks (left
    // out beside any of them). Only the travel icons merge.
    const wedgeIcons = layoutWedgeIcons(trips, this.dialSize());
    const gutterTrips = trips.filter(
      (trip) => !wedgeIcons.some((icon) => icon.trip === trip)
    );
    const suns = sky ? [angleOf(sky.rise), angleOf(sky.set)] : [];
    const alarm = this.alarm(suns);
    const fixedIcons = suns.map((angle) => ({ angle, px: SUN_ICON_PX }));
    if (alarm) fixedIcons.push({ angle: alarm.angle, px: ALARM_ICON_PX });
    const travel = layoutTravelIcons(
      gutterTrips,
      fixedIcons,
      this.dialSize()
    );
    const placed = [
      ...fixedIcons,
      ...travel.map(({ angle }) => ({ angle, px: TRAVEL_ICON_PX })),
    ];
    return html`
      <ha-card>
        <div class="card-content">
          <div class="outer-clock">
            ${this.skyLine(sky)} ${this.weatherGraphs()} ${HOUR_NUMBERS}
            ${this.clock()} ${this.hand()}
            ${this.rings(trips, wedgeIcons)} ${this.sunMarkers(sky)}
            ${this.alarmMarker(alarm)} ${this.travelIcons(wedgeIcons, travel)}
            ${this.weatherMarks(placed)}
            ${this.allDayBadges()}
          </div>
          ${this.selection()} ${this.calendarErrors()}
        </div>
      </ha-card>
    `;
  }
}

// A page may load the card a second time from another address, when it is
// installed twice or an old resource stays. A name can be defined only once,
// so the first copy stays in use and the second one says so.
if (customElements.get("sectograph-card")) {
  console.warn(
    "sectograph-card is installed twice. The copy loaded first is in use; " +
      `this one is not: ${import.meta.url}`
  );
} else {
  customElements.define("sectograph-card", SectographCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "sectograph-card",
    name: "Sectograph",
    description: "Shows the day's calendar events on a 24-hour dial.",
    // The picker shows either a live preview or the description.
    preview: false,
    documentationURL:
      "https://github.com/damonkohler/home-assistant-sectograph",
  });
  console.info(`sectograph-card ${VERSION}`);
}
