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
import { LitElement, html, svg, css } from "./lit-core-3.3.3.min.js";

// The card's version, written as the tag of its release.
const VERSION = "v1.0.0";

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
// and whose `next_dawn` and `next_dusk` add the rim's twilight.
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

// The gutter: the outermost band of the dial, this wide, in the dial's own
// dark color (--dark) with no rim color. The edge icons (sun, alarm and the
// travel icons that don't sit in their wedges) sit in it, centered across it
// (EDGE_ICON_INSET_PX in from the dial's edge), so nothing colored is ever
// behind them. Everything else on the dial (the rim, the ticks, the numerals,
// the rings and the hour hand) lies inward of it.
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
// An icon in its wedge lies WEDGE_ICON_INSET_PX inside the wedge's outer edge
// and at least WEDGE_ICON_CLEAR_PX from its sides (see layoutWedgeIcons). It
// has no background: its color (--travel) is 3.5:1 against the wedge (--transit
// at 0.7 over the dial) and at least 4.5:1 against every event over the wedge
// (EVENT_PALETTE, in any state). Over white (a current event's glow, the
// outline of an arrowhead) and where trips' wedges overlap it may be fainter.
const WEDGE_ICON_PX = 12;
const WEDGE_ICON_INSET_PX = 1;
const WEDGE_ICON_CLEAR_PX = 1;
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

// The rim (the sky band): a band this wide just inside the gutter, under
// the tick marks, which lie wholly within it, and clear of the hour
// numerals, which start NUMERAL_GAP_PX inward of it (see markings).
const SKY_BAND_PX = 18;
const NUMERAL_GAP_PX = 2;
// The rim's colors: a warm dark gold by day (HSL hue 41) and a dark navy by
// night. WCAG contrast, computed from these values: day against night
// 3.29:1; on the day color the white hour tick (#eee) 4.59:1 and the grey
// quarter tick (#ccc) 3.31:1; on the night color both more than 10:1. The
// twilight between the two is a mix in gamma-encoded sRGB, and such a mix
// is never lighter than its lighter end, so the day color is the worst
// case for the ticks. A lighter day color would drop the grey ticks under
// 3:1. The edge icons sit in the gutter, on the dial's dark color, so no
// rim color is ever behind them.
const RIM_DAY = "#8c6410";
const RIM_NIGHT = "#121830";

// The weather graphs (see weatherFills): with a usable hourly forecast (see
// forecastHours), the sky band's outer third stays the day/night stripe (the
// rim, which still spans the whole band beneath), and its inner two thirds
// are the weather band. From the band's middle each hour fills COLDEST_PX to
// WARMEST_PX outward by its temperature, and up to GRAPH_PX inward by its
// chance of precipitation. The rest of the band shows the dial's dark color
// (--dark), DIAL_DARK here. The outermost px of the band is always dark: at
// 15 to 22 °C the temperature color is an olive yellow that would look like
// part of the day stripe if the two touched.
const GRAPH_PX = SKY_BAND_PX / 3;
const COLDEST_PX = 1;
const WARMEST_PX = GRAPH_PX - 1;
const DIAL_DARK = [0x25, 0x25, 0x26];
const HOUR_MS = 3600000;
// Temperature: the HSL hue falls linearly from COLD_HUE (blue) at COLD_C
// and below to 0 (red) at HOT_C and above, at TEMPERATURE_SATURATION, with
// the lightness that gives a WCAG relative luminance of
// TEMPERATURE_LUMINANCE whatever the hue. The quarter ticks (#ccc, 0.604)
// reach 3:1 on a color up to 0.168, so they reach 4.1:1 on every
// temperature color, and each is 2.4:1 against the gutter.
const COLD_C = -10;
const HOT_C = 30;
const COLD_HUE = 240;
const TEMPERATURE_SATURATION = 0.7;
const TEMPERATURE_LUMINANCE = 0.11;
// Precipitation: a mix in gamma-encoded sRGB from the dark color at 0 %
// to RAIN_FULL at 100 %. Every channel rises with the chance, so the
// contrast against the gutter does too. RAIN_FULL (#36709a) has a
// relative luminance of 0.147: 2.9:1 against the gutter (2:1 needs 0.087)
// and 3.3:1 under a quarter tick, 4.6:1 under an hour tick (#eee).
const RAIN_FULL = [0x36, 0x70, 0x9a];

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

// Timed events take these fills (see assignPalette). Each is dark enough for
// white labels to reach 4.5:1 at the upcoming opacity (0.8) over the dial,
// every pair is at least 50 degrees of hue apart in every treatment, and
// none is within 40 degrees of the orange transit wedge (--transit, hue 33).
// Six fills are enough: an event never has more than five neighbors that
// were colored before it (see assignPalette).
const EVENT_PALETTE = [
  "hsl(240 60% 45%)", // blue
  "hsl(294 60% 36%)", // violet
  "hsl(348 65% 38%)", // crimson
  "hsl(78 70% 22%)", // olive
  "hsl(132 65% 26%)", // green
  "hsl(186 80% 24%)", // teal
];

// Overlapping events move into concentric rings, at most this many.
const RING_CAP = 4;

// The dial geometry, in CSS pixels. The rings fill the band between the
// center time display (90 px across) and the hour numerals (which start
// GUTTER_PX + SKY_BAND_PX + NUMERAL_GAP_PX, 40 px, in from the dial's edge,
// and whose glyphs come within about 60 px of it), whatever the dial's
// size.
const DIAL_MAX_PX = 380;
const NUMERAL_CLEARANCE_PX = GUTTER_PX + 44;
const CENTER_CLEARANCE_PX = 50;
const RING_GAP_PX = 2;
// Labels: one to LABEL_MAX_LINES lines of text, along the radius or along
// the arc, LABEL_FONT_PX on line boxes LABEL_LINE_PX tall and as far apart
// (the .label and .label-arc styles), centered on its ring's middle
// radius. A label shows its whole summary, else at least LABEL_MIN_CHARS
// characters before an ellipsis, else nothing (see labelLayout).
const LABEL_FONT_PX = 12;
const LABEL_LINE_PX = 15;
const LABEL_MIN_CHARS = 3;
const LABEL_MAX_LINES = 6;
const ELLIPSIS = "…";
// A label of several lines is tried at angles this far apart or closer.
const LABEL_BLOCK_STEP_DEG = 0.25;
// An arc label's line box keeps this far clear of its ring's edges, its
// wedge's edges and what it avoids, and spans at most ARC_MAX_DEG.
const ARC_CLEAR_PX = 0.75;
const ARC_MAX_DEG = 180;
// The lines of an arc label are tried this much further apart at a time.
const ARC_SPREAD_STEP_PX = 1;
// Three or more arc lines are also placed on circles this far apart at a
// time (see arcBlock): the outermost and innermost ARC_SPREAD_STEP_PX
// further apart, and each line between them further in.
const ARC_LATTICE_PX = ARC_SPREAD_STEP_PX / 2;
// An angle is skipped there when one of this many nearer angles has at
// least as much room on every circle of that lattice.
const ARC_COVER_ANGLES = 16;
// A title is cut to this many characters before it is laid out: more than
// any label could show (six lines of half a 126 px circle), so a long
// summary costs no more to lay out.
const LABEL_MAX_CHARS = 1000;
// Just below 90, 180, 270 or 360 degrees, a label's angle is taken as the
// turn itself, so its side never rounds to the other one.
const SIDE_SNAP_DEG = 0.02;
// Where nothing is laid out (a card not in the page), a character of a
// label or a weather mark's temperature is taken to be this many ems wide
// (see textMeter).
const TEXT_EM_ESTIMATE = 0.55;
// A label's angle is searched this finely, then refined around the best.
const LABEL_STEP_DEG = 0.05;
const LABEL_REFINE_ROUNDS = 3;
// The label box (or an arc label's room) runs this far past its text, so
// the text is never clipped.
const LABEL_SLACK_PX = 1;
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
// A wedge edge cut along a bar is drawn through this many steps.
const CUT_STEPS = 16;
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

// The temperature graph's color for `celsius` (see COLD_C): the
// lightness is found by bisection, since luminance rises with it.
function temperatureColor(celsius) {
  const share =
    (Math.min(HOT_C, Math.max(COLD_C, celsius)) - COLD_C) / (HOT_C - COLD_C);
  const hue = COLD_HUE * (1 - share);
  let [low, high] = [0, 1];
  for (let k = 0; k < 24; k++) {
    const mid = (low + high) / 2;
    const lum = luminance(hslChannels(hue, TEMPERATURE_SATURATION, mid));
    if (lum < TEMPERATURE_LUMINANCE) low = mid;
    else high = mid;
  }
  return hexColor(hslChannels(hue, TEMPERATURE_SATURATION, (low + high) / 2));
}

// The precipitation graph's color for a `chance` of 0-100 % (see
// RAIN_FULL): exactly the dark color at 0 %.
function precipitationColor(chance) {
  const share = chance / 100;
  return hexColor(DIAL_DARK.map((d, k) => d + (RAIN_FULL[k] - d) * share));
}

// What the weather graphs of `hours` (in order of start, see forecastHours)
// fill: for each value one { a0, a1, from, to, color }, the hour's arc and the
// px it reaches, outward positive, from the weather band's middle. A
// temperature's width is its place between the lowest and highest one shown,
// WARMEST_PX when they are equal; a chance's is its share of 100 %. A missing
// value and a chance of 0 % fill nothing. Each hour spans the wall-clock hour
// from its start, or less when the next one starts sooner. When two start at
// the same time (a fall-back day's repeated hour), only the later one shows.
function weatherFills(hours) {
  const shown = [
    ...new Map(hours.map((hour) => [angleOf(new Date(hour.start)), hour])),
  ];
  const temperatures = shown
    .map(([, hour]) => hour.temperature)
    .filter((celsius) => celsius !== null);
  const low = Math.min(...temperatures);
  const high = Math.max(...temperatures);
  return shown.flatMap(([a0, { temperature, chance }], k) => {
    const next = k + 1 < shown.length ? shown[k + 1][0] : 360;
    const arc = { a0, a1: Math.min(a0 + 15, next) };
    const fills = [];
    if (temperature !== null) {
      const place = low === high ? 1 : (temperature - low) / (high - low);
      const to = COLDEST_PX + (WARMEST_PX - COLDEST_PX) * place;
      fills.push({ ...arc, from: 0, to, color: temperatureColor(temperature) });
    }
    if (chance) {
      const from = (-GRAPH_PX * chance) / 100;
      fills.push({ ...arc, from, to: 0, color: precipitationColor(chance) });
    }
    return fills;
  });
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

// The ring bands, outermost first: `count` rings of equal width between the
// center display and the numerals.
function ringBands(size, count) {
  const outer = size / 2 - NUMERAL_CLEARANCE_PX;
  const inner = Math.min(CENTER_CLEARANCE_PX, outer - 4 * count);
  const width = (outer - inner - RING_GAP_PX * (count - 1)) / count;
  return Array.from({ length: count }, (_, k) => {
    const rb = outer - k * (width + RING_GAP_PX);
    return { inner: rb - width, outer: rb };
  });
}

// An annular sector from angle a0 to a1 (a0 < a1 <= a0 + 360), drawn as two
// half arcs so that a full turn works too.
function sectorPath(center, band, a0, a1) {
  const mid = (a0 + a1) / 2;
  const { inner: ri, outer: ro } = band;
  return (
    `M ${point(center, ro, a0)} ` +
    `A ${fixed(ro)} ${fixed(ro)} 0 0 1 ${point(center, ro, mid)} ` +
    `A ${fixed(ro)} ${fixed(ro)} 0 0 1 ${point(center, ro, a1)} ` +
    `L ${point(center, ri, a1)} ` +
    `A ${fixed(ri)} ${fixed(ri)} 0 0 0 ${point(center, ri, mid)} ` +
    `A ${fixed(ri)} ${fixed(ri)} 0 0 0 ${point(center, ri, a0)} Z`
  );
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

// A wedge's outline in its own part of the band (see wedgeBand): an
// annular sector, its edges cut along the bars beside it (see ringWedges).
// Where the cuts meet, the wedge starts further out than its inner edge.
function wedgePath(center, band, shape) {
  if (shape.before.length === 0 && shape.after.length === 0) {
    return sectorPath(center, band, shape.a0, shape.a1);
  }
  const width = (r) => {
    const [start, end] = edgesAt(shape, r);
    return end - start;
  };
  let low = band.inner;
  if (width(low) <= 0) {
    let high = band.outer;
    for (let step = 0; step < 40; step++) {
      const r = (low + high) / 2;
      if (width(r) > 0) high = r;
      else low = r;
    }
    low = high;
  }
  const radii = [low, band.outer];
  for (let step = 1; step < CUT_STEPS; step++) {
    radii.push(low + ((band.outer - low) * step) / CUT_STEPS);
  }
  // Where a cut meets the wedge's own radial edge, the outline turns.
  const corner = (pin, degrees) =>
    (pin.half + PIN_CLEARANCE_PX) / Math.sin(toRadians(degrees));
  for (const { pin, at } of shape.before) {
    if (shape.a0 > at) radii.push(corner(pin, shape.a0 - at));
  }
  for (const { pin, at } of shape.after) {
    if (at > shape.a1) radii.push(corner(pin, at - shape.a1));
  }
  const rs = radii
    .filter((r) => r >= low && r <= band.outer)
    .sort((a, b) => a - b);
  const starts = rs.map((r) => point(center, r, edgesAt(shape, r)[0]));
  const ends = rs.map((r) => point(center, r, edgesAt(shape, r)[1]));
  const arc = (r, from, to, sweep) => {
    const half = `A ${fixed(r)} ${fixed(r)} 0 0 ${sweep}`;
    const mid = point(center, r, (from + to) / 2);
    return `${half} ${mid} ${half} ${point(center, r, to)}`;
  };
  const [outerStart, outerEnd] = edgesAt(shape, band.outer);
  const [lowStart, lowEnd] = edgesAt(shape, low);
  return [
    `M ${starts[starts.length - 1]}`,
    arc(band.outer, outerStart, outerEnd, 1),
    ...ends.slice(0, -1).reverse().map((p) => `L ${p}`),
    arc(low, lowEnd, lowStart, 0),
    ...starts.slice(1, -1).map((p) => `L ${p}`),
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
// Labels: lines of text along the radius or along the arc
// (docs/drawing-rules.md "Labels"). Geometry is about the dial's center, x
// right and y down, angles clockwise from the top; a radial label at angle
// `phi` runs along u = (sin phi, -cos phi), and n = (cos phi, sin phi) is
// across it.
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

// A disc a label keeps clear of (a "+N" mark).
function discExclusion(center, radius) {
  return { kind: "disc", center, radius };
}

// A convex polygon a label keeps clear of (an arrowhead, a bar or the box of
// a travel icon in its wedge), with the disc around it that a quick check
// tries first.
function polygonExclusion(points) {
  const center = [0, 1].map(
    (axis) => points.reduce((sum, p) => sum + p[axis], 0) / points.length
  );
  const radius = Math.max(
    ...points.map(([x, y]) => Math.hypot(x - center[0], y - center[1]))
  );
  return { kind: "polygon", points, center, radius };
}

// The "+N" mark at angle `at` in `band`, as overflowMark draws it.
function markExclusion(at, band) {
  return discExclusion(
    polar(0, (band.inner + band.outer) / 2, at),
    markRadius(band)
  );
}

// Whether convex polygons `a` and `b` share any area (separating axes).
function convexOverlap(a, b) {
  for (const poly of [a, b]) {
    for (const [k, [x0, y0]] of poly.entries()) {
      const [x1, y1] = poly[(k + 1) % poly.length];
      const [nx, ny] = [y0 - y1, x1 - x0];
      const project = (pts) => pts.map(([x, y]) => x * nx + y * ny);
      const pa = project(a);
      const pb = project(b);
      const gap = 1e-9 * Math.hypot(nx, ny);
      if (Math.max(...pa) <= Math.min(...pb) + gap) return false;
      if (Math.max(...pb) <= Math.min(...pa) + gap) return false;
    }
  }
  return true;
}

// Where a wedge's label may lie: the wedge's painted area (its part of the
// band, between its edges and the cuts along the bars beside it; see
// wedgePath) within its ring, less `exclusions`. Each edge or cut is a
// half-plane: points p with side * p.n(at) >= offset, which holds the
// wedge's side of the edge within `reach` degrees of it. The label is
// centered on the ring's middle radius `mid`.
function labelArea(ring, shape, exclusions) {
  const cut = (side, { pin, at }) => ({
    at,
    side,
    offset: pin.half + PIN_CLEARANCE_PX,
    reach: 180,
  });
  return {
    a0: shape.a0,
    a1: shape.a1,
    inner: shape.inner,
    outer: ring.outer,
    mid: (ring.inner + ring.outer) / 2,
    planes: [
      { at: shape.a0, side: 1, offset: 0, reach: 90 },
      { at: shape.a1, side: -1, offset: 0, reach: 90 },
      ...shape.before.map((bar) => cut(1, bar)),
      ...shape.after.map((bar) => cut(-1, bar)),
    ],
    exclusions,
  };
}

// Whether the label rectangle at angle `phi` (from mid - half to mid + half
// along the radius, from t0 to t1 across it, along n) meets `exclusion`.
function labelMeets(exclusion, phi, mid, half, t0, t1) {
  const a = toRadians(phi);
  const [sin, cos] = [Math.sin(a), Math.cos(a)];
  const across = (t0 + t1) / 2;
  const thick = (t1 - t0) / 2;
  const local = ([x, y]) => [
    x * sin - y * cos - mid,
    x * cos + y * sin - across,
  ];
  const [s, t] = local(exclusion.center);
  const gap = Math.hypot(
    Math.max(0, Math.abs(s) - half),
    Math.max(0, Math.abs(t) - thick)
  );
  if (gap >= exclusion.radius) return false;
  if (exclusion.kind === "disc") return true;
  const rect = [
    [-half, -thick],
    [half, -thick],
    [half, thick],
    [-half, thick],
  ];
  return convexOverlap(rect, exclusion.points.map(local));
}

// How far from the dial's center the end nearer the center of a rectangle
// along the radius at angle `phi`, from t0 to t1 across the radius, must
// lie to stay on the wedge's side of `area`'s edges and cuts: -Infinity
// when none of them reaches `phi`, null when one leaves no room there.
function edgeNeed(area, phi, t0, t1) {
  let most = -Infinity;
  for (const { at, side, offset, reach } of area.planes) {
    const gamma = side * (phi - at);
    if (gamma > reach) continue;
    const sin = Math.sin(toRadians(gamma));
    if (gamma < 0 || sin <= 0) return null;
    // A corner of the rectangle's end nearer the center meets the edge
    // first: the one further toward it.
    const lean = side * Math.cos(toRadians(gamma));
    most = Math.max(most, (offset - Math.min(t0 * lean, t1 * lean)) / sin);
  }
  return most;
}

// Half the longest rectangle along the radius at angle `phi`, centered
// `mid` from the dial's center (the ring's middle radius unless given) and
// from t0 to t1 across the radius, that lies in `area`'s ring and on the
// wedge's side of its edges and cuts (its exclusions aside), or -Infinity
// when none does. `need` is edgeNeed's, when already found.
function radialHalfRoom(
  area,
  phi,
  t0,
  t1,
  mid = area.mid,
  need = edgeNeed(area, phi, t0, t1)
) {
  const far = Math.max(Math.abs(t0), Math.abs(t1));
  if (!(far < area.outer) || need === null) return -Infinity;
  const half = Math.min(
    mid - area.inner,
    Math.sqrt(area.outer * area.outer - far * far) - mid,
    mid - need
  );
  return half >= 0 ? half : -Infinity;
}

// Half the longest label line that fits in `area` at angle `phi`, centered
// on its middle radius and from t0 to t1 across the radius, or -Infinity
// when not even an empty line box fits there.
function slotHalfRoom(area, phi, t0, t1) {
  const { mid } = area;
  const half = radialHalfRoom(area, phi, t0, t1);
  if (!(half >= 0)) return -Infinity;
  const clear = (h) =>
    area.exclusions.every((ex) => !labelMeets(ex, phi, mid, h, t0, t1));
  if (clear(half)) return half;
  if (!clear(0)) return -Infinity;
  let [low, high] = [0, half];
  for (let step = 0; step < 40; step++) {
    const h = (low + high) / 2;
    if (clear(h)) low = h;
    else high = h;
  }
  return low;
}

// The room (the longest line, in pixels) across the wedge of `area`,
// sampled every LABEL_STEP_DEG or finer from its middle angle outward,
// and the angle with the most, refined around the best sample.
function labelRooms(area) {
  const half = (area.a1 - area.a0) / 2;
  if (!(half > 0)) return null;
  const middle = area.a0 + half;
  const count = Math.ceil(half / LABEL_STEP_DEG);
  const step = half / count;
  const room = (phi) =>
    2 * slotHalfRoom(area, phi, -LABEL_LINE_PX / 2, LABEL_LINE_PX / 2);
  const samples = [];
  for (let k = -count; k <= count; k++) {
    const phi = k === 0 ? middle : middle + k * step;
    samples.push({ phi, room: room(phi) });
  }
  let best = samples[count];
  for (const sample of samples) if (sample.room > best.room) best = sample;
  for (let round = 0, width = step; round < LABEL_REFINE_ROUNDS; round++) {
    const around = best.phi;
    for (let j = -10; j <= 10; j++) {
      const phi = around + (j * width) / 10;
      if (phi <= area.a0 || phi >= area.a1) continue;
      const r = room(phi);
      if (r > best.room) best = { phi, room: r };
    }
    width /= 10;
  }
  return { middle, count, step, samples, best, room };
}

// The angle for a line `width` long: the wedge's middle angle when it fits
// there, else the middle of the run of sampled angles around the best one
// where it fits, else the best angle.
function labelAngle(rooms, width) {
  const { samples, count, step, best } = rooms;
  if (samples[count].room >= width) return rooms.middle;
  const at = Math.round((best.phi - rooms.middle) / step) + count;
  if (!(samples[at] && samples[at].room >= width)) return best.phi;
  let [first, last] = [at, at];
  while (first > 0 && samples[first - 1].room >= width) first--;
  while (last < samples.length - 1 && samples[last + 1].room >= width) last++;
  const phi = (samples[first].phi + samples[last].phi) / 2;
  return rooms.room(phi) >= width ? phi : best.phi;
}

// A summary's title: its runs of whitespace collapsed to one space, and
// trimmed, and cut to LABEL_MAX_CHARS characters.
function labelTitle(summary) {
  const title = String(summary).replace(/\s+/g, " ").trim();
  return graphemes(title).slice(0, LABEL_MAX_CHARS).join("").trimEnd();
}

// What a label of one line shows in a line `room` long: its whole title
// (see labelTitle), else the longest prefix of at least LABEL_MIN_CHARS
// characters (a trailing space not counted) plus "…", else null. With the
// text: its width (`widthOf` measures text in the label font), how many of
// the title's characters it shows (`count`) and whether that is the whole
// title.
function labelText(summary, room, widthOf) {
  const title = labelTitle(summary);
  if (title === "") return null;
  const chars = graphemes(title);
  if (widthOf(title) <= room) {
    return {
      text: title,
      width: widthOf(title),
      count: chars.length,
      whole: true,
    };
  }
  const prefixes = [];
  for (let k = LABEL_MIN_CHARS; k < chars.length; k++) {
    const head = chars.slice(0, k).join("").trimEnd();
    const text = head + ELLIPSIS;
    const count = graphemes(head).length;
    if (count < LABEL_MIN_CHARS) continue;
    const last = prefixes[prefixes.length - 1];
    if (!last || last.text !== text) prefixes.push({ text, count });
  }
  // A longer prefix is never narrower: find the longest that fits.
  let [fits, fails] = [-1, prefixes.length];
  while (fails - fits > 1) {
    const k = (fits + fails) >> 1;
    if (widthOf(prefixes[k].text) <= room) fits = k;
    else fails = k;
  }
  if (fits < 0) return null;
  const { text, count } = prefixes[fits];
  return { text, width: widthOf(text), count, whole: false };
}

// A radial label of one line for the wedge of `area`: labelText for the
// longest line along the radius, with the wedge's rooms (see labelRooms);
// or null.
function radialLabel(area, summary, widthOf) {
  const rooms = labelRooms(area);
  if (!rooms || !(rooms.best.room >= 0)) return null;
  const shown = labelText(summary, rooms.best.room, widthOf);
  return shown && { ...shown, rooms };
}

// A radial label's angle `phi`, taken as 180 degrees from just below it
// and kept below 360, so it never reads the way the other half does.
function radialAngle(phi) {
  if (phi > 180 - SIDE_SNAP_DEG && phi < 180) return 180;
  return Math.min(phi, 360 - SIDE_SNAP_DEG);
}

// A radial line's box: LABEL_LINE_PX tall, turned so that its text runs
// along the radius at angle `at`, center to rim below 180 degrees and rim
// to center from 180 on, so it is never upside down. The text's midpoint
// lies `middle` from the dial's center along that radius and `across`
// from it in the label's own frame (y down, the glyph tops up).
function radialLineBox(center, at, text, width, middle, across) {
  const outward = at < 180;
  const turn = outward ? at - 90 : at + 90;
  return {
    text,
    transform:
      `translate(${fixed(center)} ${fixed(center)}) ` +
      `rotate(${turn.toFixed(4)})`,
    x: outward ? middle - width / 2 : -(middle + width / 2),
    y: across - LABEL_LINE_PX / 2,
    width: width + LABEL_SLACK_PX,
    height: LABEL_LINE_PX,
  };
}

// A radial label of one line, its text's midpoint on the ring's middle
// radius.
function radialLayout(center, area, label) {
  const at = radialAngle(labelAngle(label.rooms, label.width));
  return {
    orientation: "radial",
    lines: [radialLineBox(center, at, label.text, label.width, area.mid, 0)],
  };
}

// The angles arcRuns samples across the wedge of `area`, every
// LABEL_STEP_DEG or finer, and for each the least distance from the dial's
// center at which an arc line's box there clears its edges and cuts
// (edgeNeed's, Infinity where they leave no room), which holds on every
// circle: found once per area, as a label of several lines tries many
// circles.
const arcSampleCache = new WeakMap();
function arcSamples(area) {
  if (!arcSampleCache.has(area)) {
    const width = area.a1 - area.a0;
    const count = width > 0 ? Math.ceil(width / LABEL_STEP_DEG) : -1;
    const phis = new Float64Array(count + 1);
    const needs = new Float64Array(count + 1);
    for (let k = 0; k <= count; k++) {
      phis[k] = area.a0 + (width * k) / count;
      const need = edgeNeed(area, phis[k], -ARC_CLEAR_PX, ARC_CLEAR_PX);
      needs[k] = need === null ? Infinity : need;
    }
    arcSampleCache.set(area, { phis, needs });
  }
  return arcSampleCache.get(area);
}

// The runs of the angles arcSamples gives for `area` at which an arc
// line's box may cross the radius: that radius's stretch LABEL_LINE_PX
// long centered `radius` from the dial's center lies in `area`,
// ARC_CLEAR_PX clear all round. Their first and last angles.
function arcRuns(area, radius) {
  const half = LABEL_LINE_PX / 2 + ARC_CLEAR_PX;
  const [t0, t1] = [-ARC_CLEAR_PX, ARC_CLEAR_PX];
  // The ring holds the stretch (radialHalfRoom with no edge in reach);
  // then an angle needs its edges' and cuts' room, and no exclusion.
  if (!(radialHalfRoom(area, 0, t0, t1, radius, -Infinity) >= half)) return [];
  const { phis, needs } = arcSamples(area);
  const { exclusions } = area;
  const runs = [];
  let run = null;
  for (let k = 0; k < phis.length; k++) {
    const phi = phis[k];
    const clear =
      radius - needs[k] >= half &&
      (exclusions.length === 0 ||
        exclusions.every((ex) => !labelMeets(ex, phi, radius, half, t0, t1)));
    if (!clear) {
      run = null;
      continue;
    }
    if (run) run[1] = phi;
    else runs.push((run = [phi, phi]));
  }
  return runs;
}

// The room for an arc label of one line in the wedge of `area`: the
// longest run of angles on the ring's middle radius (see arcRuns), as its
// middle angle `at` and its `span` in degrees, at most ARC_MAX_DEG; or
// null.
function arcRoom(area) {
  let best = null;
  for (const [from, to] of arcRuns(area, area.mid)) {
    if (!best || to - from > best[1] - best[0]) best = [from, to];
  }
  if (!best) return null;
  return {
    at: (best[0] + best[1]) / 2,
    span: Math.min(best[1] - best[0], ARC_MAX_DEG),
  };
}

// An arc label of one line for the wedge of `area`: labelText for the arc
// room's length along the ring's middle radius, with that room; or null.
function arcLabel(area, summary, widthOf) {
  const room = arcRoom(area);
  if (!room) return null;
  const length = toRadians(room.span) * area.mid - LABEL_SLACK_PX;
  const shown = labelText(summary, length, widthOf);
  return shown && { ...shown, ...room };
}

// An arc label's angle `at`, taken as 90 or 270 degrees from just below
// it, so it never reads the way the other half does.
function arcAngle(at) {
  for (const turn of [90, 270]) {
    if (at > turn - SIDE_SNAP_DEG && at < turn) return turn;
  }
  return at;
}

// Whether an arc label at angle `at` lies on the dial's lower half, where
// its glyph tops point toward the center.
const isLowerHalf = (at) => at >= 90 && at < 270;

// An arc line's track: the arc of radius `radius` from at - half to
// at + half degrees, which its text follows centered (the .label-arc
// style). On the lower half the track runs counter-clockwise, so the
// glyph tops point toward the center; otherwise it runs clockwise and they
// point away. So the text is never upside down.
function arcTrack(center, radius, at, half, lower) {
  const ends = [at - half, at + half];
  if (lower) ends.reverse();
  const [[x0, y0], [x1, y1]] = ends.map((a) => polar(center, radius, a));
  const r = fixed(radius);
  return (
    `M ${fixed(x0)} ${fixed(y0)} ` +
    `A ${r} ${r} 0 0 ${lower ? 0 : 1} ${fixed(x1)} ${fixed(y1)}`
  );
}

// An arc label of one line, on a track along the ring's middle radius
// across its room. `id` names the track.
function arcLayout(center, area, label, id) {
  const at = arcAngle(label.at);
  const path = arcTrack(center, area.mid, at, label.span / 2, isLowerHalf(at));
  return { orientation: "arc", lines: [{ text: label.text, id, path }] };
}

// ---- Labels of more than one line ----------------------------------------

// A title (see labelTitle) as a label of several lines breaks it: its
// words (split at its spaces), how many characters (graphemes) it has,
// and widths measured once each (`widthOf` measures text in the label
// font): `span(i, j)` of words i to j - 1 joined by single spaces, and
// `cut(i, k)` of `head(i, k)`, the first k characters from word i on (a
// trailing space dropped), plus "…". `shown(i, k)` counts the title's
// characters up to the end of that head, and `tail(i)` those from word i
// on.
function labelWords(title, widthOf) {
  const chars = graphemes(title);
  const starts = [0];
  chars.forEach((ch, k) => {
    if (ch === " ") starts.push(k + 1);
  });
  const words = starts.map((start, i) =>
    chars.slice(start, (starts[i + 1] || chars.length + 1) - 1).join("")
  );
  const spans = new Map();
  const cuts = new Map();
  const head = (i, k) =>
    chars
      .slice(starts[i], starts[i] + k)
      .join("")
      .trimEnd();
  return {
    words,
    count: chars.length,
    span: (i, j) => {
      const key = i * (words.length + 1) + j;
      if (!spans.has(key)) spans.set(key, widthOf(words.slice(i, j).join(" ")));
      return spans.get(key);
    },
    head,
    cut: (i, k) => {
      const key = i * (chars.length + 1) + k;
      if (!cuts.has(key)) cuts.set(key, widthOf(head(i, k) + ELLIPSIS));
      return cuts.get(key);
    },
    shown: (i, k) => starts[i] + k - (chars[starts[i] + k - 1] === " " ? 1 : 0),
    tail: (i) => chars.length - starts[i],
  };
}

// The last line of a label from word i of `title` (see labelWords) on,
// given the test `fit` of its width: the rest of the title when it fits,
// else the most characters of it, a trailing space dropped, that fit
// before "…"; or null. Its text, how many of the title's characters the
// label shows with it, and whether that is the whole title.
function lastLine(title, i, fit) {
  const { words } = title;
  if (fit(title.span(i, words.length))) {
    return {
      text: words.slice(i).join(" "),
      count: title.count,
      whole: true,
    };
  }
  // A longer cut is never narrower: find the longest that fits.
  let [fits, fails] = [0, title.tail(i)];
  while (fails - fits > 1) {
    const k = (fits + fails) >> 1;
    if (fit(title.cut(i, k))) fits = k;
    else fails = k;
  }
  if (fits === 0) return null;
  return {
    text: title.head(i, fits) + ELLIPSIS,
    count: title.shown(i, fits),
    whole: false,
  };
}

// The most of `title` (see labelWords) that exactly fits.length lines
// show, line k passing the test fits[k] of its width: the whole title
// broken at its spaces, else its longest prefix of at least
// LABEL_MIN_CHARS characters plus "…", each line but the last holding
// whole words (so only the last line cuts a word, and nothing follows a
// cut word), and of breaks that show as much, the one with the longest
// lines first. Its lines, how many of the title's characters they show,
// and whether that is all of them; or null.
function breakTitle(title, fits) {
  const { words } = title;
  const last = fits.length - 1;
  const memo = new Map();
  // The best lines k to the last, from word i on.
  const from = (i, k) => {
    const key = i * fits.length + k;
    if (memo.has(key)) return memo.get(key);
    let best = null;
    if (k === last) {
      const line = lastLine(title, i, fits[k]);
      best = line && { ...line, lines: [line.text] };
    } else {
      // Line k may end before any word j up to `end`, leaving the rest a
      // word; a longer line is never narrower.
      let end = i + 1;
      while (end < words.length && fits[k](title.span(i, end))) end++;
      for (let j = end - 1; j > i; j--) {
        const rest = from(j, k + 1);
        if (rest && (!best || rest.count > best.count)) {
          const text = words.slice(i, j).join(" ");
          best = { ...rest, lines: [text, ...rest.lines] };
        }
      }
    }
    memo.set(key, best);
    return best;
  };
  const best = from(0, 0);
  if (!best || (!best.whole && best.count < LABEL_MIN_CHARS)) return null;
  return { lines: best.lines, count: best.count, whole: best.whole };
}

// The offsets of the middles of `count` lines `pitch` apart, about the
// label's middle, in reading order: in the label's own frame (y down, the
// glyph tops up), so the first line is on the side the tops point to.
function lineOffsets(count, pitch = LABEL_LINE_PX) {
  return Array.from({ length: count }, (_, k) => (k - (count - 1) / 2) * pitch);
}

// The angles a label of several lines is tried at across the wedge of
// `area`, at most LABEL_BLOCK_STEP_DEG apart, from the middle outward,
// each as `snap` takes it (see radialAngle and arcAngle): a function that
// finds them once, when first asked.
function blockAngles(area, snap) {
  let angles = null;
  return () => {
    if (angles) return angles;
    const width = area.a1 - area.a0;
    const count = width > 0 ? Math.ceil(width / LABEL_BLOCK_STEP_DEG) : -1;
    const middle = area.a0 + width / 2;
    const spread = Array.from(
      { length: count + 1 },
      (_, k) => area.a0 + (width * k) / count
    ).sort((a, b) => Math.abs(a - middle) - Math.abs(b - middle));
    angles = [...new Set(spread.map(snap))];
    return angles;
  };
}

// How far a radial line's middle moves inward, off the radius `mid` (the
// ring's middle radius), so that the distances from the dial's center its
// box covers (`half` either side along the radius, from t0 to t1 across
// it) center on `mid`: a line off the radius reaches further at its far
// corners than along it.
function centeringShift(mid, half, t0, t1) {
  const far = Math.max(Math.abs(t0), Math.abs(t1));
  const near = t0 <= 0 && t1 >= 0 ? 0 : Math.min(Math.abs(t0), Math.abs(t1));
  let middle = mid;
  for (let round = 0; round < 4; round++) {
    const outer = Math.hypot(middle + half, far) - (middle + half);
    const inner = Math.hypot(middle - half, near) - (middle - half);
    middle = mid - (outer + inner) / 2;
  }
  return mid - middle;
}

// The tests of the widths of radial lines (see breakTitle) whose rooms,
// at offsets `across` from the radius, are `halves` either side of the
// ring's middle radius `mid`: each line's text, moved inward to center its
// distances from the dial's center (see centeringShift), stays inside.
function radialFits(mid, halves, across) {
  return halves.map((h, k) => {
    const [t0, t1] = [
      across[k] - LABEL_LINE_PX / 2,
      across[k] + LABEL_LINE_PX / 2,
    ];
    return (width) => width / 2 + centeringShift(mid, width / 2, t0, t1) <= h;
  });
}

// A radial label of 2 to LABEL_MAX_LINES lines side by side, each along
// the radius at one angle, LABEL_LINE_PX apart about it and centered on
// the ring's middle radius (see centeringShift), tried at angles across
// the wedge of `area` from its middle outward. Of those showing more than
// `floor` of `title`'s characters (see breakTitle), the fewest lines that
// show the most, at the angle nearest the middle; or null. `across` holds
// each line's offset across the radius (along n).
function radialBlock(area, title, floor) {
  const angles = blockAngles(area, radialAngle);
  // The room of a line at each angle and offset, found once.
  const rooms = new Map();
  const roomAt = (at, t) => {
    const key = `${at} ${t}`;
    if (!rooms.has(key)) {
      const ends = [t - LABEL_LINE_PX / 2, t + LABEL_LINE_PX / 2];
      rooms.set(key, slotHalfRoom(area, at, ...ends));
    }
    return rooms.get(key);
  };
  const most = Math.min(LABEL_MAX_LINES, title.words.length);
  let best = null;
  for (let n = 2; n <= most; n++) {
    const offsets = lineOffsets(n);
    // The ring alone (radialHalfRoom without the wedge) bounds each line's
    // room, the more the further it lies off the radius, and so bounds
    // what any angle shows.
    const ring = offsets.map((y) => {
      const far = Math.abs(y) + LABEL_LINE_PX / 2;
      const outer = area.outer * area.outer - far * far;
      return outer > 0
        ? Math.min(area.mid - area.inner, Math.sqrt(outer) - area.mid)
        : -Infinity;
    });
    if (!ring.every((h) => h >= 0)) break;
    const bound = breakTitle(title, radialFits(area.mid, ring, offsets));
    if (!bound || bound.count <= (best ? best.count : floor)) continue;
    const tried = new Set();
    let room = false;
    for (const at of angles()) {
      const across = offsets.map((y) => (at < 180 ? y : -y));
      const halves = across.map((t) => roomAt(at, t));
      if (!halves.every((h) => h >= 0)) continue;
      room = true;
      // Angles alike for the lines (most of a wide wedge) are tried once.
      const key = `${at < 180} ${halves.join(" ")}`;
      if (tried.has(key)) continue;
      tried.add(key);
      const shown = breakTitle(title, radialFits(area.mid, halves, across));
      if (shown && shown.count > (best ? best.count : floor)) {
        best = { ...shown, at, across };
        if (best.count >= bound.count) break;
      }
    }
    if (!room || (best && best.whole)) break;
  }
  return best;
}

// The layout of a radialBlock: a box per line (see radialLineBox).
function radialBlockLayout(center, area, block, widthOf) {
  return {
    orientation: "radial",
    lines: block.lines.map((text, k) => {
      const width = widthOf(text);
      const t = block.across[k];
      const shift = centeringShift(
        area.mid,
        width / 2,
        t - LABEL_LINE_PX / 2,
        t + LABEL_LINE_PX / 2
      );
      const y = block.at < 180 ? t : -t;
      return radialLineBox(center, block.at, text, width, area.mid - shift, y);
    }),
  };
}

// Half the angle an arc line centered at `at` may span within `runs` (see
// arcRuns): to the nearer end of the run holding `at`, at most half of
// ARC_MAX_DEG; 0 when no run holds it.
function arcHalfSpan(runs, at) {
  for (const [from, to] of runs) {
    if (from <= at && at <= to) {
      return Math.min(at - from, to - at, ARC_MAX_DEG / 2);
    }
  }
  return 0;
}

// The room of an arc line on the circle of `radius` spanning at most
// `half` degrees either side of its middle: that arc's length.
const arcLineRoom = (radius, half) => toRadians(2 * half) * radius;

// The tests of the widths of lines (see breakTitle) with `rooms`.
function roomFits(rooms) {
  return rooms.map((room) => (width) => width + LABEL_SLACK_PX <= room);
}

// The tests of the widths of arc lines (see breakTitle) on circles of
// `radii`, each spanning at most twice its angle in `halves`.
function arcFits(radii, halves) {
  return roomFits(radii.map((r, k) => arcLineRoom(r, halves[k])));
}

// Whether `rooms` has at least as much room as `than` on every line.
const roomsCover = (rooms, than) => rooms.every((x, k) => x >= than[k]);

// Of `items`, those that no other one is as good as in every way
// (`asGood(b, a)`); of items alike, the first.
function frontier(items, asGood) {
  return items.filter(
    (a, k) =>
      !items.some((b, m) => m !== k && asGood(b, a) && (m < k || !asGood(a, b)))
  );
}

// The distances D that arcBlock places `count` arc lines' outermost and
// innermost circles at, mid + D and mid - D about the ring's middle
// radius: from LABEL_LINE_PX apart for each pair of lines, ARC_LATTICE_PX
// further at a time, while both line boxes stay ARC_CLEAR_PX inside the
// ring.
function arcSeparations(area, count) {
  const separations = [];
  for (let k = 0; ; k++) {
    const d = ((count - 1) * LABEL_LINE_PX) / 2 + k * ARC_LATTICE_PX;
    const reach = d + LABEL_LINE_PX / 2 + ARC_CLEAR_PX;
    if (area.mid - reach < area.inner || area.mid + reach > area.outer) {
      return separations;
    }
    separations.push(d);
  }
}

// The arrangements of `count` arc lines from the circle of radius `top` in
// that arcBlock tries at one angle, outermost first: line j on the circle
// LABEL_LINE_PX inside line j - 1's, then `shift` ARC_LATTICE_PX further
// in, the shifts never shrinking from line to line, 0 for the outermost
// and `steps` for the innermost. So no two lines overlap, and the
// innermost circle is fixed. `roomOf(r)` is the room on the circle of
// radius r at that angle; `mostFrom(j, i)` bounds line j's at shift i or
// more. Each arrangement is its circles and their rooms. One with at least
// as much room on every circle is kept for every arrangement there is: a
// line further in only when it has more room than at every shift between
// it and the line before's, and a start of an arrangement only when no
// other with its last line no further in has as much room on every line.
// With `free` false (nothing to avoid but the wedge's edges and cuts, so
// no circle has less room than a circle inside it; see arcRuns), that is
// the lines packed LABEL_LINE_PX apart from the outermost alone.
function arcArrangements(count, top, steps, roomOf, mostFrom, free) {
  const radiusOf = (j, i) => top - j * LABEL_LINE_PX - i * ARC_LATTICE_PX;
  const bottom = radiusOf(count - 1, steps);
  if (!free) {
    const radii = Array.from({ length: count }, (_, j) =>
      j === count - 1 ? bottom : radiusOf(j, 0)
    );
    const rooms = radii.map(roomOf);
    return rooms.every((room) => room > 0) ? [{ radii, rooms }] : [];
  }
  const [outer, inner] = [roomOf(top), roomOf(bottom)];
  if (!(outer > 0 && inner > 0)) return [];
  let starts = [{ shift: 0, radii: [top], rooms: [outer] }];
  for (let j = 1; j < count - 1; j++) {
    const next = [];
    for (const { shift, radii, rooms } of starts) {
      let most = 0;
      for (let i = shift; i <= steps && mostFrom(j, i) > most; i++) {
        const r = radiusOf(j, i);
        const room = roomOf(r);
        if (room > most) {
          most = room;
          next.push({
            shift: i,
            radii: [...radii, r],
            rooms: [...rooms, room],
          });
        }
      }
    }
    starts = frontier(
      next,
      (b, a) => b.shift <= a.shift && roomsCover(b.rooms, a.rooms)
    );
  }
  return frontier(
    starts.map(({ radii, rooms }) => ({
      radii: [...radii, bottom],
      rooms: [...rooms, inner],
    })),
    (b, a) => roomsCover(b.rooms, a.rooms)
  );
}

// The distances apart that arcBlock tries `count` arc lines at in `area`:
// LABEL_LINE_PX, then ARC_SPREAD_STEP_PX more at a time, while the
// outermost and innermost line boxes, about the ring's middle radius,
// stay ARC_CLEAR_PX inside the ring. Spread apart, the outer lines grow
// longer and the inner ones shorter.
function arcPitches(area, count) {
  const pitches = [];
  for (let pitch = LABEL_LINE_PX; ; pitch += ARC_SPREAD_STEP_PX) {
    const reach = ((count - 1) / 2) * pitch + LABEL_LINE_PX / 2 + ARC_CLEAR_PX;
    if (area.mid - reach < area.inner || area.mid + reach > area.outer) {
      return pitches;
    }
    pitches.push(pitch);
  }
}

// An arc label of 2 to LABEL_MAX_LINES lines on concentric circles whose
// outermost and innermost center on the ring's middle radius, the first
// line on the side the glyph tops point to, each centered on one angle and
// within the run of angles at which its line box lies in `area` (see
// arcRuns), tried at angles across the wedge from its middle outward. Of
// those showing more than `floor` of `title`'s characters (see
// breakTitle), the fewest lines that show the most; or null. For each
// number of lines, the circles are first evenly apart (see arcPitches),
// closest together first. Unless that shows the whole title, three or
// more lines are then also placed on any circles of a lattice
// ARC_LATTICE_PX fine (see arcSeparations and arcArrangements), where a
// line between the outermost and innermost may sit off even spacing
// (only those two are bound, through the radial midpoint);
// the label takes them only when they show more.
function arcBlock(area, title, floor) {
  const angles = blockAngles(area, arcAngle);
  const runs = new Map();
  const runsAt = (radius) => {
    if (!runs.has(radius)) runs.set(radius, arcRuns(area, radius));
    return runs.get(radius);
  };
  // The most a line on the circle of `radius` spans either side of its
  // middle, at any angle.
  const widest = (radius) =>
    Math.max(
      0,
      ...runsAt(radius).map(([from, to]) =>
        Math.min((to - from) / 2, ARC_MAX_DEG / 2)
      )
    );
  const most = Math.min(LABEL_MAX_LINES, title.words.length);
  // Whether the wedge's angles lie on the lower half, the upper or both.
  let sidesFound = null;
  const sides = () =>
    (sidesFound = sidesFound || [...new Set(angles().map(isLowerHalf))]);
  // Lines whose spans lie within those tried at another angle show no
  // more (breakTitle shows no less in longer lines), so they are skipped.
  const within = (a, b) =>
    a.lower === b.lower && a.halves.every((h, k) => h <= b.halves[k]);
  let best = null;
  let lattice = null;
  for (let n = 2; n <= most && !(best && best.whole); n++) {
    const pitches = arcPitches(area, n);
    if (pitches.length === 0) break;
    for (const pitch of pitches) {
      const offsets = lineOffsets(n, pitch);
      // Outermost first where the tops point away from the center.
      const radiiOf = (lower) =>
        offsets.map((y) => area.mid + (lower ? y : -y));
      // Each line's widest span on its circle bounds what any angle on
      // that half shows.
      let bound = null;
      for (const lower of sides()) {
        const radii = radiiOf(lower);
        const upper = breakTitle(title, arcFits(radii, radii.map(widest)));
        if (upper && !(bound && bound.count >= upper.count)) bound = upper;
      }
      if (!bound || bound.count <= (best ? best.count : floor)) continue;
      const radiiOn = [radiiOf(false), radiiOf(true)];
      // The spans tried, none within another.
      let tried = [];
      for (const at of angles()) {
        const lower = isLowerHalf(at);
        const radii = radiiOn[+lower];
        const halves = radii.map((r) => arcHalfSpan(runsAt(r), at));
        if (!halves.every((h) => h > 0)) continue;
        const here = { lower, halves };
        if (tried.some((seen) => within(here, seen))) continue;
        tried = [...tried.filter((seen) => !within(seen, here)), here];
        const shown = breakTitle(title, arcFits(radii, halves));
        if (shown && shown.count > (best ? best.count : floor)) {
          best = { ...shown, at, radii, halves };
          if (best.count >= bound.count) break;
        }
      }
      if (best && best.whole) break;
    }
    if (n >= 3 && !(best && best.whole)) {
      lattice = lattice || arcLatticeRooms(area, angles, runsAt);
      best = arcLatticeBlock(area, title, n, best, floor, angles, lattice);
    }
  }
  return best;
}

// The room (see arcLineRoom) on each circle of arcBlock's lattice (the
// ring's middle radius, ARC_LATTICE_PX in or out at a time) at each of its
// angles, found once per angle, as the lattice tries each circle at each
// angle for many arrangements: `room(r, k)` for the circle of radius r and
// the k-th angle. `covered(k)` tells whether a nearer angle on the same
// half (one of the last ARC_COVER_ANGLES not covered) has at least as much
// room on every circle, so no arrangement shows more at the k-th; ask it
// of the angles in order. `angles` and `runsAt` are arcBlock's.
function arcLatticeRooms(area, angles, runsAt) {
  const below = Math.ceil((area.mid - area.inner) / ARC_LATTICE_PX);
  const count = below + Math.ceil((area.outer - area.mid) / ARC_LATTICE_PX) + 1;
  const rows = new Map();
  const row = (k) => {
    if (!rows.has(k)) {
      const at = angles()[k];
      const rooms = new Float64Array(count);
      for (let i = 0; i < count; i++) {
        const r = area.mid + (i - below) * ARC_LATTICE_PX;
        rooms[i] = arcLineRoom(r, arcHalfSpan(runsAt(r), at));
      }
      rows.set(k, rooms);
    }
    return rows.get(k);
  };
  const uncovered = [];
  const covers = new Map();
  return {
    room: (r, k) => row(k)[Math.round((r - area.mid) / ARC_LATTICE_PX) + below],
    covered: (k) => {
      if (!covers.has(k)) {
        const [rooms, lower] = [row(k), isLowerHalf(angles()[k])];
        const covered = uncovered.some(
          (j) =>
            isLowerHalf(angles()[j]) === lower &&
            rooms.every((room, i) => room <= rows.get(j)[i])
        );
        if (!covered) {
          uncovered.push(k);
          if (uncovered.length > ARC_COVER_ANGLES) uncovered.shift();
        }
        covers.set(k, covered);
      }
      return covers.get(k);
    },
    runsAt,
  };
}

// arcBlock's `count` lines on the lattice (see arcSeparations and
// arcArrangements) when they show more of `title` than `best` (or than
// `floor` without one), the fewest circles apart first, then at the angle
// nearest the middle; else `best`. `angles` is arcBlock's, and `lattice`
// its arcLatticeRooms.
function arcLatticeBlock(area, title, count, best, floor, angles, lattice) {
  const { runsAt } = lattice;
  const roomMost = (radius) =>
    Math.max(
      0,
      ...runsAt(radius).map(([from, to]) =>
        arcLineRoom(radius, Math.min((to - from) / 2, ARC_MAX_DEG / 2))
      )
    );
  const sides = [...new Set(angles().map(isLowerHalf))];
  const shownMost = () => (best ? best.count : floor);
  for (const d of arcSeparations(area, count)) {
    const top = area.mid + d;
    const steps = Math.round(
      (2 * d - (count - 1) * LABEL_LINE_PX) / ARC_LATTICE_PX
    );
    // The most room line j has at shift i or more, at any angle, and so
    // the most each line has.
    const mostAt = Array.from({ length: count }, (_, j) => {
      const at = new Float64Array(steps + 2);
      for (let i = steps; i >= 0; i--) {
        const r = top - j * LABEL_LINE_PX - i * ARC_LATTICE_PX;
        at[i] = Math.max(at[i + 1], roomMost(r));
      }
      return at;
    });
    const most = mostAt.map((at, j) =>
      j === 0 ? roomMost(top) : j === count - 1 ? at[steps] : at[0]
    );
    let bound = null;
    for (const lower of sides) {
      const rooms = lower ? [...most].reverse() : most;
      const upper = breakTitle(title, roomFits(rooms));
      if (upper && !(bound && bound.count >= upper.count)) bound = upper;
    }
    if (!bound || bound.count <= shownMost()) continue;
    // The rooms tried, none within another's.
    let tried = [];
    for (const [k, at] of angles().entries()) {
      if (lattice.covered(k)) continue;
      const lower = isLowerHalf(at);
      const roomOf = (r) => lattice.room(r, k);
      const mostFrom = (j, i) => mostAt[j][i];
      let done = false;
      const arrangements = arcArrangements(
        count,
        top,
        steps,
        roomOf,
        mostFrom,
        area.exclusions.length > 0
      );
      for (const placed of arrangements) {
        // Outermost first where the tops point away from the center.
        const radii = lower ? [...placed.radii].reverse() : placed.radii;
        const here = {
          lower,
          rooms: lower ? [...placed.rooms].reverse() : placed.rooms,
        };
        const within = (seen) =>
          seen.lower === here.lower && roomsCover(seen.rooms, here.rooms);
        if (tried.some(within)) continue;
        tried = [
          ...tried.filter(
            (seen) =>
              !(seen.lower === here.lower && roomsCover(here.rooms, seen.rooms))
          ),
          here,
        ];
        const shown = breakTitle(title, roomFits(here.rooms));
        if (shown && shown.count > shownMost()) {
          const halves = radii.map((r) => arcHalfSpan(runsAt(r), at));
          best = { ...shown, at, radii, halves };
          done = best.count >= bound.count;
          if (done) break;
        }
      }
      if (done) break;
    }
    if (best && best.whole) break;
  }
  return best;
}

// The layout of an arcBlock: a track per line (see arcTrack), each
// centered on the label's angle. `id` names the tracks.
function arcBlockLayout(center, block, id) {
  const lower = isLowerHalf(block.at);
  return {
    orientation: "arc",
    lines: block.lines.map((text, k) => ({
      text,
      id: `${id}-${k}`,
      path: arcTrack(center, block.radii[k], block.at, block.halves[k], lower),
    })),
  };
}

// A wedge's label: its title's best text along the radius (radialLabel,
// else radialBlock) and along the arc (arcLabel, else arcBlock), each on
// as few lines as show the most of it. An arc label when the arc shows
// more of the title than the radius does, else a radial label (see
// radialLayout, radialBlockLayout, arcLayout and arcBlockLayout), or null
// when neither shows anything. `trackId` names an arc label's tracks.
function labelLayout(
  center,
  ring,
  shape,
  exclusions,
  summary,
  widthOf,
  trackId
) {
  const text = labelTitle(summary);
  if (text === "") return null;
  const area = labelArea(ring, shape, exclusions);
  const title = labelWords(text, widthOf);
  const radialOne = radialLabel(area, text, widthOf);
  const radial =
    radialOne && radialOne.whole
      ? radialOne
      : radialBlock(area, title, radialOne ? radialOne.count : 0) || radialOne;
  const shown = radial ? radial.count : 0;
  // The arc shows no more than the whole title, and a tie stays radial.
  if (!(radial && radial.whole)) {
    const arcOne = arcLabel(area, text, widthOf);
    const arc =
      arcOne && arcOne.whole
        ? arcOne
        : arcBlock(area, title, Math.max(shown, arcOne ? arcOne.count : 0)) ||
          arcOne;
    if (arc && arc.count > shown) {
      return arc.lines
        ? arcBlockLayout(center, arc, trackId)
        : arcLayout(center, area, arc, `${trackId}-0`);
    }
  }
  if (!radial) return null;
  return radial.lines
    ? radialBlockLayout(center, area, radial, widthOf)
    : radialLayout(center, area, radial);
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

// A box at angle `degrees` on the dial, turned with it: `depth` px along the
// radius, its outer side `outer` px off the dial's center, and across the
// radius between `start` and `end` px off the radial at `degrees` (later round
// the dial is positive), as four corners relative to the dial's center (x
// right, y down).
function dialBox(outer, start, end, depth, degrees) {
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

// A box in the gutter of a dial `size` across (see dialBox), starting
// EDGE_ICON_INSET_PX in off the dial's edge.
const gutterBox = (size, start, end, depth, degrees) =>
  dialBox(size / 2 - EDGE_ICON_INSET_PX, start, end, depth, degrees);

// The box of an edge icon `px` across, at angle `degrees` on a dial `size`
// across: its own square in the gutter (see gutterBox), centered on the
// radial at `degrees`.
const edgeIconBox = (size, px, degrees) =>
  gutterBox(size, -px / 2, px / 2, px, degrees);

// Whether an icon is turned a half turn in place, so that its top points
// toward the dial's center and it does not show upside down on the lower half
// of the dial: when its `anchor` is after 06:00 and before 18:00. The anchor
// of an icon in the gutter is the angle of the time it marks (for a travel
// icon, see trips), which an icon moved off another one no longer sits at.
// That of a travel icon in its wedge is the wedge's middle angle.
const isTurned = (anchor) => anchor > 90 && anchor < 270;

// The style that turns the glyph of an icon anchored at `anchor`. The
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
// each { trip, angle, box }: a box WEDGE_ICON_PX across at the middle angle of
// the wedge, WEDGE_ICON_INSET_PX inside its outer edge. A trip gets one when
// the box is WEDGE_ICON_CLEAR_PX or more from both sides of its wedge and
// overlaps no box of a trip before it, by leave time.
function layoutWedgeIcons(trips, size) {
  const [band] = ringBands(size, 1);
  const outer = band.outer - WEDGE_ICON_INSET_PX;
  const half = WEDGE_ICON_PX / 2;
  const icons = [];
  for (const trip of [...trips].sort(byLeaveTime)) {
    const angle = (trip.a0 + trip.a1) / 2;
    const box = dialBox(outer, -half, half, WEDGE_ICON_PX, angle);
    const fits = [trip.a0, trip.a1].every((at) => {
      const side = [polar(0, band.inner, at), polar(0, band.outer, at)];
      return boxGap(box, side) >= WEDGE_ICON_CLEAR_PX;
    });
    if (fits && icons.every((icon) => boxGap(box, icon.box) > 0)) {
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

// The weather mark of a forecast hour that takes one (see isMarkHour):
// its `angle` (the hour's start), its `icon` (see WEATHER_CONDITIONS), its
// temperature `text` (null when the temperature is missing, which leaves
// the icon alone), whose width `widthOf` measures, and its read-out
// `line`. The icon and the temperature sit side by side along the gutter,
// `width` px in all, and the pair is `shift` px later round the dial than
// centered on the radial at `angle`: then the mean of the icon's center
// and the temperature's center, the mark's position, is at `angle`. The
// pair turns as one (see isTurned); in a turned pair the temperature comes
// first, and the shift is earlier.
function weatherMark(hour, widthOf) {
  const at = new Date(hour.start);
  const angle = angleOf(at);
  const whole = hour.whole;
  const text = whole === null ? null : `${wholeText(whole)}°`;
  const textWidth = text === null ? 0 : widthOf(text);
  const offset = text === null ? 0 : (textWidth - WEATHER_ICON_PX) / 4;
  const known = WEATHER_CONDITIONS.get(hour.condition);
  return {
    angle,
    icon: known ? known.icon : GENERIC_WEATHER_ICON,
    text,
    line: markReadout(hour, at, whole),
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

// The mask of a dial-sized element (border-radius 50%) keeping only the
// ring between `outer` and `inner` pixels in off the dial's edge.
function ringMask(outer, inner) {
  return css`
    -webkit-mask: radial-gradient(
      closest-side,
      transparent calc(100% - ${inner}px),
      #000 calc(100% - ${inner}px),
      #000 calc(100% - ${outer}px),
      transparent calc(100% - ${outer}px)
    );
    mask: radial-gradient(
      closest-side,
      transparent calc(100% - ${inner}px),
      #000 calc(100% - ${inner}px),
      #000 calc(100% - ${outer}px),
      transparent calc(100% - ${outer}px)
    );
  `;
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

  // The tick marks and hour numerals. Each .marking runs across the dial
  // short of the gutter at both ends, so its tick (the outer 4 % of its
  // length, 2 % for a quarter tick) lies within the rim, and its numeral
  // starts NUMERAL_GAP_PX inward of the rim.
  markings() {
    let markers = [];
    let n = 0;
    for (let i = 0; i < 360; i += 15) {
      for (let j = 3.75; j < 15; j += 3.75) {
        markers.push(
          html`<div
            class="marking small"
            style="transform: rotate(${i + j}deg)"
          ></div>`
        );
      }
      markers.push(
        html`<div class="marking" style="transform: rotate(${i}deg)">
          <div style="padding-top: ${SKY_BAND_PX + NUMERAL_GAP_PX}px;">
            <div
              class="hour"
              style="transform-origin: center; transform: rotate(${-i}deg);"
            >
              ${n}
            </div>
          </div>
        </div>`
      );
      n++;
    }
    return markers;
  }

  clock() {
    const weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const hours = this.now.getHours();
    let dayOfWeek = this.now.getDay();
    let date = this.now.getDate();
    let hh = hours;
    let mm = this.now.getMinutes();
    mm = mm < 10 ? "0" + mm : mm;
    return html` <div class="wrapper">
      <div class="clock">
        <div class="clock-content">
          <h2 class="time">${hh}:${mm}</h2>
          <div class="day">${weekdays[dayOfWeek]} ${date}</div>
        </div>
      </div>
    </div>`;
  }

  // The red hour hand, from the dial's center out to the sky band's outer
  // edge: like the markings, it runs across the dial short of the gutter at
  // both ends, so it never paints over an edge icon there.
  hand() {
    return html`<div
      class="hand"
      style="transform: rotate(${angleOf(this.now)}deg)"
    ></div>`;
  }

  // The dial day's sun times as `sun.sun` gives them: `rise` and `set`,
  // plus `dawn` and `dusk` when both are valid and dawn < rise < set <
  // dusk (else null). Null altogether when the card sets `show_sun:
  // false`, or `sun.sun` is missing or lacks a valid `next_rising` or
  // `next_setting`. Read on every render, so the rim and the sun markers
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

  // The rim: the band just inside the gutter, in the day color from
  // sunrise to sunset and the night color from dusk to dawn, blending
  // between them across each twilight. Without a usable dawn and dusk it
  // switches between the two at sunrise and sunset. A conic gradient
  // (whose 0deg is the top of the dial, as 00:00 is) masked to a ring
  // SKY_BAND_PX wide, GUTTER_PX in from the dial's edge;
  // it renders first, so the ticks and everything else paint over it.
  // None without the sun times (see sky): the dial stays plain dark.
  rim(sky) {
    if (!sky) return null;
    const at = (date) => `${fixed(angleOf(date))}deg`;
    const stops = sky.dawn
      ? `${RIM_NIGHT} ${at(sky.dawn)}, ${RIM_DAY} ${at(sky.rise)} ` +
        `${at(sky.set)}, ${RIM_NIGHT} ${at(sky.dusk)}`
      : `${RIM_NIGHT} ${at(sky.rise)}, ${RIM_DAY} ${at(sky.rise)} ` +
        `${at(sky.set)}, ${RIM_NIGHT} ${at(sky.set)}`;
    return html`<div
      class="rim"
      style="background: conic-gradient(${stops})"
    ></div>`;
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

  // The weather band and the temperature and precipitation graphs in it (see
  // weatherFills), inward of the day/night stripe, when the dial day has a
  // forecast hour that has not ended; none otherwise, and the sky band is the
  // rim alone. They render after the rim, which the band's dark color hides,
  // and before the ticks, which paint over them. With `show_sun: false` they
  // keep their places beside a dark day/night stripe.
  weatherGraphs() {
    const hours = this.forecastHours();
    if (!hours.length) return null;
    const size = this.dialSize();
    const center = size / 2;
    const middle = center - GUTTER_PX - 2 * GRAPH_PX;
    const fill = ({ a0, a1, from, to, color }) => {
      const band = { inner: middle + from, outer: middle + to };
      return svg`<path
        d=${sectorPath(center, band, a0, a1)}
        fill=${color}
      ></path>`;
    };
    // One px further in than the rim, whose soft inner edge would else show.
    const rest = {
      a0: 0,
      a1: 360,
      from: -GRAPH_PX - 1,
      to: GRAPH_PX,
      color: hexColor(DIAL_DARK),
    };
    return html`<svg
      class="weather-graphs"
      viewBox="0 0 ${fixed(size)} ${fixed(size)}"
    >
      ${[rest, ...weatherFills(hours)].map(fill)}
    </svg>`;
  }

  // The sunrise and sunset markers: one each at the dial day's sunrise and
  // sunset, in the gutter outside the rim, clear of the rim, the numerals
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

  // One wedge per trip, beneath the events. Hovering over a wedge lists
  // every trip whose wedge meets it (see windowsMeet), its own included,
  // and pressing it shows that list below the dial.
  transitWedges(trips, center, band) {
    return trips.map((trip) => {
      const lines = tripLines(trips.filter((t) => windowsMeet(trip, t)));
      return svg`<path
        class="event transit ${trip.past ? "past" : ""}"
        d=${sectorPath(center, band, trip.a0, trip.a1)}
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
  // those in their wedges (see layoutWedgeIcons), dimmed with the wedge once
  // the trip is past, and those in the gutter (see layoutTravelIcons), each
  // turned by the anchor of its earliest trip, the first in its `trips`.
  travelIcons(inWedges, inGutter) {
    return [
      ...inWedges.map(({ trip, angle }) =>
        this.travelIcon(
          [trip],
          angle,
          angle,
          trip.past ? "in-wedge past" : "in-wedge"
        )
      ),
      ...inGutter.map(({ trips, angle }) =>
        this.travelIcon(trips, angle, trips[0].anchor, "")
      ),
    ];
  }

  // The travel icon of `trips` at `angle`, turned by `anchor` (see isTurned).
  // It shows its trip's mode icon, or for a merged icon the mode its trips
  // share (else the generic icon). Hovering over it lists its trips, and
  // pressing it shows them below the dial.
  travelIcon(trips, angle, anchor, place) {
    const name = sharedIcon(trips);
    const lines = tripLines(trips);
    const text = lines.join("\n");
    return html`<div
      class="travel-icon ${place}"
      style="transform: rotate(${angle}deg)"
    >
      <div
        class="travel-glyph"
        style=${turnStyle(anchor)}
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
    const meter = this.textMeter("weather-temp", MARK_FONT_PX);
    let marks;
    try {
      marks = hours.map((hour) => weatherMark(hour, meter.widthOf));
    } finally {
      meter.remove();
    }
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

  // Widths of text as the page lays it out in a `spanClass` span (whose
  // font is `fontPx` high): a hidden span of that class in the card, inside
  // a holder of class `holderClass` (for a label, the event's state: an
  // event in progress has a bold label), measures each string once per
  // render; remove() takes the spans out again. Where nothing is laid out
  // (the card not in the page), widths are estimated. While fonts are
  // still loading, the card renders again once they are in.
  textMeter(spanClass, fontPx) {
    const root =
      this.isConnected && typeof document !== "undefined"
        ? this.renderRoot
        : null;
    const spans = new Map();
    const widths = new Map();
    const spanFor = (holderClass) => {
      if (!spans.has(holderClass)) {
        const holder = document.createElement("span");
        holder.className = holderClass;
        const span = document.createElement("span");
        span.className = spanClass;
        span.setAttribute(
          "style",
          "position: absolute; left: 0; top: 0; visibility: hidden; " +
            "width: auto; height: auto; overflow: visible;"
        );
        holder.append(span);
        root.appendChild(holder);
        spans.set(holderClass, span);
      }
      return spans.get(holderClass);
    };
    const fonts = root ? document.fonts : null;
    if (fonts && fonts.status === "loading" && !this._fontsPending) {
      this._fontsPending = fonts.ready.then(() => {
        this._fontsPending = undefined;
        this.requestUpdate();
      });
    }
    const estimate = (text) =>
      graphemes(text).length * fontPx * TEXT_EM_ESTIMATE;
    return {
      widthOf: (text, holderClass = "") => {
        const key = `${holderClass}\n${text}`;
        if (!widths.has(key)) {
          let width = 0;
          if (root) {
            const span = spanFor(holderClass);
            span.textContent = text;
            width = span.getBoundingClientRect().width;
          }
          widths.set(
            key,
            Number.isFinite(width) && width > 0 ? width : estimate(text)
          );
        }
        return widths.get(key);
      },
      remove: () => {
        for (const span of spans.values()) span.parentNode.remove();
      },
    };
  }

  // A wedge, or a bar for a zero-duration event. `exclusions` are what its
  // label keeps clear of besides its own arrowhead (see rings). `trackId`
  // names the track of an arc label, unique in the card.
  eventWedge(event, center, ring, shape, exclusions, widthOf, trackId) {
    const fill = EVENT_PALETTE[event.paletteIndex];
    const pick = () => this.select([event.summary]);
    if (shape.kind === "pin") {
      return svg`<g
        class="event ${this.eventState(event)}"
        data-ring=${event.ring}
        style="--event-fill: ${fill}"
        @click=${pick}
      ><title>${event.summary}</title><path
        d=${pinPath(center, shape)}
      ></path></g>`;
    }
    const band = wedgeBand(ring, shape);
    const continues = event.end >= this.tomorrow;
    // The arrowhead keeps inside the wedge's edges at its innermost point.
    const arrow = edgesAt(
      shape,
      (band.inner + band.outer) / 2 - arrowHalf(band)
    );
    const avoid = continues
      ? [
          ...exclusions,
          polygonExclusion(
            continuationCorners(band, ...arrow).map(([r, degrees]) =>
              polar(0, r, degrees)
            )
          ),
        ]
      : exclusions;
    const state = this.eventState(event);
    const label = labelLayout(
      center,
      ring,
      shape,
      avoid,
      event.summary,
      (text) => widthOf(text, state),
      trackId
    );
    return svg`<g
      class="event ${state}"
      data-ring=${event.ring}
      style="--event-fill: ${fill}"
      @click=${pick}
    ><title>${event.summary}</title><path
      d=${wedgePath(center, band, shape)}
    ></path>${
      continues
        ? svg`<path
            class="continues"
            d=${continuationPath(center, band, ...arrow)}
          ></path>`
        : ""
    }${label ? this.eventLabel(label, event.summary) : ""}</g>`;
  }

  // A wedge's label (see labelLayout), one element per line in reading
  // order. An arc line is SVG text on its track, which sits in <defs> so
  // that it paints nothing; a radial line is a line of HTML in a turned
  // box.
  eventLabel(label, summary) {
    if (label.orientation === "arc") {
      return label.lines.map(
        ({ id, path, text }) => svg`<defs><path id=${id} d=${path}></path></defs
          ><text
            class="label-arc"
            text-anchor="middle"
            dominant-baseline="central"
          ><textPath href=${`#${id}`} startOffset="50%">${text}</textPath></text>`
      );
    }
    return label.lines.map(
      (line) => svg`<foreignObject
        x=${fixed(line.x)}
        y=${fixed(line.y)}
        width=${fixed(line.width)}
        height=${fixed(line.height)}
        transform=${line.transform}
      ><div class="label" title=${summary}>${line.text}</div></foreignObject>`
    );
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
    const markAngles = spreadMarks(
      stretches.map((stretch) => {
        const [a0, a1] = this.span(stretch.start, stretch.end);
        return (a0 + a1) / 2;
      }),
      innermost
    );
    // What labels keep clear of, ring by ring: the travel icons in the
    // wedges (in each ring that reaches out to them), the "+N" marks
    // (innermost ring) and the bars.
    const iconInner = band.outer - WEDGE_ICON_INSET_PX - WEDGE_ICON_PX;
    const icons = wedgeIcons.map(({ box }) => polygonExclusion(box));
    const avoid = bands.map(({ outer }, ring) => [
      ...(outer > iconInner ? icons : []),
      ...(ring === RING_CAP - 1
        ? markAngles.map((at) => markExclusion(at, innermost))
        : []),
    ]);
    for (const shape of shapes.values()) {
      if (shape.kind !== "pin") continue;
      avoid[shape.event.ring].push(polygonExclusion(pinCorners(0, shape)));
    }
    const meter = this.textMeter("label", LABEL_FONT_PX);
    const draw = (event) =>
      this.eventWedge(
        event,
        center,
        bands[event.ring],
        shapes.get(event),
        // An icon lies inside its trip's wedge, so only one whose trip meets
        // the event's wedge can be in the way of its label.
        avoid[event.ring].filter((shape) => {
          const icon = wedgeIcons[icons.indexOf(shape)];
          return !icon || windowsMeet(icon.trip, shapes.get(event));
        }),
        meter.widthOf,
        `label-track-${wedges.indexOf(event)}`
      );
    // Transit lies beneath the events. Zero-duration marks go after the
    // wedges and "+N" marks last, so each stays on top of (and reachable
    // over) whatever it touches.
    try {
      return html`<svg
        class="rings"
        viewBox="0 0 ${fixed(size)} ${fixed(size)}"
      >
        ${this.transitWedges(trips, center, band)}
        ${wedges.filter((event) => !isZeroDuration(event)).map(draw)}
        ${wedges.filter(isZeroDuration).map(draw)}
        ${stretches.map((stretch, k) =>
          this.overflowMark(stretch, markAngles[k], center, innermost)
        )}
      </svg>`;
    } finally {
      meter.remove();
    }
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
        --dark: #252526;
        --lightblue: #58afe4;
        --red: red;
        --transit: #d68f3a;
        --sun: #ffe066;
        --travel: #ffe4c4;
        --alarm: #a8dcff;
        --weather: #eeeeee;
      }
      .rings,
      .weather-graphs {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
      }
      .weather-graphs {
        pointer-events: none;
      }
      .event {
        fill: var(--event-fill);
        cursor: pointer;
      }
      .event.transit {
        fill: var(--transit);
        opacity: 0.7;
      }
      .event.transit.past {
        opacity: 0.35;
      }
      .event.upcoming {
        opacity: 0.8;
      }
      .event.active {
        opacity: 0.95;
        filter: drop-shadow(0 0 4px white);
      }
      .event.past:not(.transit) {
        opacity: 0.5;
      }
      .continues {
        fill: var(--event-fill);
        stroke: white;
        stroke-width: 1.5;
        stroke-linejoin: round;
      }
      .label {
        width: 100%;
        height: 100%;
        box-sizing: border-box;
        color: white;
        font-size: ${LABEL_FONT_PX}px;
        line-height: ${LABEL_LINE_PX}px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .label-arc {
        fill: white;
        font-size: ${LABEL_FONT_PX}px;
      }
      .overflow-mark {
        cursor: pointer;
      }
      .overflow-mark circle {
        fill: var(--dark);
        stroke: white;
        stroke-width: 1;
      }
      .overflow-mark text {
        fill: white;
        font-size: 10px;
        font-weight: bold;
      }
      .wrapper {
        display: block;
        position: absolute;
        aspect-ratio: 1/1;
        width: 80px;
        height: 80px;
        z-index: 3;
        border-radius: 50%;
        background-color: var(--lightblue);
        border: 5px solid var(--dark);
        pointer-events: none;
      }
      .outer-clock {
        max-width: 380px;
        aspect-ratio: 1/1;
        margin: 0 auto;
        background: var(--dark);
        position: relative;
        display: grid;
        place-items: center;
        border-radius: 50%;
        overflow: hidden;
      }
      .full-day-event {
        padding: 2px 10px;
        border-radius: 6px;
        background-color: var(--lightblue);
        border: 1px solid white;
        position: absolute;
        top: 30%;
        display: flex;
        justify-content: center;
        color: white;
        z-index: 1;
        pointer-events: none;
      }
      .marking {
        height: calc(100% - ${2 * GUTTER_PX}px);
        color: white;
        width: 4px;
        position: absolute;
        display: flex;
        justify-content: center;
        left: calc(50% - 2px);
        pointer-events: none;
        background-image: linear-gradient(
          to top,
          transparent 0% 96%,
          #eee 96% 100%
        );
      }
      .marking.small {
        width: 2px;
        background-image: linear-gradient(
          to top,
          transparent 0% 98%,
          #ccc 98% 100%
        );
      }
      .hand {
        background-image: linear-gradient(
          to top,
          transparent 0 50%,
          var(--red) 50% 100%
        );
        position: absolute;
        width: 2px;
        z-index: 2;
        height: calc(100% - ${2 * GUTTER_PX}px);
        pointer-events: none;
      }
      .rim {
        position: absolute;
        inset: 0;
        border-radius: 50%;
        pointer-events: none;
        ${ringMask(GUTTER_PX, GUTTER_PX + SKY_BAND_PX)}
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
        margin-top: ${NUMERAL_CLEARANCE_PX + WEDGE_ICON_INSET_PX}px;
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
        white-space: nowrap;
      }
      .clock {
        display: grid;
        height: 100%;
        place-items: center;
      }
      .clock-content {
        text-align: center;
      }
      .hour {
        font-size: 16px;
      }
      .time {
        font-size: 16px;
        font-weight: 900;
        margin: 0px;
      }
      .day {
        font-size: 13px;
        font-weight: 900;
        margin: 0px;
      }
      .active {
        font-weight: bold;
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
            ${this.rim(sky)} ${this.weatherGraphs()} ${this.markings()}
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
