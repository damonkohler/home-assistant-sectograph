// Browser fixture render for the sectograph card.
//
// The offline harness (tests/sectograph_card_runtime.py) cannot measure
// layout, so this module runs inside a browser page and checks the card's
// geometry there, on the fixtures of tests/sectograph_card_fixtures.py.
//
// Self-contained: no imports. It exports `run(options)`, which
//   1. checks the page runs in Europe/Berlin and can rasterize HTML;
//   2. registers `options.cardSource` (the text of sectograph-card.js)
//      under a fresh candidate tag, with its Lit import pointed at
//      `options.litUrl`, so a `sectograph-card` the page already holds is
//      untouched;
//   3. per fixture: freezes `Date` at the fixture's instant, mounts a card
//      whose fake `hass` answers `callWS` with the fixture's events, and
//      measures it;
//   4. returns a JSON-ready object: per fixture, per named check, a status
//      ("pass", "fail" or "not exercised") and details.
//
// Fixtures come from tests/sectograph_fixture_render.py, which builds them
// from tests/sectograph_card_fixtures.py with the expected placement.
//
// How "covers" is measured: never from bounding boxes or hit-testing. Each
// element of interest is rendered in isolation (everything else
// `visibility: hidden`) by serializing the dial into an SVG
// <foreignObject> image and drawing it to a canvas; its painted area is
// the set of polar-grid pixels whose alpha reaches half the element's peak
// alpha. A covers B when the two painted areas share more than
// COVER_TOLERANCE_PX pixels. Hit-testing is used only for the hover
// clauses, which are about what a pointer reaches.
//
// Every pair of event wedges is checked for shared painted area: for
// overlapping events under `overlaps`, and for any other pair (ring-mates side
// by side, zero-duration marks at one instant) under `wedges`, since the
// shared part hovers as whichever is drawn on top. "+N" marks are checked
// pairwise too. Every label that is not hidden must paint something, and hover
// is also sampled where a wedge lies under an all-day badge.
//
// Interfaces the card must expose (tests/test_sectograph_card_rings.py
// pins the same ones offline):
//   .event:not(.transit)  an event wedge (a zero-duration mark included);
//                         its tooltip (`title`, or an SVG <title> child) is
//                         the full summary; its label is its element
//                         children other than .continues and <title>
//   .event.transit        a transit wedge
//   .continues            an event's continuation marker, inside its wedge
//   .overflow-mark        a "+N" mark; its tooltip lists the summaries
//   .hour                 an hour numeral
//   .wrapper              the center time display
//   .full-day-event       an all-day badge
//   .outer-clock          the dial
//   .sun-marker           a sunrise (data-kind="rise") or sunset
//                         (data-kind="set") marker, not an .event
// Pressing (pointerdown, pointerup, click at a painted point) a wedge or a
// mark must leave the full summary (or every listed summary) visible as
// unclipped text in the card.
//
// `sun_markers`, on a fixture whose `expect.sun` names the dial day's true
// sunrise and sunset: one marker of each kind, painting something, whose
// painted pixels' mean angle is within SUN_ANGLE_TOLERANCE_DEG of its time,
// sharing no painted area with the hour numerals or any event wedge or
// label.
//
// An inconclusive measurement counts as a fail.
//
// The sun icons and the day/night rim (SUN_RIM_CHECKS) are reported per
// fixture under `sun_rim`, beside the ring checks' `rings`. They need two
// more interfaces:
//   .rim                  the element(s) painting the day/night rim
//   .marking              a tick mark, painted by the element itself (its
//                         children hold the numerals)
// `sun_icons`, on every fixture with `expect.sun`: each marker carries its
// icon name (mdi:weather-sunset-up / -down) as an attribute value inside
// it and draws that icon's @mdi/js path (SUN_ICONS); the icon box (the
// path's 24-unit grid at its scale on screen) is at least 12 px; the
// marker paints within 5 minutes of its time; hovering over it and
// pressing it show its name and a time within 5 minutes.
// `twilight_rim` and `plain_rim`, on a fixture with `expect.rim`: the rim's
// colour per
// RIM_BIN_DEG of dial angle is read from the dial rendered with every
// other painter hidden (RIM_HIDE), over the pixels the .rim elements
// change (their footprint: the same render with .rim hidden differs
// there); an angle the footprint misses reads as the dial's own colour.
// "gradient": one day colour from sunrise to sunset, one night colour from
// dusk to dawn, each twilight stretch neither of them and moving one way,
// boundaries within 5 minutes, day and night at least 1.5:1. "switch": the
// same with night from sunset to sunrise and no twilight. "none": every
// pixel of that render is the dark dial (#252526).
// `rim_contrast`, on a colored rim: the footprint shares no painted area
// with the numerals or any event wedge, label or transit wedge, nor does
// either sun icon; each tick (by its nearest 3.75-degree step) and each
// sun icon paints over the rim and is at least 3:1 against every rim
// colour under its painted area. Both are read from a joint render, the
// rim render with the ticks (or the sun markers) shown too: over the rim's
// footprint, at least STACKING_SHARE of the tick's or icon's strongly
// painted pixels must be its isolated render painted over the rim render
// (so a rim painted on top fails), and its colour is the median of those
// pixels as the joint render paints them.
//
// The travel icons (TRAVEL_CHECKS, reported per fixture under `travel`)
// need one more interface:
//   .travel-icon          a travel icon (not an .event, not a .sun-marker);
//                         inside it an element carries the icon name as an
//                         attribute value and draws its @mdi/js path
//                         (TRAVEL_ICONS); its tooltip shows each trip's
//                         leave time, duration, mode and person
// On a fixture with `expect.travel` (its trips, in configuration order,
// and the sensors that add no trip) a trip's `wedge` is the middle angle of
// its wedge when its icon sits there, or null when it stays in the gutter
// (sectograph_card_trips.wedge_places). An icon that names one trip with a
// `wedge` is an in-wedge icon, any other a gutter icon.
// `icons`: one icon names each trip (by its leave time in the icon's
// tooltip) and carries and draws one travel icon; a gutter icon has a
// GUTTER_TRAVEL_ICON_PX box and paints outside the hour numerals' radius;
// one neither merged nor moved paints (mean angle) within 5 minutes of its
// anchor and shows its trip's mode icon.
// `in_wedge` (measureInWedge): the icon of each trip with a `wedge` has a
// WEDGE_ICON_PX box where inWedgeIcon looks for it, 1 px inside the wedge's
// outer edge as painted (BOX_SLACK_PX each), no event label paints there, and
// BESIDE_ICON_PX outside each side of it the pointer is not on the icon.
// Apart from its path the icon paints nothing, so it has no background of its
// own. Unless the trip is past, the whole dial is the dial without the icon's
// path with that path painted over it (so nothing covers it), and its colour
// is at least 3:1 against every pixel under it as the card would paint that
// without white and with no other trip's wedge: no glow of a current event, no
// outline of an arrow. So it is judged against its trip's wedge and the events
// and bars over that wedge, and against nothing else.
// `merges_and_moves`: the gutter icons are simulated (travelLayout) with the
// icon boxes as the page lays them out (each icon's 24-unit box, turned
// with it; one travel icon's box is turned to every anchor), and each
// simulated group must be one icon standing for exactly its trips, with
// the shared mode's icon or the generic one, at the earliest trip's anchor
// or, when moved, on the side away from the sun icon with its box 0 to
// MOVE_GAP_MAX_PX from the sun icon's box. No two gutter icon boxes, and
// no travel and sun icon box, overlap.
// `cover_and_contrast`, on a colored rim: no gutter icon shares painted area
// with the numerals, an event wedge or label, a transit wedge, a sun icon or
// another icon, and each is at least 3:1 against every rim colour under
// its painted area in the joint render (contrastOnRim).
// `details`: hovering over an icon shows the details of every trip of
// its group and names no other trip; hovering over a travel wedge where no
// event wedge, "+N" mark or in-wedge icon covers it shows the details of every
// trip whose wedge is under the pointer; pressing either leaves those details
// visible as text. No tooltip shows a blank or placeholder for a missing
// value.
// `excluded`: no icon names an excluded sensor's leave time.
//
// The labels (LABEL_CHECKS) are reported per fixture under `labels`, on
// every event wedge of every fixture. A label is radial (one or more lines
// along the radius) or an arc label (one or more lines along circles about
// the dial's center). The words of a label of one radial line come first;
// the arc reading, the choice and the lines of a label of more than one
// line follow. As measureLabels reads them:
//   axis          the direction the label's text runs: the inline
//                 direction (writing-mode, direction) of each text-bearing
//                 element under its transform (the nearest SVG element's
//                 screen CTM, then any CSS transform of the HTML between)
//   angle         of the label's midpoint seen from the dial's center,
//                 taken from the axis itself (on the side of the center
//                 its painted glyphs lie), so exactly 180 reads as 180
//   visible text  the shown string (its own text, or for a box clipped
//                 with text-overflow: ellipsis, the longest prefix whose
//                 width plus "…" fits the box), LABEL_LINE_PX tall unless
//                 its line-height says otherwise
//   fits centered a rectangle of the visible text's measured width (in the
//                 label's own font, so bold for an in-progress wedge; a
//                 hidden label in the card's first shown label's) and the
//                 line box's height, its midpoint at the ring's middle
//                 radius, lying (sampled every FIT_SAMPLE_PX) inside the
//                 wedge's painted SVG geometry (isPointInFill), outside
//                 every in-wedge icon's box, every "+N" mark,
//                 continuation arrow and zero-duration
//                 bar, and between the ring's inner and outer radius (read
//                 from the outlines of the ring's wedges and bars), at some
//                 angle within the wedge (scanned every FIT_STEP_DEG).
// A width fits "surely" when it fits grown by FIT_MARGIN_PX at each end
// (and the line box by FIT_THICK_MARGIN_PX at each side), and "at all" when
// it fits shrunk by the same; in between the verdict is left open.
//
// Arc labels and the choice of orientation, as measureLabels reads them
// (one line per label):
//   title         the summary, runs of whitespace collapsed, trimmed
//   glyphs        each glyph of a shown label (labelGlyphs): for SVG text,
//                 its glyph cell's center (getExtentOfChar) and its start
//                 and end on the line (getStartPositionOfChar,
//                 getEndPositionOfChar), under the <text>'s screen CTM;
//                 for HTML text, each grapheme's box center (a Range) and
//                 the carrier's axis as its direction. A glyph's tops point
//                 to the left of its direction of travel.
//   orientation   of a shown label, from its first glyph: radial when its
//                 direction lies within 45 degrees of the radius through
//                 its center (glyphOrientation), arc otherwise
//   arc line      its circle: the radius halfway between the least and the
//                 greatest distance of its glyph centers from the dial's
//                 center (arcReading); its angle: halfway along the arc
//                 from its first glyph's start to its last glyph's end, in
//                 the direction it runs; its visible text: that arc, as
//                 thick as the line box, about the circle
//   arc fit       for a string not shown, a band LABEL_LINE_PX thick about
//                 the ring's middle radius, as long as the string's
//                 laid-out width, along that circle (arcFitter): surely
//                 when the width grown by FIT_MARGIN_PX at each end spans
//                 its angle at the band's inner edge, at all when the width
//                 shrunk by the same spans it at the band's outer edge (the
//                 line's own circle lies somewhere in the band); the band
//                 must lie in the wedge's painted area less every "+N"
//                 mark, continuation arrow and zero-duration bar, and in
//                 the ring (sampled every FIT_SAMPLE_PX), over one run of
//                 angles at least that long, and span at most ARC_MAX_DEG
//   best count    per orientation, the shown count of the best text
//                 (bestCounts): the title's grapheme count when the whole
//                 title fits, else that of the longest prefix of at least 3
//                 graphemes (a trailing space not counted) whose text plus
//                 "…" fits, else 0; "sure" when read with sure fits, "any"
//                 with fits at all
//   choice        (chooseOrientation) arc when the arc's sure count beats
//                 the radial's any count; radial when the arc's any count
//                 is at most the radial's sure count (a tie is radial);
//                 hidden when both any counts are 0; otherwise open.
//   lines         of a shown label (groupLines): its glyphs in reading
//                 order, a new line wherever a glyph's center lies more
//                 than half the line box from the line so far (an arc
//                 label: in distance from the dial's center; a radial
//                 label: across its first glyph's direction); each line's
//                 text is its glyphs' characters with single spaces where
//                 whitespace separates them, and the label's shown text is
//                 its lines joined by single spaces. A label's angle is
//                 read from the whole block: an arc label's, the middle of
//                 the angles its lines' visible text covers; a radial
//                 label's, the middle of the box (along and across its
//                 axis) holding every line's visible text. A radial line's
//                 visible text runs from its first glyph's start (an SVG
//                 glyph's own; an HTML glyph's box center less half its
//                 width) along its laid-out width, its line box about its
//                 glyphs' mean offset; an arc line's is as above.
//   multi-line fit  a text fits on 2 to MULTI_MAX_LINES lines
//                 (radialMultiFitter, arcMultiFitter) when it breaks at its
//                 spaces into that many non-empty lines (fitsInLines), each
//                 no wider than its slot's room: radial slots side by
//                 side, `pitch` apart about the radius at an angle in the
//                 wedge (radialSlotOffsets, scanned every MULTI_STEP_DEG),
//                 each a rectangle centered on the ring's middle radius;
//                 arc slots on concentric circles (arcArrangementCaps)
//                 whose outermost and innermost lie `sep` either side of
//                 the ring's middle radius, `sep` half a line box per
//                 pair of lines or wider by MULTI_SPREAD_STEP_PX / 2 at a
//                 time while the bands stay in the ring, and whose lines
//                 between them lie anywhere a line box or more apart, on
//                 a lattice MULTI_SPREAD_STEP_PX / 2 fine (the rule asks
//                 only that lines not overlap and center on the middle
//                 radius), each along the longest run of angles where its
//                 band lies in the wedge (at most ARC_MAX_DEG). The first
//                 line takes the side the
//                 glyph tops point to (for an arc label, read from the
//                 wedge's middle angle). Surely: the line box and pitch
//                 grown by MULTI_THICK_MARGIN_PX each side and each line's
//                 room shrunk by MULTI_MARGIN_PX each end (read at an arc
//                 band's inner edge; a radial line's room also less the
//                 move inward that centers its distances from the dial's
//                 center on the middle radius); at all: the
//                 same shrunk and grown (read at its outer edge). An
//                 orientation's best count takes the better of one line
//                 and several. The lines of a fitting text keep their
//                 reading order (the first on the glyph tops' side).
// `lines`, per shown label of more than one line: its lines joined
// are the title or a prefix of it plus "…" with "…" only at the end of the
// last line (every break at a space); the text does not surely fit on
// fewer lines in its orientation; no two lines' visible text overlaps by
// more than LINE_OVERLAP_TOLERANCE_PX; read in order, the lines run from
// the side the glyph tops point to (arc: outermost first when the tops
// point away from the center, innermost first otherwise; radial: each
// line further toward the tops than the next). The other label checks
// apply to each line (each arc line on its circle and upright for the
// block's angle, each radial line's axis parallel to the radius through
// it, each line's visible text in the wedge), and `centered` to the
// range of distances all its lines cover. A fixture's `expect.lines` names
// whether its best text is built to need one line or more; a measurement
// that says otherwise is inconclusive. A line clipped by CSS is
// inconclusive.
// `arc_reading`, per arc label: every glyph center within
// ARC_RADIUS_TOLERANCE_PX of its circle; at an angle of 270 or more or
// below 90, every glyph's tops point away from the center and the text
// runs clockwise; from 90 to below 270, toward the center and
// counter-clockwise (arcReadsAsRequired; angles within
// ARC_SIDE_TOLERANCE_DEG below 90 and 270 count as 90 and 270).
// `radial_reading`, per radial label: each text carrier's axis within 1 degree
// of the line to the dial's center, reading center to rim below 180 and
// rim to center from 180 (bottom to top at exactly 180).
// `shown_text`: a shown label's orientation is the choice (when not open);
// its shown count lies between its orientation's sure and any best counts;
// the shown string is the whole title or a prefix of at least 3 graphemes
// plus "…"; a radial label's text fits at all, and an arc label's visible
// text lies in the area and the ring (shrunk by the margins) and spans at
// most ARC_MAX_DEG; a wedge whose best text surely fits in either
// orientation shows a label; a shown label paints something.
// `no_label`: no label when the title is empty or neither orientation's
// best text fits at all; hovering over and pressing such a wedge where no
// "+N" mark or in-wedge icon covers it shows the full summary (pressing a
// blank title shows nothing to look for and is skipped).
// `centered`: a radial label's visible text midpoint along its axis (its
// start read from its first painted glyph, plus half its laid-out width),
// and an arc label's circle, within CENTER_TOLERANCE_PX of the ring's
// middle radius.
// A fixture's `expect.labels` names the regime it is built for per
// summary ("whole", "truncated" or "hidden", in the chosen orientation)
// and its `expect.orientations` the orientation ("arc" or "radial"); a
// measured choice or regime that differs is inconclusive. A path that only
// carries text (inside <defs>, or a textPath's href target) is no part of
// a wedge's painted geometry.
//
// The gutter (GUTTER_CHECKS) is the empty ring outside the numerals' band
// that holds the edge icons (sun, travel, alarm and weather). Its checks
// are reported per fixture under `gutter`, on every fixture
// (measureGutter). The words, as read here:
//   sky band      the band the .rim elements paint (their footprint, as
//                 for the rim checks): from the least to the
//                 greatest radius of the footprint's interior pixels,
//                 each widened by BAND_EDGE_PX. On a card that shows the
//                 weather it is the day/night stripe and the weather
//                 band together (stripeBand, from the radii measureWeather
//                 reads), since the weather band paints over the rim's inner
//                 part and so hides it from the footprint (gutterBand). A
//                 card that paints neither (`show_sun: false`, no usable sun
//                 times) has it where the same card paints it with
//                 `show_sun: true`, a
//                 valid `sun.sun` and no `weather_entity` (controlCard,
//                 controlBand, once per width).
//   gutter        the dial from the sky band's outer radius to its edge.
// `edge_icons`, on every sun marker and gutter travel icon shown: its 24-unit
// icon box is at least 12 px and lies wholly in the gutter (no corner past
// the dial's edge, no point nearer the center than the sky band's outer
// radius, BOX_SLACK_PX either way); it paints nothing on the sky band or
// inward of it, and nothing on an hour numeral, an event wedge, a label,
// a "+N" mark or a transit wedge; and its colour (the median of its
// strongly painted pixels in a joint render, as for `rim_contrast`) is at
// least 3:1 against every pixel of the dial under its painted area, read
// from the rim render (every other painter hidden).
// `gutter`: the gutter is at least GUTTER_MIN_PX wide (it holds a
// 12 px edge icon wholly) and, on a coloured card, paints
// only the dial's dark colour; all 24 numerals show, and none paints on
// the sky band, an event wedge, a label, a "+N" mark, a transit wedge or
// another numeral (numerals rendered in NUMERAL_CLASSES interleaved sets,
// so neighbours are always in different sets). `ticks`: every tick
// (by its nearest 3.75-degree step) paints only within the sky band
// (BAND_SLACK_PX either side); on a coloured card each paints over it at
// least 3:1 against every colour under its painted area (contrastOnRim).
// `upright` (measureUpright), on every sun, alarm and travel icon shown:
// the icon's painted pixels are compared with its @mdi/js path drawn into
// its box with its top toward the dial's edge and toward its center
// (topScore). The closer drawing is the one with its top toward the center
// when the icon's anchor is after 06:00 and before 18:00, else the other.
// The anchor is the sun time, the alarm's time or the earliest leave time a
// gutter travel icon stands for (00:00 when that is before the dial day),
// never the place a sun icon moved the icon to; for an in-wedge icon it is
// the middle angle of its wedge. A turn is in place: every icon's box stands
// square on its radius, and on one card all edge icons are one size and one
// distance from the dial's center (BOX_SLACK_PX each).
//
// A travel icon in the gutter sits on no day/night colour, which
// `cover_and_contrast` does not count as inconclusive.
//
// The alarm icon (ALARM_CHECKS) is reported per fixture under `alarm`, on
// every fixture whose `expect.alarm`
// says what its alarm icon must show (measureAlarm). One more interface:
//   alarm icon    an element in the card carrying mdi:alarm as an
//                 attribute value and drawing its @mdi/js path
//                 (ALARM_ICON), outermost of nested carriers; its painter
//                 is its outermost ancestor below .outer-clock that holds
//                 no other painter (alarmIcons). It is hidden in the rim
//                 renders with the RIM_HIDE painters (ALARM_PAINTER).
// `icon`, when the alarm shows: one alarm icon, in the dial, whose
// 24-unit box is at least 12 px and lies wholly in the gutter (as for
// `edge_icons`), painting nothing on the sky band or inward of
// it, on a numeral, an event wedge, a label, a "+N" mark, a transit wedge
// or a sun icon, at least 3:1 against the dial under it (the median of its
// strongly painted pixels in a joint render); painting (mean angle) within
// 5 minutes of `expect.alarm.at` unless a sun icon moves it; and hovering
// over it and pressing it show "Wake-up alarm" with `expect.alarm.clock`
// in one text. `no_icon`, when it does not: no alarm icon and no
// "Wake-up alarm" text. `moves`: the alarm icon's box turned back to
// its time is checked against each sun icon's box; on an overlap the icon
// must sit on the side away from that sun icon (later on a tie) with the
// boxes 0 to MOVE_GAP_MAX_PX apart, and it never overlaps a sun icon. On a
// card with travel icons, the travel layout is simulated by edgeLayout,
// which treats sun and alarm boxes less than a travel icon's width plus
// OBSTACLE_GAP_PX apart as one obstacle and moves a travel icon on it (on
// a box of it or between its ends) to the obstacle's end nearer its anchor
// (the later on a tie), 0 to MOVE_GAP_MAX_PX clear; the travel verdicts are then reported under both
// `merges_and_moves` and this `moves`. A fixture's `moves` and
// `one_obstacle` name the regime it is built for; boxes that say otherwise
// make the verdict inconclusive.
//
// The red hour hand stops at the sky band: reported per fixture under `hand`
// (HAND_CHECKS), on every fixture (measureHand). `stops_at_gutter`: the .hand
// paints no pixel further from the center than the gutter's inner edge (the
// sky band's outer radius, as measureGutter reads it), BAND_SLACK_PX to spare,
// so it never paints over an edge icon in the gutter.
//
// The weather stripes (WEATHER_CHECKS) are reported per fixture under
// `weather`, on every
// fixture whose `expect.weather` says what its sky band must show
// (measureWeather). The fake `hass` gains `connection.subscribeMessage`
// (fakeConnection): a `weather/subscribe_forecast` subscribe for the
// fixture's weather entity, `forecast_type: hourly`, made while the entity
// has a state, resolves to an unsubscribe function and is then sent the
// fixture's forecast once; anything else rejects. The words, as read here:
//   sky render    the dial with every RIM_HIDE painter hidden: what is left
//                 is the gutter, the sky band and the dial's dark face.
//   control       the same card with no `weather_entity`, mounted beside
//                 it (controlNoWeather), whose sky render shows the
//                 day/night stripe alone.
//   column        the sky render's pixels along the line from the dial's
//                 edge inward at one angle (the median of a few rays
//                 around it), one sample per pixel of radius.
//   stripes       a column split into runs of one colour (stripeRuns):
//                 the first after the dark gutter is the day/night
//                 stripe, and the WEATHER_BAND_PX inward of it are the
//                 weather band's two halves, temperature and precipitation.
//                 The day/night stripe is read at the middle of each hour,
//                 as the median over the hours (weatherStripes; a card with
//                 a dark day/night stripe takes that of the last card of its
//                 width that showed it).
//   fill          the part of a half an hour colours, from the middle of
//                 the band outward (temperature) or inward (precipitation).
//                 Its width is its share of the half's pixels (fillWidth).
//   hour colour   per fill at least FILL_COLOR_MIN_PX wide, the median
//                 colour of its interior radii over each RIM_BIN_DEG bin
//                 of an hour's arc, 5 minutes inside its edges; the hour's
//                 colour when every bin agrees.
// On `mode: "stripes"`, with `expect.weather.hours` the dial day's 24
// wall-clock hours and each fill's value (null: none) and width there:
// `stripes`: the day/night stripe is at least STRIPE_MIN_PX wide and no
// nearer the dial's edge than GUTTER_MIN_PX, and its colour at every bin is
// the control's there (it keeps its colours, or its dark when the card
// shows no sun); every fill is as wide as it should be
// (FILL_WIDTH_TOLERANCE_PX) and shows one colour. At every hour the px
// beside the day/night stripe is dark at its middle, DARK_LINE_PX in from the
// dial's edge (the lower quartile over the hour's pixels there, within
// DARK_LINE_CHANNEL), and so is the band's inner edge past the rain fill,
// where the rim's own edge lies beneath (RIM_INNER_EDGE_PX).
// `temperature`, hours with one (°C): a colder hour's HSL hue at
// least that of a warmer hour (HUE_SLACK); -10 °C and below at 240, 30 °C
// and above at 0 (HUE_TOLERANCE).
// `precipitation`, hours with a chance: a higher chance at least the contrast
// against the gutter of a lower one (CONTRAST_SLACK); 0 % the gutter's
// dark colour; 100 % at least 2:1 against it.
// `no_value`: an hour whose value for a fill is null shows the dark
// colour over that half. On `mode: "none"`: the sky render matches the
// control's but for COVER_TOLERANCE_PX pixels.
// `ticks`: every tick (by its nearest 3.75-degree step) paints only
// within the sky band, the day/night stripe and the weather band together
// (BAND_SLACK_PX either side), and over it at least 3:1 against every colour under its painted area
// (contrastOnRim over that band).
// `numerals`: no numeral paints on that sky band.
//
// The weather marks (MARK_CHECKS) are reported per fixture under `marks`,
// on every fixture
// whose `expect.marks` lists the marks its forecast gives (measureMarks;
// tests/sectograph_card_marks.py works them out: each forecast hour of
// the dial day starting at 00, 03, ..., 21 that has not ended, with the
// icons that may show its condition, its temperature text and the values
// its read-out shows). One more interface:
//   .weather-mark  a weather mark, not an
//                  .event, .sun-marker or .travel-icon, holding its
//                  icon (its first drawn <path>, an @mdi/js path,
//                  WEATHER_ICONS) and its temperature as text; hidden in
//                  the rim renders with the RIM_HIDE painters.
// As read here, a mark's icon box is the path's 24-unit grid on
// screen; its temperature's box the smallest box, along the radial at the
// icon's angle, holding the text's painted pixels; each one's angle that
// of its box's center; the mark's position the mean of the two, and its
// box the smallest box holding both, along the radial at that angle.
// `marks`: one mark stands for each mark the forecast gives (within
// 5 minutes of its hour), but those `left_out` allows for, and no mark
// for anything else; each draws its condition's icon (or, for a missing
// or unlisted condition, a generic one: none of WEATHER_ICONS, one shape
// on the whole card), at least 12 px; its own text is the rounded
// temperature ("0°", never "−0°"; nothing when it is missing); its box
// lies wholly in the gutter, and it paints nothing inward of it nor on a
// numeral, an event wedge, a label, a "+N" mark or a transit wedge; its
// icon is at least 3:1 and its temperature at least 4.5:1 against the
// dial under it (the median of each one's strongly painted pixels in a
// joint render, against every pixel of the rim render under it).
// `left_out`: every mark's box (a mark the card leaves out has its box
// from the same card with no sun, alarm or travel icon, controlMarks,
// since marks never move) is judged against the sun, alarm and travel
// icons' boxes as laid out and the earlier marks shown (marksShown): a
// mark shows when its box overlaps none, within MARK_BOX_SLACK_PX either
// way of which either outcome stands. A fixture's `left_out` names the
// marks it is built to leave out, and its `temperature_only` a travel icon
// built to lie on one mark's temperature only when the card puts the
// temperature on the `side` it names: boxes that say otherwise are
// inconclusive, and run() needs one such fixture exercised. Its
// `moved_onto` names a mark a travel icon is built to land on only in its
// final place (its box turned back to its anchor clear of the mark's), so
// a mark that yields to the anchors fails; run() needs one such fixture
// exercised too. `read_out`:
// hovering over each mark shows its read-out (markReadoutFailures: the
// hour, the condition's name, the temperature in °C rounded as on the
// mark, and the chance of precipitation, each left out, never blank, when
// missing), and pressing it leaves that read-out visible in one text.

export const RING_CHECKS = ["midnight_arrows", "overlaps", "overflow_marks", "ring_band", "wedges", "sun_markers"];
export const SUN_RIM_CHECKS = ["sun_icons", "twilight_rim", "plain_rim", "rim_contrast"];
export const TRAVEL_CHECKS = ["cover_and_contrast", "icons", "in_wedge", "merges_and_moves", "details", "excluded"];
export const LABEL_CHECKS = ["arc_reading", "radial_reading", "shown_text", "lines", "no_label", "centered"];
export const GUTTER_CHECKS = ["edge_icons", "gutter", "ticks", "upright"];
export const ALARM_CHECKS = ["icon", "no_icon", "moves"];
export const HAND_CHECKS = ["stops_at_gutter"];
export const WEATHER_CHECKS = ["ticks", "stripes", "temperature", "precipitation", "no_value", "numerals"];
export const MARK_CHECKS = ["marks", "left_out", "read_out"];
export const TIME_ZONE = "Europe/Berlin";
export const DEFAULT_LIT_URL = "/lit-core-3.3.3.min.js";

const COVER_TOLERANCE_PX = 3;
const BAND_TOLERANCE_PX = 2;
const ANGLE_TOLERANCE_DEG = 1;
const SUN_ANGLE_TOLERANCE_DEG = 1.25;
const ZERO_MARK_ARC_PX = 6;
const ZERO_MARK_MIN_PX = 6;
const ALPHA_FLOOR = 8;
const ANGLE_STEP_DEG = 0.5;
const HOVER_SAMPLES = 12;
const STACKING_SHARE = 0.9;
const STRONG_SHARE = 0.9;
const TRANSIT_RGB = [214, 143, 58];
const TRANSIT_OPACITY = { upcoming: 0.7, past: 0.35 };
const MOUNT_TIMEOUT_MS = 4000;

const SUN_ICON_MIN_PX = 12;
const MDI_GRID_UNITS = 24;
const SUN_TIME_TOLERANCE_MIN = 5;
const RIM_ANGLE_TOLERANCE_DEG = 1.25;
const RIM_BIN_DEG = 0.5;
const RIM_SAME_CHANNEL = 4;
const RIM_DIFF_CHANNEL = 3;
const RIM_PROGRESS_SLACK = 0.03;
const DAY_NIGHT_CONTRAST = 1.5;
const RIM_ICON_CONTRAST = 3;
const TICK_STEP_DEG = 3.75;
const DIAL_DARK = [37, 37, 38];
const GUTTER_TRAVEL_ICON_PX = 14;
const WEDGE_ICON_PX = 12;
// The middle of an in-wedge icon's box lies this far inside the dial's edge:
// 64 px to the ring band, 1 px, and half the box.
const WEDGE_ICON_INSET_PX = 71;
const WEDGE_ICON_CONTRAST = 3;
// Chrome's hit test of a turned box reaches a good pixel past its sides.
const BESIDE_ICON_PX = 3;
const ON_TOP_CHANNEL = 12;
const TRAVEL_ANGLE_TOLERANCE_DEG = 1.25;
const MOVE_GAP_MAX_PX = 1;
const BOX_SLACK_PX = 0.25;
// Labels (see the header).
const AXIS_TOLERANCE_DEG = 1;
const CENTER_TOLERANCE_PX = 2;
const LABEL_LINE_PX = 15;
const FIT_MARGIN_PX = 0.25;
const FIT_THICK_MARGIN_PX = 0.02;
const FIT_SAMPLE_PX = 0.5;
const FIT_STEP_DEG = 0.01;
const SIDE_TOLERANCE_DEG = 0.01;
const ELLIPSIS = "…";
// Arc labels and the choice of orientation.
const ARC_RADIUS_TOLERANCE_PX = 1;
const ARC_SIDE_TOLERANCE_DEG = 0.01;
const ARC_MAX_DEG = 180;
const RADIAL_SHARE = Math.cos(Math.PI / 4);
const LABEL_MIN_PREFIX = 3;
// Labels of more than one line (see the header, "multi-line fit"): margins,
// the angle step, the most lines tried, how far two lines may share before
// they overlap, and the cell of the memoized area lookup.
const MULTI_MARGIN_PX = 0.25;
const MULTI_THICK_MARGIN_PX = 0.25;
const MULTI_STEP_DEG = 0.25;
// Arc lines are also tried this much further apart at a time (the card's
// ARC_SPREAD_STEP_PX), and the lines between the outermost and innermost
// half as far at a time (its ARC_LATTICE_PX).
const MULTI_SPREAD_STEP_PX = 1;
const MULTI_MAX_LINES = 6;
const LINE_OVERLAP_TOLERANCE_PX = 0.5;
const AREA_CELL_PX = 0.25;
// The gutter.
const GUTTER_MIN_PX = 12;
const GUTTER_ICON_MIN_PX = 12;
const GUTTER_ICON_CONTRAST = 3;
const GUTTER_TICK_CONTRAST = 3;
const BAND_EDGE_PX = 1.5;
const BAND_SLACK_PX = 1;
// How much closer (share of the icon's painted area) an icon must be to one
// drawing than to the other for its top to be read, and how far it may be
// from the closer one (see measureUpright).
const TOP_MARGIN = 0.1;
const TOP_MISMATCH_MAX = 0.35;
const ALARM_ICON_MIN_PX = 12;
const ALARM_CONTRAST = 3;
const ALARM_ANGLE_TOLERANCE_DEG = 1.25;
const OBSTACLE_GAP_PX = 2;
const STRIPE_MIN_PX = 5;
// The column reading resolves a stripe's width to about half a pixel (an
// exact 5 px stripe reads 4.6 to 5.0 px, a 4 px one under 4.3).
const STRIPE_WIDTH_SLACK_PX = 0.5;
const STRIPE_RUN_CHANNEL = 6;
const STRIPE_CALIBRATION_HOURS = 3;
const WEATHER_BAND_PX = 12;
// Px in from the dial's edge: the middle of the band's outermost px, where the
// two fills meet, and where the rim's inner edge would show.
const DARK_LINE_PX = 26.5;
const GRAPHS_MIDDLE_PX = 32;
const RIM_INNER_EDGE_PX = [36.5, 39.8];
// How far off dark the outermost px may be at its middle. The day stripe's soft
// edge gives up to 18. With no dark px beside a warm hour it is 124 or more. A
// fill that just reaches the middle can give as little as 20; the check of the
// fills' widths catches that one.
const DARK_LINE_CHANNEL = 22;
// A fill thinner than this has no pixel clear of both its edges.
const FILL_COLOR_MIN_PX = 3;
const FILL_WIDTH_TOLERANCE_PX = 0.5;
const STRIPE_PROBE_PX = 72;
const STRIPE_RAY_DEG = [-0.3, -0.15, 0, 0.15, 0.3];
const WEATHER_EDGE_DEG = 1.25;
const COLD_C = -10;
const HOT_C = 30;
const COLD_HUE = 240;
const HUE_TOLERANCE = 2;
const HUE_SLACK = 1;
const MIN_SATURATION = 0.05;
const CONTRAST_SLACK = 0.02;
const FULL_CHANCE_CONTRAST = 2;
const WEATHER_TICK_CONTRAST = 3;
// The weather marks: one element of this class per mark, holding its icon
// and its temperature.
const MARK_PAINTER = ".weather-mark";
const MARK_ICON_MIN_PX = 12;
const MARK_ICON_CONTRAST = 3;
const MARK_TEXT_CONTRAST = 4.5;
const MARK_ANGLE_TOLERANCE_DEG = 1.25;
// A text's box is read from its painted glyphs, up to a pixel or two inside
// the box the card lays it out in, so two boxes this close either way may
// count as overlapping or not.
const MARK_BOX_SLACK_PX = 2;
const MINUS = String.fromCharCode(0x2212);
// The read-out's condition names, as tests/sectograph_card_marks.py lists
// them.
const MARK_NAMES = [
  "Sunny",
  "Clear night",
  "Partly cloudy",
  "Cloudy",
  "Fog",
  "Rainy",
  "Pouring",
  "Lightning",
  "Lightning and rain",
  "Snowy",
  "Snow and rain",
  "Hail",
  "Windy",
  "Windy and cloudy",
];
// The RIM_HIDE entry standing for the alarm icons, which carry no class of
// their own: alarmIcons finds them.
const ALARM_PAINTER = "alarm-icon";
const NUMERAL_CLASSES = 3;
const HOUR_NUMERALS = 24;
const RIM_HIDE = [
  ".marking",
  ".hand",
  ".wrapper",
  ".event",
  ".overflow-mark",
  ".sun-marker",
  ".travel-icon",
  ".full-day-event",
  ALARM_PAINTER,
  MARK_PAINTER,
];
// @mdi/js 7.4.47 mdiWeatherSunsetUp and mdiWeatherSunsetDown, the same
// strings as tests/sectograph_card_mdi.py (a test keeps them equal).
const SUN_ICONS = {
  rise: {
    name: "mdi:weather-sunset-up",
    label: "Sunrise",
    path: "M3,12H7A5,5 0 0,1 12,7A5,5 0 0,1 17,12H21A1,1 0 0,1 22,13A1,1 0 0,1 21,14H3A1,1 0 0,1 2,13A1,1 0 0,1 3,12M15,12A3,3 0 0,0 12,9A3,3 0 0,0 9,12H15M12,2L14.39,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 9.61,5.42L12,2M3.34,7L7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 5.25,10 5.11,10.79L3.34,7M20.65,7L18.88,10.79C18.74,10 18.47,9.23 18.05,8.5C17.63,7.78 17.1,7.15 16.5,6.64L20.65,7M12.71,16.3L15.82,19.41C16.21,19.8 16.21,20.43 15.82,20.82C15.43,21.21 14.8,21.21 14.41,20.82L12,18.41L9.59,20.82C9.2,21.21 8.57,21.21 8.18,20.82C7.79,20.43 7.79,19.8 8.18,19.41L11.29,16.3C11.5,16.1 11.74,16 12,16C12.26,16 12.5,16.1 12.71,16.3Z",
  },
  set: {
    name: "mdi:weather-sunset-down",
    label: "Sunset",
    path: "M3,12H7A5,5 0 0,1 12,7A5,5 0 0,1 17,12H21A1,1 0 0,1 22,13A1,1 0 0,1 21,14H3A1,1 0 0,1 2,13A1,1 0 0,1 3,12M15,12A3,3 0 0,0 12,9A3,3 0 0,0 9,12H15M12,2L14.39,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 9.61,5.42L12,2M3.34,7L7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 5.25,10 5.11,10.79L3.34,7M20.65,7L18.88,10.79C18.74,10 18.47,9.23 18.05,8.5C17.63,7.78 17.1,7.15 16.5,6.64L20.65,7M12.71,20.71L15.82,17.6C16.21,17.21 16.21,16.57 15.82,16.18C15.43,15.79 14.8,15.79 14.41,16.18L12,18.59L9.59,16.18C9.2,15.79 8.57,15.79 8.18,16.18C7.79,16.57 7.79,17.21 8.18,17.6L11.29,20.71C11.5,20.9 11.74,21 12,21C12.26,21 12.5,20.9 12.71,20.71Z",
  },
};

// @mdi/js 7.4.47 mdiCar, mdiBus, mdiWalk, mdiBicycle and mdiMapMarkerPath,
// the same strings as tests/sectograph_card_mdi.py (a test keeps them
// equal), by icon name.
const TRAVEL_ICONS = {
  "mdi:car": "M5,11L6.5,6.5H17.5L19,11M17.5,16A1.5,1.5 0 0,1 16,14.5A1.5,1.5 0 0,1 17.5,13A1.5,1.5 0 0,1 19,14.5A1.5,1.5 0 0,1 17.5,16M6.5,16A1.5,1.5 0 0,1 5,14.5A1.5,1.5 0 0,1 6.5,13A1.5,1.5 0 0,1 8,14.5A1.5,1.5 0 0,1 6.5,16M18.92,6C18.72,5.42 18.16,5 17.5,5H6.5C5.84,5 5.28,5.42 5.08,6L3,12V20A1,1 0 0,0 4,21H5A1,1 0 0,0 6,20V19H18V20A1,1 0 0,0 19,21H20A1,1 0 0,0 21,20V12L18.92,6Z",
  "mdi:bus": "M18,11H6V6H18M16.5,17A1.5,1.5 0 0,1 15,15.5A1.5,1.5 0 0,1 16.5,14A1.5,1.5 0 0,1 18,15.5A1.5,1.5 0 0,1 16.5,17M7.5,17A1.5,1.5 0 0,1 6,15.5A1.5,1.5 0 0,1 7.5,14A1.5,1.5 0 0,1 9,15.5A1.5,1.5 0 0,1 7.5,17M4,16C4,16.88 4.39,17.67 5,18.22V20A1,1 0 0,0 6,21H7A1,1 0 0,0 8,20V19H16V20A1,1 0 0,0 17,21H18A1,1 0 0,0 19,20V18.22C19.61,17.67 20,16.88 20,16V6C20,2.5 16.42,2 12,2C7.58,2 4,2.5 4,6V16Z",
  "mdi:walk": "M14.12,10H19V8.2H15.38L13.38,4.87C13.08,4.37 12.54,4.03 11.92,4.03C11.74,4.03 11.58,4.06 11.42,4.11L6,5.8V11H7.8V7.33L9.91,6.67L6,22H7.8L10.67,13.89L13,17V22H14.8V15.59L12.31,11.05L13.04,8.18M14,3.8C15,3.8 15.8,3 15.8,2C15.8,1 15,0.2 14,0.2C13,0.2 12.2,1 12.2,2C12.2,3 13,3.8 14,3.8Z",
  "mdi:bicycle": "M19 10C18.44 10 17.91 10.11 17.41 10.28L14.46 4.5H11V6H13.54L14.42 7.72L12 13.13L10.23 8.95C10.5 8.85 10.74 8.58 10.74 8.25C10.74 7.84 10.41 7.5 10 7.5H8C7.58 7.5 7.24 7.84 7.24 8.25S7.58 9 8 9H8.61L10.86 14.25H9.92C9.56 11.85 7.5 10 5 10C2.24 10 0 12.24 0 15S2.24 20 5 20C7.5 20 9.56 18.15 9.92 15.75H12.5L15.29 9.43L16.08 10.96C14.82 11.87 14 13.34 14 15C14 17.76 16.24 20 19 20S24 17.76 24 15 21.76 10 19 10M5 18.5C3.07 18.5 1.5 16.93 1.5 15S3.07 11.5 5 11.5C6.67 11.5 8.07 12.68 8.41 14.25H4V15.75H8.41C8.07 17.32 6.67 18.5 5 18.5M19 18.5C17.07 18.5 15.5 16.93 15.5 15C15.5 13.92 16 12.97 16.77 12.33L18.57 15.85L19.89 15.13L18.1 11.63C18.39 11.56 18.69 11.5 19 11.5C20.93 11.5 22.5 13.07 22.5 15S20.93 18.5 19 18.5Z",
  "mdi:map-marker-path": "M18,15A3,3 0 0,1 21,18A3,3 0 0,1 18,21C16.69,21 15.58,20.17 15.17,19H14V17H15.17C15.58,15.83 16.69,15 18,15M18,17A1,1 0 0,0 17,18A1,1 0 0,0 18,19A1,1 0 0,0 19,18A1,1 0 0,0 18,17M18,8A1.43,1.43 0 0,0 19.43,6.57C19.43,5.78 18.79,5.14 18,5.14C17.21,5.14 16.57,5.78 16.57,6.57A1.43,1.43 0 0,0 18,8M18,2.57A4,4 0 0,1 22,6.57C22,9.56 18,14 18,14C18,14 14,9.56 14,6.57A4,4 0 0,1 18,2.57M8.83,17H10V19H8.83C8.42,20.17 7.31,21 6,21A3,3 0 0,1 3,18C3,16.69 3.83,15.58 5,15.17V14H7V15.17C7.85,15.47 8.53,16.15 8.83,17M6,17A1,1 0 0,0 5,18A1,1 0 0,0 6,19A1,1 0 0,0 7,18A1,1 0 0,0 6,17M6,3A3,3 0 0,1 9,6C9,7.31 8.17,8.42 7,8.83V10H5V8.83C3.83,8.42 3,7.31 3,6A3,3 0 0,1 6,3M6,5A1,1 0 0,0 5,6A1,1 0 0,0 6,7A1,1 0 0,0 7,6A1,1 0 0,0 6,5M11,19V17H13V19H11M7,13H5V11H7V13Z",
};
const TRAVEL_GENERIC = "mdi:map-marker-path";

// @mdi/js 7.4.47 mdiAlarm, the same string as tests/sectograph_card_mdi.py
// (a test keeps them equal).
const ALARM_ICON = {
  name: "mdi:alarm",
  label: "Wake-up alarm",
  path: "M12,20A7,7 0 0,1 5,13A7,7 0 0,1 12,6A7,7 0 0,1 19,13A7,7 0 0,1 12,20M12,4A9,9 0 0,0 3,13A9,9 0 0,0 12,22A9,9 0 0,0 21,13A9,9 0 0,0 12,4M12.5,8H11V14L15.75,16.85L16.5,15.62L12.5,13.25V8M7.88,3.39L6.6,1.86L2,5.71L3.29,7.24L7.88,3.39M22,5.72L17.4,1.86L16.11,3.39L20.71,7.25L22,5.72Z",
};

// @mdi/js 7.4.47 mdiWeatherSunny and the other weather condition icons
// (tests/sectograph_card_marks.py names which shows which condition), the
// same strings as tests/sectograph_card_mdi.py (a test keeps them equal),
// by icon name.
const WEATHER_ICONS = {
  "mdi:weather-sunny": "M12,7A5,5 0 0,1 17,12A5,5 0 0,1 12,17A5,5 0 0,1 7,12A5,5 0 0,1 12,7M12,9A3,3 0 0,0 9,12A3,3 0 0,0 12,15A3,3 0 0,0 15,12A3,3 0 0,0 12,9M12,2L14.39,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 9.61,5.42L12,2M3.34,7L7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 5.25,10 5.11,10.79L3.34,7M3.36,17L5.12,13.23C5.26,14 5.53,14.78 5.95,15.5C6.37,16.24 6.91,16.86 7.5,17.37L3.36,17M20.65,7L18.88,10.79C18.74,10 18.47,9.23 18.05,8.5C17.63,7.78 17.1,7.15 16.5,6.64L20.65,7M20.64,17L16.5,17.36C17.09,16.85 17.62,16.22 18.04,15.5C18.46,14.77 18.73,14 18.87,13.21L20.64,17M12,22L9.59,18.56C10.33,18.83 11.14,19 12,19C12.82,19 13.63,18.83 14.37,18.56L12,22Z",
  "mdi:weather-night": "M17.75,4.09L15.22,6.03L16.13,9.09L13.5,7.28L10.87,9.09L11.78,6.03L9.25,4.09L12.44,4L13.5,1L14.56,4L17.75,4.09M21.25,11L19.61,12.25L20.2,14.23L18.5,13.06L16.8,14.23L17.39,12.25L15.75,11L17.81,10.95L18.5,9L19.19,10.95L21.25,11M18.97,15.95C19.8,15.87 20.69,17.05 20.16,17.8C19.84,18.25 19.5,18.67 19.08,19.07C15.17,23 8.84,23 4.94,19.07C1.03,15.17 1.03,8.83 4.94,4.93C5.34,4.53 5.76,4.17 6.21,3.85C6.96,3.32 8.14,4.21 8.06,5.04C7.79,7.9 8.75,10.87 10.95,13.06C13.14,15.26 16.1,16.22 18.97,15.95M17.33,17.97C14.5,17.81 11.7,16.64 9.53,14.5C7.36,12.31 6.2,9.5 6.04,6.68C3.23,9.82 3.34,14.64 6.35,17.66C9.37,20.67 14.19,20.78 17.33,17.97Z",
  "mdi:weather-partly-cloudy": "M12.74,5.47C15.1,6.5 16.35,9.03 15.92,11.46C17.19,12.56 18,14.19 18,16V16.17C18.31,16.06 18.65,16 19,16A3,3 0 0,1 22,19A3,3 0 0,1 19,22H6A4,4 0 0,1 2,18A4,4 0 0,1 6,14H6.27C5,12.45 4.6,10.24 5.5,8.26C6.72,5.5 9.97,4.24 12.74,5.47M11.93,7.3C10.16,6.5 8.09,7.31 7.31,9.07C6.85,10.09 6.93,11.22 7.41,12.13C8.5,10.83 10.16,10 12,10C12.7,10 13.38,10.12 14,10.34C13.94,9.06 13.18,7.86 11.93,7.3M13.55,3.64C13,3.4 12.45,3.23 11.88,3.12L14.37,1.82L15.27,4.71C14.76,4.29 14.19,3.93 13.55,3.64M6.09,4.44C5.6,4.79 5.17,5.19 4.8,5.63L4.91,2.82L7.87,3.5C7.25,3.71 6.65,4.03 6.09,4.44M18,9.71C17.91,9.12 17.78,8.55 17.59,8L19.97,9.5L17.92,11.73C18.03,11.08 18.05,10.4 18,9.71M3.04,11.3C3.11,11.9 3.24,12.47 3.43,13L1.06,11.5L3.1,9.28C3,9.93 2.97,10.61 3.04,11.3M19,18H16V16A4,4 0 0,0 12,12A4,4 0 0,0 8,16H6A2,2 0 0,0 4,18A2,2 0 0,0 6,20H19A1,1 0 0,0 20,19A1,1 0 0,0 19,18Z",
  "mdi:weather-cloudy": "M6,19A5,5 0 0,1 1,14A5,5 0 0,1 6,9C7,6.65 9.3,5 12,5C15.43,5 18.24,7.66 18.5,11.03L19,11A4,4 0 0,1 23,15A4,4 0 0,1 19,19H6M19,13H17V12A5,5 0 0,0 12,7C9.5,7 7.45,8.82 7.06,11.19C6.73,11.07 6.37,11 6,11A3,3 0 0,0 3,14A3,3 0 0,0 6,17H19A2,2 0 0,0 21,15A2,2 0 0,0 19,13Z",
  "mdi:weather-fog": "M3,15H13A1,1 0 0,1 14,16A1,1 0 0,1 13,17H3A1,1 0 0,1 2,16A1,1 0 0,1 3,15M16,15H21A1,1 0 0,1 22,16A1,1 0 0,1 21,17H16A1,1 0 0,1 15,16A1,1 0 0,1 16,15M1,12A5,5 0 0,1 6,7C7,4.65 9.3,3 12,3C15.43,3 18.24,5.66 18.5,9.03L19,9C21.19,9 22.97,10.76 23,13H21A2,2 0 0,0 19,11H17V10A5,5 0 0,0 12,5C9.5,5 7.45,6.82 7.06,9.19C6.73,9.07 6.37,9 6,9A3,3 0 0,0 3,12C3,12.35 3.06,12.69 3.17,13H1.1L1,12M3,19H5A1,1 0 0,1 6,20A1,1 0 0,1 5,21H3A1,1 0 0,1 2,20A1,1 0 0,1 3,19M8,19H21A1,1 0 0,1 22,20A1,1 0 0,1 21,21H8A1,1 0 0,1 7,20A1,1 0 0,1 8,19Z",
  "mdi:weather-rainy": "M6,14.03A1,1 0 0,1 7,15.03C7,15.58 6.55,16.03 6,16.03C3.24,16.03 1,13.79 1,11.03C1,8.27 3.24,6.03 6,6.03C7,3.68 9.3,2.03 12,2.03C15.43,2.03 18.24,4.69 18.5,8.06L19,8.03A4,4 0 0,1 23,12.03C23,14.23 21.21,16.03 19,16.03H18C17.45,16.03 17,15.58 17,15.03C17,14.47 17.45,14.03 18,14.03H19A2,2 0 0,0 21,12.03A2,2 0 0,0 19,10.03H17V9.03C17,6.27 14.76,4.03 12,4.03C9.5,4.03 7.45,5.84 7.06,8.21C6.73,8.09 6.37,8.03 6,8.03A3,3 0 0,0 3,11.03A3,3 0 0,0 6,14.03M12,14.15C12.18,14.39 12.37,14.66 12.56,14.94C13,15.56 14,17.03 14,18C14,19.11 13.1,20 12,20A2,2 0 0,1 10,18C10,17.03 11,15.56 11.44,14.94C11.63,14.66 11.82,14.4 12,14.15M12,11.03L11.5,11.59C11.5,11.59 10.65,12.55 9.79,13.81C8.93,15.06 8,16.56 8,18A4,4 0 0,0 12,22A4,4 0 0,0 16,18C16,16.56 15.07,15.06 14.21,13.81C13.35,12.55 12.5,11.59 12.5,11.59",
  "mdi:weather-pouring": "M9,12C9.53,12.14 9.85,12.69 9.71,13.22L8.41,18.05C8.27,18.59 7.72,18.9 7.19,18.76C6.65,18.62 6.34,18.07 6.5,17.54L7.78,12.71C7.92,12.17 8.47,11.86 9,12M13,12C13.53,12.14 13.85,12.69 13.71,13.22L11.64,20.95C11.5,21.5 10.95,21.8 10.41,21.66C9.88,21.5 9.56,20.97 9.7,20.43L11.78,12.71C11.92,12.17 12.47,11.86 13,12M17,12C17.53,12.14 17.85,12.69 17.71,13.22L16.41,18.05C16.27,18.59 15.72,18.9 15.19,18.76C14.65,18.62 14.34,18.07 14.5,17.54L15.78,12.71C15.92,12.17 16.47,11.86 17,12M17,10V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,13.08 4.5,13.6V13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.43 4,15.6 3.5,15.32V15.33C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12C23,13.5 22.2,14.77 21,15.46V15.46C20.5,15.73 19.91,15.57 19.63,15.09C19.36,14.61 19.5,14 20,13.72V13.73C20.6,13.39 21,12.74 21,12A2,2 0 0,0 19,10H17Z",
  "mdi:weather-lightning": "M6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16H18A1,1 0 0,1 17,15A1,1 0 0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11A3,3 0 0,0 6,14H7A1,1 0 0,1 8,15A1,1 0 0,1 7,16H6M12,11H15L13,15H15L11.25,22L12,17H9.5L12,11Z",
  "mdi:weather-lightning-rainy": "M4.5,13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.44 4,15.6 3.5,15.33V15.33C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16A1,1 0 0,1 18,15A1,1 0 0,1 19,14A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,13.08 4.5,13.6V13.59M9.5,11H12.5L10.5,15H12.5L8.75,22L9.5,17H7L9.5,11M17.5,18.67C17.5,19.96 16.5,21 15.25,21C14,21 13,19.96 13,18.67C13,17.12 15.25,14.5 15.25,14.5C15.25,14.5 17.5,17.12 17.5,18.67Z",
  "mdi:weather-snowy": "M6,14A1,1 0 0,1 7,15A1,1 0 0,1 6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16H18A1,1 0 0,1 17,15A1,1 0 0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11A3,3 0 0,0 6,14M7.88,18.07L10.07,17.5L8.46,15.88C8.07,15.5 8.07,14.86 8.46,14.46C8.85,14.07 9.5,14.07 9.88,14.46L11.5,16.07L12.07,13.88C12.21,13.34 12.76,13.03 13.29,13.17C13.83,13.31 14.14,13.86 14,14.4L13.41,16.59L15.6,16C16.14,15.86 16.69,16.17 16.83,16.71C16.97,17.24 16.66,17.79 16.12,17.93L13.93,18.5L15.54,20.12C15.93,20.5 15.93,21.15 15.54,21.54C15.15,21.93 14.5,21.93 14.12,21.54L12.5,19.93L11.93,22.12C11.79,22.66 11.24,22.97 10.71,22.83C10.17,22.69 9.86,22.14 10,21.6L10.59,19.41L8.4,20C7.86,20.14 7.31,19.83 7.17,19.29C7.03,18.76 7.34,18.21 7.88,18.07Z",
  "mdi:weather-snowy-rainy": "M18.5,18.67C18.5,19.96 17.5,21 16.25,21C15,21 14,19.96 14,18.67C14,17.12 16.25,14.5 16.25,14.5C16.25,14.5 18.5,17.12 18.5,18.67M4,17.36C3.86,16.82 4.18,16.25 4.73,16.11L7,15.5L5.33,13.86C4.93,13.46 4.93,12.81 5.33,12.4C5.73,12 6.4,12 6.79,12.4L8.45,14.05L9.04,11.8C9.18,11.24 9.75,10.92 10.29,11.07C10.85,11.21 11.17,11.78 11,12.33L10.42,14.58L12.67,14C13.22,13.83 13.79,14.15 13.93,14.71C14.08,15.25 13.76,15.82 13.2,15.96L10.95,16.55L12.6,18.21C13,18.6 13,19.27 12.6,19.67C12.2,20.07 11.54,20.07 11.15,19.67L9.5,18L8.89,20.27C8.75,20.83 8.18,21.14 7.64,21C7.08,20.86 6.77,20.29 6.91,19.74L7.5,17.5L5.26,18.09C4.71,18.23 4.14,17.92 4,17.36M1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16A1,1 0 0,1 18,15A1,1 0 0,1 19,14A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,11.85 3.35,12.61 3.91,13.16C4.27,13.55 4.26,14.16 3.88,14.54C3.5,14.93 2.85,14.93 2.47,14.54C1.56,13.63 1,12.38 1,11Z",
  "mdi:weather-hail": "M6,14A1,1 0 0,1 7,15A1,1 0 0,1 6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16H18A1,1 0 0,1 17,15A1,1 0 0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11A3,3 0 0,0 6,14M10,18A2,2 0 0,1 12,20A2,2 0 0,1 10,22A2,2 0 0,1 8,20A2,2 0 0,1 10,18M14.5,16A1.5,1.5 0 0,1 16,17.5A1.5,1.5 0 0,1 14.5,19A1.5,1.5 0 0,1 13,17.5A1.5,1.5 0 0,1 14.5,16M10.5,12A1.5,1.5 0 0,1 12,13.5A1.5,1.5 0 0,1 10.5,15A1.5,1.5 0 0,1 9,13.5A1.5,1.5 0 0,1 10.5,12Z",
  "mdi:weather-windy": "M4,10A1,1 0 0,1 3,9A1,1 0 0,1 4,8H12A2,2 0 0,0 14,6A2,2 0 0,0 12,4C11.45,4 10.95,4.22 10.59,4.59C10.2,5 9.56,5 9.17,4.59C8.78,4.2 8.78,3.56 9.17,3.17C9.9,2.45 10.9,2 12,2A4,4 0 0,1 16,6A4,4 0 0,1 12,10H4M19,12A1,1 0 0,0 20,11A1,1 0 0,0 19,10C18.72,10 18.47,10.11 18.29,10.29C17.9,10.68 17.27,10.68 16.88,10.29C16.5,9.9 16.5,9.27 16.88,8.88C17.42,8.34 18.17,8 19,8A3,3 0 0,1 22,11A3,3 0 0,1 19,14H5A1,1 0 0,1 4,13A1,1 0 0,1 5,12H19M18,18H4A1,1 0 0,1 3,17A1,1 0 0,1 4,16H18A3,3 0 0,1 21,19A3,3 0 0,1 18,22C17.17,22 16.42,21.66 15.88,21.12C15.5,20.73 15.5,20.1 15.88,19.71C16.27,19.32 16.9,19.32 17.29,19.71C17.47,19.89 17.72,20 18,20A1,1 0 0,0 19,19A1,1 0 0,0 18,18Z",
  "mdi:weather-windy-variant": "M6,6L6.69,6.06C7.32,3.72 9.46,2 12,2A5.5,5.5 0 0,1 17.5,7.5L17.42,8.45C17.88,8.16 18.42,8 19,8A3,3 0 0,1 22,11A3,3 0 0,1 19,14H6A4,4 0 0,1 2,10A4,4 0 0,1 6,6M6,8A2,2 0 0,0 4,10A2,2 0 0,0 6,12H19A1,1 0 0,0 20,11A1,1 0 0,0 19,10H15.5V7.5A3.5,3.5 0 0,0 12,4A3.5,3.5 0 0,0 8.5,7.5V8H6M18,18H4A1,1 0 0,1 3,17A1,1 0 0,1 4,16H18A3,3 0 0,1 21,19A3,3 0 0,1 18,22C17.17,22 16.42,21.66 15.88,21.12C15.5,20.73 15.5,20.1 15.88,19.71C16.27,19.32 16.9,19.32 17.29,19.71C17.47,19.89 17.72,20 18,20A1,1 0 0,0 19,19A1,1 0 0,0 18,18Z",
};

const ISOLATION_CSS = `
.fr-host, .fr-host * { visibility: hidden !important; }
.fr-host [data-fr-show] { visibility: visible !important; }
.fr-host [data-fr-tree], .fr-host [data-fr-tree] * { visibility: visible !important; }
.fr-host [data-fr-hide], .fr-host [data-fr-hide] * { visibility: hidden !important; }
.fr-host [data-fr-plain] { filter: none !important; stroke: none !important; }
`;

export async function run({
  cardSource,
  fixtures,
  litUrl = DEFAULT_LIT_URL,
  width = 380,
} = {}) {
  const environment = { timeZone: null, rasterizer: null, litUrl, tag: null };
  const inconclusive = [];
  environment.timeZone = new Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (environment.timeZone !== TIME_ZONE) {
    inconclusive.push(
      `browser time zone is ${environment.timeZone}, not ${TIME_ZONE}`
    );
  }
  try {
    await rasterizerSelfTest();
    environment.rasterizer = "ok";
  } catch (e) {
    environment.rasterizer = `failed: ${describe(e)}`;
    inconclusive.push(`rasterizer: ${describe(e)}`);
  }
  if (typeof cardSource !== "string" || !Array.isArray(fixtures)) {
    inconclusive.push("run() needs { cardSource: string, fixtures: [] }");
  }
  const results = [];
  if (inconclusive.length === 0) {
    try {
      environment.tag = await defineCandidate(cardSource, litUrl);
    } catch (e) {
      inconclusive.push(`registering the card failed: ${describe(e)}`);
    }
  }
  if (inconclusive.length === 0) {
    const bands = new Map();
    const stripes = new Map();
    for (const fixture of fixtures) {
      results.push(await runFixture(environment.tag, fixture, width, bands, stripes));
    }
  }
  // The travel icon on a mark's temperature only: the fixtures built for it
  // put the icon either side of the mark, and the card's layout exercises one
  // of them.
  const temperatureOnly = (fixtures || []).some(
    (f) => f.expect && f.expect.marks && f.expect.marks.temperature_only
  );
  if (results.length && temperatureOnly && !results.some((r) => r.marks_temperature_only)) {
    inconclusive.push(
      "left_out: no fixture put a travel icon on a weather mark's temperature only (the card's " +
        "temperatures lie on the side no such fixture is built for)"
    );
  }
  // And a travel icon whose final place, not its anchor, is on a mark.
  const movedOnto = (fixtures || []).some(
    (f) => f.expect && f.expect.marks && f.expect.marks.moved_onto !== null && f.expect.marks.moved_onto !== undefined
  );
  if (results.length && movedOnto && !results.some((r) => r.marks_moved_onto)) {
    inconclusive.push(
      "left_out: no fixture moved a travel icon onto a weather mark its anchor's box clears (the " +
        "card's marks are wider or narrower than such a fixture is built for)"
    );
  }
  // `lines`: a run whose fixtures build a label to need more than one line
  // must read one such label.
  const wraps = (fixtures || []).filter(
    (f) => f.expect && f.expect.lines && Object.values(f.expect.lines).includes("wrapped")
  );
  if (results.length && wraps.length && !results.some((r) => r.label_lines_read)) {
    inconclusive.push(
      `lines: no label of more than one line was shown, although ${wraps.map((f) => f.id).join(", ")} build${wraps.length === 1 ? "s" : ""} one`
    );
  }
  const failed = results.some((r) =>
    [r.rings, r.sun_rim, r.travel, r.labels, r.gutter, r.alarm, r.hand, r.weather, r.marks].some((set) =>
      Object.values(set).some((c) => c.status === "fail")
    )
  );
  return {
    ok: inconclusive.length === 0 && !failed && results.length > 0,
    environment,
    inconclusive,
    fixtures: results,
  };
}

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

function describe(e) {
  if (e && e.stack) return String(e.message || e);
  try {
    return JSON.stringify(e);
  } catch (x) {
    return String(e);
  }
}

async function defineCandidate(cardSource, litUrl) {
  const tag =
    "sectograph-card-candidate-" + Math.random().toString(36).slice(2, 10);
  const absoluteLit = new URL(litUrl, location.href).href;
  let lit = 0;
  let source = cardSource.replace(
    /(["'])((?:\.\.?\/)?[^"'\s]*lit-core(?:-[\d.]+)?\.min\.js)\1/g,
    (m, q) => {
      lit += 1;
      return q + absoluteLit + q;
    }
  );
  if (lit !== 1) throw new Error(`expected one Lit import, found ${lit}`);
  let defined = 0;
  source = source.replace(
    /customElements\.(define|get)\(\s*(["'])sectograph-card\2/g,
    (m, call, q) => {
      if (call === "define") defined += 1;
      return `customElements.${call}(${q}${tag}${q}`;
    }
  );
  if (defined !== 1) {
    throw new Error(`expected one sectograph-card definition, found ${defined}`);
  }
  const url = URL.createObjectURL(
    new Blob([source], { type: "text/javascript" })
  );
  try {
    await import(url);
  } finally {
    URL.revokeObjectURL(url);
  }
  await customElements.whenDefined(tag);
  return tag;
}

function freezeClock(instantMs) {
  const RealDate = Date;
  class FrozenDate extends RealDate {
    constructor(...args) {
      if (args.length === 0) super(instantMs);
      else super(...args);
    }
    static now() {
      return instantMs;
    }
  }
  FrozenDate.UTC = RealDate.UTC;
  FrozenDate.parse = RealDate.parse;
  globalThis.Date = FrozenDate;
  return () => {
    globalThis.Date = RealDate;
  };
}

function parseBound(text) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(text));
  if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).getTime();
  return new Date(String(text)).getTime();
}

function fakeHass(fixture) {
  const answer = (msg) => {
    if (
      !(
        msg &&
        msg.type === "call_service" &&
        msg.domain === "calendar" &&
        msg.service === "get_events"
      )
    ) {
      return Promise.reject({ code: "unknown_command", message: "Unknown command." });
    }
    const target =
      (msg.target && msg.target.entity_id) ||
      (msg.service_data && msg.service_data.entity_id);
    const data = msg.service_data || {};
    const winStart = parseBound(data.start_date_time);
    const winEnd = parseBound(data.end_date_time);
    const response = {};
    for (const entity of [].concat(target || [])) {
      const cal = fixture.calendars[entity];
      if (!cal) return Promise.reject({ code: "not_found", message: entity });
      if (cal.fails) {
        return Promise.reject({
          code: "home_assistant_error",
          message: `Calendar ${entity} failed`,
        });
      }
      response[entity] = {
        events: cal.events
          .filter((e) => {
            const s = parseBound(e.start);
            const en = parseBound(e.end);
            if (en === s) return s >= winStart && s < winEnd;
            return en > winStart && s < winEnd;
          })
          .map((e) => ({ ...e, description: null, location: null })),
      };
    }
    return Promise.resolve({ context: { id: "fixture" }, response });
  };
  return {
    states: fixture.states || {},
    language: "en",
    locale: { language: "en", number_format: "language", time_format: "24" },
    config: { time_zone: TIME_ZONE },
    themes: { darkMode: true },
    callWS: answer,
    callService: () => Promise.resolve({}),
    connection: fakeConnection(fixture),
  };
}

// The fake connection's forecast subscription (see the header): the
// fixture's `weather` (entity, forecasts, subscribe answers), its current
// forecast sent once to each open subscription. `log` records each
// subscribe's message and state.
export function fakeConnection(fixture, log = []) {
  const w = fixture.weather || null;
  return {
    log,
    subscribeMessage(cb, msg) {
      const entry = { msg: JSON.parse(JSON.stringify(msg === undefined ? null : msg)), state: "pending" };
      log.push(entry);
      const states = fixture.states || {};
      let error = null;
      if (!msg || msg.type !== "weather/subscribe_forecast") {
        error = { code: "unknown_command", message: "Unknown command." };
      } else if (!w || msg.entity_id !== w.entity || !states[w.entity]) {
        error = { code: "invalid_entity_id", message: `Weather entity not found: ${msg.entity_id}` };
      } else if (msg.forecast_type !== "hourly") {
        error = { code: "forecast_not_supported", message: "Only the hourly forecast is faked" };
      } else if ((w.subscribe || []).some((s) => s.fails)) {
        error = { code: "home_assistant_error", message: "Subscribing failed" };
      }
      if (error) {
        entry.state = "failed";
        return Promise.reject(error);
      }
      entry.state = "open";
      const initial = (w.forecasts || []).filter((f) => f.since === null).map((f) => f.forecast);
      const forecast = initial.length ? initial[initial.length - 1] : null;
      setTimeout(() => {
        if (entry.state === "open") cb({ type: "hourly", forecast: JSON.parse(JSON.stringify(forecast)) });
      }, 0);
      return Promise.resolve(() => {
        entry.state = "closed";
        return Promise.resolve();
      });
    },
  };
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 16));

async function mount(tag, fixture, width) {
  const container = document.createElement("div");
  container.style.cssText =
    `position: fixed; left: 0; top: 0; width: ${width}px; ` +
    "z-index: 2147483647; background: transparent;";
  const el = document.createElement(tag);
  el.setConfig(JSON.parse(JSON.stringify(fixture.config)));
  el.hass = fakeHass(fixture);
  container.appendChild(el);
  document.body.appendChild(container);
  const deadline = performance.now() + MOUNT_TIMEOUT_MS;
  let dial = null;
  while (performance.now() < deadline) {
    await tick();
    dial = el.shadowRoot && el.shadowRoot.querySelector(".outer-clock");
    if (dial && el.data) break;
  }
  if (el.updateComplete) await el.updateComplete;
  await tick();
  // A dial narrower than the card's 380 px default is measured after the
  // first layout (ResizeObserver) and laid out again.
  await tick();
  if (el.updateComplete) await el.updateComplete;
  await tick();
  return {
    el,
    root: el.shadowRoot,
    dial,
    remove: () => container.remove(),
  };
}

// ---------------------------------------------------------------------------
// Rasterizing
// ---------------------------------------------------------------------------

async function rasterizeMarkup(markup, size) {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}">` +
    `<foreignObject x="0" y="0" width="${size}" height="${size}">${markup}` +
    "</foreignObject></svg>";
  const img = new Image();
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0, size, size);
  return ctx.getImageData(0, 0, size, size).data;
}

async function rasterizerSelfTest() {
  const box = document.createElement("div");
  box.setAttribute(
    "style",
    "width: 40px; height: 40px; background: conic-gradient(rgb(255, 0, 0) 25%, transparent 0);"
  );
  const markup = new XMLSerializer().serializeToString(box);
  const data = await rasterizeMarkup(markup, 40);
  const px = (x, y) => Array.from(data.slice((y * 40 + x) * 4, (y * 40 + x) * 4 + 4));
  const topRight = px(30, 8);
  const topLeft = px(8, 8);
  if (!(topRight[0] > 200 && topRight[3] > 200 && topLeft[3] < 20)) {
    throw new Error(
      `conic-gradient probe read ${JSON.stringify({ topRight, topLeft })}`
    );
  }
}

export class Grid {
  constructor(size) {
    this.size = size;
    const c = size / 2;
    const seen = new Map();
    for (let r = 0.5; r < c; r += 1) {
      for (let a = ANGLE_STEP_DEG / 2; a < 360; a += ANGLE_STEP_DEG) {
        const rad = (a * Math.PI) / 180;
        const x = Math.floor(c + r * Math.sin(rad));
        const y = Math.floor(c - r * Math.cos(rad));
        if (x < 0 || y < 0 || x >= size || y >= size) continue;
        const idx = y * size + x;
        if (!seen.has(idx)) seen.set(idx, seen.size);
      }
    }
    this.pixels = Int32Array.from(seen.keys());
    this.index = seen;
    this.radius = new Float64Array(this.pixels.length);
    this.angle = new Float64Array(this.pixels.length);
    for (let i = 0; i < this.pixels.length; i++) {
      const px = (this.pixels[i] % size) + 0.5 - c;
      const py = Math.floor(this.pixels[i] / size) + 0.5 - c;
      this.radius[i] = Math.hypot(px, py);
      this.angle[i] = ((Math.atan2(px, -py) * 180) / Math.PI + 360) % 360;
    }
  }

  // Painted grid entries (alpha above half the peak, so a pixel split
  // evenly by a seam between two shapes counts for neither) of one image.
  mask(data) {
    let peak = 0;
    for (const p of this.pixels) peak = Math.max(peak, data[p * 4 + 3]);
    const threshold = Math.max(ALPHA_FLOOR, peak / 2);
    const out = new Uint8Array(this.pixels.length);
    let count = 0;
    if (peak >= ALPHA_FLOOR) {
      for (let i = 0; i < this.pixels.length; i++) {
        if (data[this.pixels[i] * 4 + 3] > threshold) {
          out[i] = 1;
          count += 1;
        }
      }
    }
    return { flags: out, count, data, threshold };
  }

  // Whether grid entry *i* is painted with all eight neighbours painted
  // too: an interior pixel, never an anti-aliased edge.
  interior(mask, i) {
    if (!mask.flags[i] || !mask.data) return false;
    const p = this.pixels[i];
    const x = p % this.size;
    const y = Math.floor(p / this.size);
    for (let dy = -1; dy <= 1; dy++) {
      for (let dx = -1; dx <= 1; dx++) {
        const nx = x + dx;
        const ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= this.size || ny >= this.size) return false;
        if (mask.data[(ny * this.size + nx) * 4 + 3] <= mask.threshold) {
          return false;
        }
      }
    }
    return true;
  }
}

// An element's text without SVG <title> children (tooltips, not text).
function shownText(el) {
  const clone = el.cloneNode(true);
  for (const t of clone.querySelectorAll("title")) t.remove();
  return (clone.textContent || "").replace(/\s+/g, " ").trim();
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted.length ? sorted[Math.floor(sorted.length / 2)] : NaN;
}

function shared(a, b) {
  let n = 0;
  for (let i = 0; i < a.flags.length; i++) if (a.flags[i] && b.flags[i]) n++;
  return n;
}

function union(masks, length) {
  const flags = new Uint8Array(length);
  let count = 0;
  for (const m of masks) {
    for (let i = 0; i < length; i++) {
      if (m.flags[i] && !flags[i]) {
        flags[i] = 1;
        count += 1;
      }
    }
  }
  return { flags, count, data: null };
}

function collectCss(root) {
  const parts = [];
  for (const sheet of root.adoptedStyleSheets || []) {
    for (const rule of sheet.cssRules) parts.push(rule.cssText);
  }
  for (const style of root.querySelectorAll("style")) {
    parts.push(style.textContent || "");
  }
  return parts.join("\n").replace(/:host\b/g, ".fr-host");
}

class Scene {
  constructor(mounted, size) {
    this.mounted = mounted;
    this.size = size;
    this.grid = new Grid(size);
    this.css = collectCss(mounted.root) + ISOLATION_CSS;
    const live = getComputedStyle(mounted.dial);
    this.inherited = [
      "font-family",
      "font-size",
      "font-weight",
      "line-height",
      "color",
      "letter-spacing",
    ]
      .map((p) => `${p}: ${live.getPropertyValue(p)};`)
      .join(" ");
    this.ids = new Map();
    let n = 0;
    for (const el of [mounted.dial, ...mounted.dial.querySelectorAll("*")]) {
      el.setAttribute("data-fr-id", String(n));
      this.ids.set(el, String(n));
      n += 1;
    }
    // Chrome paints nothing inside a <foreignObject> of the dial's inline
    // SVG once the dial is itself drawn from an SVG image, so each render
    // lifts that HTML out into a box with the same place on screen (see
    // liftForeignObjects).
    const dialRect = mounted.dial.getBoundingClientRect();
    this.lifted = new Map();
    for (const fo of mounted.dial.querySelectorAll("foreignObject")) {
      const m = fo.getScreenCTM();
      if (!m) continue;
      const x = fo.x.baseVal.value;
      const y = fo.y.baseVal.value;
      const e = m.a * x + m.c * y + m.e - dialRect.left;
      const f = m.b * x + m.d * y + m.f - dialRect.top;
      this.lifted.set(this.ids.get(fo), {
        width: fo.width.baseVal.value,
        height: fo.height.baseVal.value,
        transform: `matrix(${[m.a, m.b, m.c, m.d, e, f].join(", ")})`,
      });
    }
  }

  // Replaces each <foreignObject> of *clone* by an absolutely placed box in
  // the dial holding its HTML, transformed to the same place on screen. The
  // box keeps the element's data-fr-id and render marks; it is shown when
  // the element or an ancestor is marked "tree" with no "hide" between.
  liftForeignObjects(clone) {
    for (const fo of [...clone.querySelectorAll("foreignObject")]) {
      const box = this.lifted.get(fo.getAttribute("data-fr-id"));
      if (!box) continue;
      const div = document.createElement("div");
      div.setAttribute(
        "style",
        "position: absolute; left: 0; top: 0; margin: 0; padding: 0; " +
          `width: ${box.width}px; height: ${box.height}px; ` +
          `transform-origin: 0 0; transform: ${box.transform};`
      );
      for (const attr of fo.getAttributeNames()) {
        if (attr.startsWith("data-fr-")) div.setAttribute(attr, fo.getAttribute(attr));
      }
      if (!fo.hasAttribute("data-fr-hide")) {
        for (let node = fo.parentElement; node && node !== clone.parentElement; node = node.parentElement) {
          // The box moves to the dial, out from under its hidden ancestor:
          // it stays hidden even when the dial itself is shown as a tree.
          if (node.hasAttribute("data-fr-hide")) {
            div.setAttribute("data-fr-hide", "");
            break;
          }
          if (node.hasAttribute("data-fr-tree")) {
            div.setAttribute("data-fr-tree", "");
            break;
          }
        }
      }
      div.append(...fo.childNodes);
      fo.remove();
      clone.append(div);
    }
  }

  // Render with only *marks* visible: Map(element -> "show"|"tree"|"hide"), or
  // "plain" for one that "tree" shows, drawn without its filter and stroke.
  async render(marks) {
    const clone = this.mounted.dial.cloneNode(true);
    const byId = new Map();
    for (const el of [clone, ...clone.querySelectorAll("[data-fr-id]")]) {
      byId.set(el.getAttribute("data-fr-id"), el);
    }
    for (const [el, how] of marks) {
      const target = byId.get(this.ids.get(el));
      if (target) target.setAttribute(`data-fr-${how}`, "");
    }
    this.liftForeignObjects(clone);
    clone.style.width = `${this.size}px`;
    clone.style.maxWidth = "none";
    clone.style.margin = "0";
    const host = document.createElement("div");
    host.className = "fr-host";
    host.setAttribute(
      "style",
      `width: ${this.size}px; height: ${this.size}px; ${this.inherited}`
    );
    const style = document.createElement("style");
    style.textContent = this.css;
    host.append(style, clone);
    const markup = new XMLSerializer().serializeToString(host);
    const data = await rasterizeMarkup(markup, this.size);
    return this.grid.mask(data);
  }

  async renderOne(el, how = "show") {
    return this.render(new Map([[el, how]]));
  }

  // The point on screen of grid entry *i*.
  screenPoint(i) {
    const rect = this.mounted.dial.getBoundingClientRect();
    const p = this.grid.pixels[i];
    return {
      x: rect.left + (p % this.size) + 0.5,
      y: rect.top + Math.floor(p / this.size) + 0.5,
    };
  }

  // Up to *count* interior pixels of *mask*, spread evenly, at least two
  // pixels away from any pixel of *exclude* and, given *within*, painted
  // in *within* too.
  samples(mask, exclude, count, within = null) {
    const grid = this.grid;
    const near = (i) => {
      if (!exclude) return false;
      const p = grid.pixels[i];
      const x = p % this.size;
      const y = Math.floor(p / this.size);
      for (let dy = -2; dy <= 2; dy++) {
        for (let dx = -2; dx <= 2; dx++) {
          const j = grid.index.get((y + dy) * this.size + (x + dx));
          if (j !== undefined && exclude.flags[j]) return true;
        }
      }
      return false;
    };
    const hits = [];
    for (let i = 0; i < mask.flags.length; i++) {
      if (within && !within.flags[i]) continue;
      if (grid.interior(mask, i) && !near(i)) hits.push(i);
    }
    if (hits.length === 0 && mask.data) {
      // A shape too thin for an interior pixel (a narrowed bar, a wedge a
      // pixel or two wide) is sampled at its most strongly painted pixels.
      const alpha = (i) => mask.data[grid.pixels[i] * 4 + 3];
      const open = [];
      for (let i = 0; i < mask.flags.length; i++) {
        if (!mask.flags[i] || (within && !within.flags[i]) || near(i)) continue;
        open.push(i);
      }
      const peak = Math.max(0, ...open.map(alpha));
      for (const i of open) if (alpha(i) >= STRONG_SHARE * peak) hits.push(i);
    }
    if (hits.length <= count) return hits;
    const step = hits.length / count;
    return Array.from({ length: count }, (_, k) => hits[Math.floor(k * step)]);
  }

  cleanup() {
    for (const el of this.ids.keys()) el.removeAttribute("data-fr-id");
  }
}

// ---------------------------------------------------------------------------
// Reading the card
// ---------------------------------------------------------------------------

function tooltipOf(el) {
  if (el.hasAttribute && el.hasAttribute("title")) return el.getAttribute("title");
  for (const child of el.children || []) {
    if (child.tagName && child.tagName.toLowerCase() === "title") {
      return child.textContent;
    }
  }
  return null;
}

function tooltipAt(el) {
  for (let node = el; node; node = node.parentElement) {
    const t = tooltipOf(node);
    if (t !== null) return t;
  }
  return null;
}

function displayed(el) {
  for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
    if (node.hasAttribute("hidden")) return false;
    const cs = getComputedStyle(node);
    if (cs.display === "none" || cs.visibility === "hidden") return false;
  }
  return true;
}

// A wedge's label: its element children that carry text (not the
// .continues marker, not an SVG <title>). Its other children (an SVG
// shape, say) are part of the wedge's painted area.
function labelElements(wedge) {
  return [...wedge.children].filter(
    (c) =>
      !c.classList.contains("continues") &&
      c.tagName.toLowerCase() !== "title" &&
      shownText(c) !== ""
  );
}

// Render marks for a wedge's painted area: the wedge and its subtree, less its
// label and continuation markers.
function wedgeMarks(w) {
  return new Map([
    [w.el, "tree"],
    ...labelElements(w.el).map((c) => [c, "hide"]),
    ...w.markers.map((m) => [m, "hide"]),
  ]);
}

function labelText(wedge) {
  return labelElements(wedge)
    .map((c) => c.textContent)
    .join(" ")
    .replace(/\s+/g, " ")
    .trim();
}

function inventory(root) {
  const all = (sel) => [...root.querySelectorAll(sel)].filter(displayed);
  const wedges = all(".event:not(.transit)").map((el) => ({
    el,
    summary: (tooltipOf(el) || labelText(el)).trim(),
    markers: [...el.querySelectorAll(".continues")],
  }));
  return {
    wedges,
    transit: all(".event.transit"),
    marks: all(".overflow-mark"),
    badges: all(".full-day-event"),
    numerals: all(".hour"),
    center: all(".wrapper"),
    sun: all(".sun-marker"),
    markings: all(".marking"),
    travel: all(".travel-icon"),
  };
}

function visibleText(root) {
  const out = [];
  for (const el of root.querySelectorAll("*")) {
    if (!displayed(el)) continue;
    const tag = el.tagName.toLowerCase();
    if (tag === "title" || tag === "style") continue;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;
    if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) continue;
    let opacity = 1;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      opacity *= Number(getComputedStyle(n).opacity);
    }
    if (opacity < 0.2) continue;
    // Only the element's own text: an ancestor's textContent would count a
    // clipped label's hidden characters as visible.
    const own = [...el.childNodes]
      .filter((n) => n.nodeType === Node.TEXT_NODE)
      .map((n) => n.textContent)
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
    if (own) out.push(own);
  }
  return out;
}

// ---------------------------------------------------------------------------
// Time and angles
// ---------------------------------------------------------------------------

function angleOf(date) {
  return (date.getHours() + date.getMinutes() / 60 + date.getSeconds() / 3600) * 15;
}

function span(event, dayStart, dayEnd) {
  const start = new Date(event.start);
  const end = new Date(event.end);
  const a0 = start < dayStart ? 0 : angleOf(start);
  let a1 = end >= dayEnd ? 360 : angleOf(end);
  if (event.zero_duration) a1 = a0;
  return [a0, a1];
}

function inSpan(angle, [a0, a1], tol) {
  if (angle >= a0 - tol && angle <= a1 + tol) return true;
  if (a0 - tol < 0 && angle >= 360 + a0 - tol) return true;
  if (a1 + tol > 360 && angle <= a1 + tol - 360) return true;
  return false;
}

// The mean dial angle of a mask's painted pixels.
function meanAngle(grid, mask) {
  let sx = 0;
  let sy = 0;
  for (let i = 0; i < mask.flags.length; i++) {
    if (!mask.flags[i]) continue;
    const rad = (grid.angle[i] * Math.PI) / 180;
    sx += Math.sin(rad);
    sy += Math.cos(rad);
  }
  return ((Math.atan2(sx, sy) * 180) / Math.PI + 360) % 360;
}

function angularDistance(a, b) {
  const d = Math.abs(a - b) % 360;
  return Math.min(d, 360 - d);
}

function overlaps(a, b) {
  return (
    new Date(a.start) < new Date(b.end) && new Date(b.start) < new Date(a.end)
  );
}

// ---------------------------------------------------------------------------
// One fixture
// ---------------------------------------------------------------------------

class Verdicts {
  constructor(names = RING_CHECKS) {
    this.checks = {};
    for (const c of names) {
      this.checks[c] = { status: "not exercised", detail: [] };
    }
  }

  failAll(detail) {
    for (const c of Object.keys(this.checks)) this.check(c, false, detail);
  }

  check(name, ok, detail) {
    const c = this.checks[name];
    if (c.status !== "fail") c.status = ok ? "pass" : "fail";
    if (!ok && c.detail.length < 12) c.detail.push(detail);
  }
}

async function runFixture(tag, fixture, defaultWidth, bands = new Map(), stripes = new Map()) {
  const v = new Verdicts();
  const s = new Verdicts(SUN_RIM_CHECKS);
  const t = new Verdicts(TRAVEL_CHECKS);
  const l = new Verdicts(LABEL_CHECKS);
  const g = new Verdicts(GUTTER_CHECKS);
  const a = new Verdicts(ALARM_CHECKS);
  const h = new Verdicts(HAND_CHECKS);
  const wv = new Verdicts(WEATHER_CHECKS);
  const mv = new Verdicts(MARK_CHECKS);
  let temperatureOnly = false;
  let movedOnto = false;
  const width = fixture.width || defaultWidth;
  const now = new Date(fixture.frames[0]).getTime();
  const restore = freezeClock(now);
  let mounted = null;
  let scene = null;
  const result = () => ({
    id: fixture.id,
    about: fixture.about,
    width,
    rings: v.checks,
    sun_rim: s.checks,
    travel: t.checks,
    labels: l.checks,
    gutter: g.checks,
    alarm: a.checks,
    hand: h.checks,
    weather: wv.checks,
    marks: mv.checks,
    marks_temperature_only: temperatureOnly,
    marks_moved_onto: movedOnto,
    label_outcomes: outcomes,
    get label_lines_read() {
      return outcomes.some((o) => Array.isArray(o.lines) && o.lines.length >= 2);
    },
  });
  const outcomes = [];
  try {
    mounted = await mount(tag, fixture, width);
    if (!mounted.dial) {
      v.failAll("inconclusive: no dial rendered");
      s.failAll("inconclusive: no dial rendered");
      t.failAll("inconclusive: no dial rendered");
      l.failAll("inconclusive: no dial rendered");
      g.failAll("inconclusive: no dial rendered");
      a.failAll("inconclusive: no dial rendered");
      h.failAll("inconclusive: no dial rendered");
      if (fixture.expect.weather) wv.failAll("inconclusive: no dial rendered");
      if (fixture.expect.marks) mv.failAll("inconclusive: no dial rendered");
      return result();
    }
    const size = Math.round(mounted.dial.getBoundingClientRect().width);
    scene = new Scene(mounted, size);
    const measured = await measure(scene, fixture, v);
    await measureSunRim(scene, fixture, s, measured);
    await measureAlarm(scene, fixture, a, measured, () =>
      controlBand(tag, fixture, width, bands)
    );
    await measureTravel(scene, fixture, t, measured, a);
    await weatherStripes(scene, fixture, measured, stripes, width);
    await measureGutter(scene, fixture, g, measured, () =>
      controlBand(tag, fixture, width, bands)
    );
    await measureHand(scene, h, measured);
    await measureWeather(scene, fixture, wv, measured, () =>
      controlNoWeather(tag, fixture, width), stripes, width
    );
    await measureMarks(scene, fixture, mv, measured, () =>
      controlMarks(tag, fixture, width)
    );
    measureUpright(scene, fixture, g, measured);
    temperatureOnly = Boolean(measured.marksTemperatureOnly);
    movedOnto = Boolean(measured.marksMovedOnto);
    await measureLabels(scene, fixture, l, measured, outcomes);
    scene.cleanup();
    scene = null;
    mounted.remove();
    mounted = null;
    await pressChecks(tag, fixture, width, v, s);
    await pressTravel(tag, fixture, width, t, measured.travelPress || []);
    await pressLabels(tag, fixture, width, l, measured.hiddenLabels || []);
    await pressAlarm(tag, fixture, width, a, measured.alarmPress || []);
    await pressMarks(tag, fixture, width, mv, measured.marksPress || []);
  } catch (e) {
    v.failAll(`inconclusive: ${describe(e)}`);
    s.failAll(`inconclusive: ${describe(e)}`);
    t.failAll(`inconclusive: ${describe(e)}`);
    l.failAll(`inconclusive: ${describe(e)}`);
    g.failAll(`inconclusive: ${describe(e)}`);
    a.failAll(`inconclusive: ${describe(e)}`);
    h.failAll(`inconclusive: ${describe(e)}`);
    if (fixture.expect.weather) wv.failAll(`inconclusive: ${describe(e)}`);
    if (fixture.expect.marks) mv.failAll(`inconclusive: ${describe(e)}`);
  } finally {
    if (scene) scene.cleanup();
    if (mounted) mounted.remove();
    restore();
  }
  return result();
}

async function measure(scene, fixture, v) {
  const inv = inventory(scene.mounted.root);
  const length = scene.grid.pixels.length;
  const expectEvents = fixture.expect.events;
  const dayStart = new Date(fixture.frames[0]);
  dayStart.setHours(0, 0, 0, 0);
  const dayEnd = new Date(dayStart);
  dayEnd.setDate(dayEnd.getDate() + 1);

  // Fixed parts of the dial.
  const numerals = await scene.render(new Map(inv.numerals.map((e) => [e, "tree"])));
  const center = await scene.render(new Map(inv.center.map((e) => [e, "tree"])));
  const fixedOk = numerals.count > 0 && center.count > 0;

  // Event wedges, by summary.
  const bySummary = new Map();
  for (const w of inv.wedges) {
    if (!bySummary.has(w.summary)) bySummary.set(w.summary, []);
    bySummary.get(w.summary).push(w);
  }
  const shown = [];
  for (const e of expectEvents) {
    // A wedge is named by its trimmed tooltip (a blank summary names "").
    const hits = bySummary.get(e.summary.trim()) || [];
    if (e.overflow) {
      v.check("overflow_marks", hits.length === 0, `overflow event ${e.summary} renders a wedge`);
      continue;
    }
    if (hits.length !== 1) {
      v.check("wedges", false, `${hits.length} wedges for ${e.summary}`);
      continue;
    }
    const w = hits[0];
    w.event = e;
    w.span = span(e, dayStart, dayEnd);
    w.mask = await scene.render(wedgeMarks(w));
    const labelMarks = new Map(labelElements(w.el).map((c) => [c, "tree"]));
    w.label = labelMarks.size ? await scene.render(labelMarks) : union([], length);
    w.markerMasks = [];
    for (const m of w.markers) w.markerMasks.push(await scene.renderOne(m, "tree"));
    let rmin = Infinity;
    let rmax = -Infinity;
    for (let i = 0; i < length; i++) {
      if (!w.mask.flags[i]) continue;
      rmin = Math.min(rmin, scene.grid.radius[i]);
      rmax = Math.max(rmax, scene.grid.radius[i]);
    }
    w.band = [rmin, rmax];
    shown.push(w);
  }
  const marks = [];
  for (const el of inv.marks) {
    marks.push({ el, mask: await scene.renderOne(el, "tree"), tooltip: tooltipOf(el) || "" });
  }
  // What takes the pointer over a wedge: the "+N" marks and the boxes of
  // the icons that sit in their wedges.
  const onTop = union([...marks.map((m) => m.mask), wedgeIconMask(scene, fixture)], length);
  const badges = inv.badges.length
    ? await scene.render(new Map(inv.badges.map((e) => [e, "tree"])))
    : union([], length);
  const transit = [];
  for (const el of inv.transit) {
    transit.push({ el, mask: await scene.renderOne(el, "tree") });
  }

  // No two event wedges share painted area. For overlapping events that is
  // `overlaps`; for any other pair (ring-mates side by side, zero-duration
  // marks at one instant) the shared part would hover as the one drawn on top,
  // against `wedges`. Transit wedges sit beneath event wedges.
  for (let i = 0; i < shown.length; i++) {
    for (let j = i + 1; j < shown.length; j++) {
      const a = shown[i];
      const b = shown[j];
      const n = shared(a.mask, b.mask);
      v.check(
        overlaps(a.event, b.event) ? "overlaps" : "wedges",
        a.mask.count > 0 && b.mask.count > 0 && n <= COVER_TOLERANCE_PX,
        `${a.summary} and ${b.summary} share ${n} painted px ` +
          `(${a.mask.count} / ${b.mask.count} painted)`
      );
    }
  }
  for (const t of transit) {
    for (const w of shown) {
      if (shared(t.mask, w.mask) <= COVER_TOLERANCE_PX) continue;
      const joint = await scene.render(new Map([[t.el, "tree"], ...wedgeMarks(w)]));
      const share = eventOnTopShare(scene.grid, w.mask, t.mask, joint);
      v.check(
        "overlaps",
        share >= STACKING_SHARE,
        `transit over ${w.summary}: event on top at ${(share * 100).toFixed(0)}% of shared px`
      );
    }
  }

  // The sun markers sit at the dial day's sunrise and sunset and cover no hour
  // numeral and no event wedge or label.
  const sun = fixture.expect.sun;
  if (sun) {
    for (const kind of ["rise", "set"]) {
      const els = inv.sun.filter((el) => el.getAttribute("data-kind") === kind);
      v.check("sun_markers", els.length === 1, `${els.length} .sun-marker[data-kind=${kind}] shown`);
      if (els.length !== 1) continue;
      const mask = await scene.renderOne(els[0], "tree");
      if (mask.count === 0) {
        v.check("sun_markers", false, `inconclusive: the ${kind} marker paints nothing`);
        continue;
      }
      const want = angleOf(new Date(sun[kind]));
      const got = meanAngle(scene.grid, mask);
      v.check(
        "sun_markers",
        angularDistance(got, want) <= SUN_ANGLE_TOLERANCE_DEG,
        `${kind} marker paints at ${got.toFixed(2)} deg, want ${want.toFixed(2)}`
      );
      const n = shared(mask, numerals);
      v.check("sun_markers", n <= COVER_TOLERANCE_PX, `${kind} marker covers the numerals (${n} px)`);
      for (const w of shown) {
        const k = shared(mask, w.mask);
        v.check("sun_markers", k <= COVER_TOLERANCE_PX, `${kind} marker covers ${w.summary} (${k} px)`);
        const l = shared(mask, w.label);
        v.check("sun_markers", l <= COVER_TOLERANCE_PX, `${kind} marker covers the label of ${w.summary} (${l} px)`);
      }
    }
  }

  // Rings and transit wedges lie between the center display and the numerals,
  // both uncovered; transit keeps colour and opacity.
  if (!fixedOk) {
    v.check("ring_band", false, "inconclusive: numerals or center display paint nothing");
  }
  const ringParts = [
    ...shown.map((w) => [w.summary, w.mask]),
    ...shown.flatMap((w) => w.markerMasks.map((m) => [`${w.summary} marker`, m])),
    ...marks.map((m) => [`mark ${shownText(m.el)}`, m.mask]),
    ...transit.map((t, k) => [`transit ${k}`, t.mask]),
  ];
  for (const [name, mask] of ringParts) {
    const n = shared(mask, numerals);
    const c = shared(mask, center);
    v.check("ring_band", n <= COVER_TOLERANCE_PX, `${name} covers the numerals (${n} px)`);
    v.check("ring_band", c <= COVER_TOLERANCE_PX, `${name} covers the center display (${c} px)`);
  }
  // Colour and opacity as painted: the median of the isolated transit
  // wedge's interior pixels (alpha is the effective opacity).
  const windows = fixture.expect.transit || [];
  for (const [k, t] of transit.entries()) {
    const interior = [];
    for (let i = 0; i < length; i++) {
      if (scene.grid.interior(t.mask, i)) interior.push(scene.grid.pixels[i] * 4);
    }
    const pastWindow = windows[k] && new Date(windows[k].start) < new Date(fixture.frames[0]);
    const want = pastWindow ? TRANSIT_OPACITY.past : TRANSIT_OPACITY.upcoming;
    const got = [0, 1, 2, 3].map((c) => median(interior.map((p) => t.mask.data[p + c])));
    const ok =
      interior.length > 0 &&
      Math.abs(got[3] / 255 - want) <= 0.03 &&
      TRANSIT_RGB.every((c, n) => Math.abs(got[n] - c) <= 8);
    v.check("ring_band", ok, `transit ${k} paints rgba(${got.join(", ")}), want ${TRANSIT_RGB} at ${want}`);
  }

  // Continuation markers within their ring, covering no numeral and no other
  // event's wedge.
  for (const w of shown) {
    const continues = new Date(w.event.end) >= dayEnd;
    if (!continues) continue;
    if (w.markerMasks.length === 0) {
      v.check("midnight_arrows", false, `${w.summary} continues past midnight with no .continues marker`);
      continue;
    }
    for (const m of w.markerMasks) {
      if (m.count === 0) {
        v.check("midnight_arrows", false, `inconclusive: ${w.summary} marker paints nothing`);
        continue;
      }
      let outside = 0;
      for (let i = 0; i < length; i++) {
        if (!m.flags[i]) continue;
        const r = scene.grid.radius[i];
        if (r < w.band[0] - BAND_TOLERANCE_PX || r > w.band[1] + BAND_TOLERANCE_PX) outside++;
      }
      v.check("midnight_arrows", outside <= COVER_TOLERANCE_PX, `${w.summary} marker: ${outside} px outside its ring`);
      const n = shared(m, numerals);
      v.check("midnight_arrows", n <= COVER_TOLERANCE_PX, `${w.summary} marker covers numerals (${n} px)`);
      for (const other of shown) {
        if (other === w) continue;
        const k = shared(m, other.mask);
        v.check("midnight_arrows", k <= COVER_TOLERANCE_PX, `${w.summary} marker covers ${other.summary} (${k} px)`);
      }
    }
  }

  // One "+N" mark per stretch, covering no label, whose hover lists the
  // stretch.
  const stretches = fixture.expect.stretches;
  if (stretches.length || marks.length) {
    v.check("overflow_marks", marks.length === stretches.length, `${marks.length} marks for ${stretches.length} stretches`);
    for (let i = 0; i < marks.length; i++) {
      for (let j = i + 1; j < marks.length; j++) {
        const n = shared(marks[i].mask, marks[j].mask);
        v.check(
          "overflow_marks",
          n <= COVER_TOLERANCE_PX,
          `marks ${JSON.stringify(marks[i].tooltip)} and ${JSON.stringify(marks[j].tooltip)} share ${n} painted px`
        );
      }
    }
    for (const stretch of stretches) {
      const hit = marks.find((m) => stretch.every((s) => m.tooltip.includes(s)));
      if (!hit) {
        v.check("overflow_marks", false, `no mark lists ${stretch.join(", ")}`);
        continue;
      }
      v.check("overflow_marks", shownText(hit.el) === `+${stretch.length}`, `mark text ${shownText(hit.el)}`);
      v.check("overflow_marks", hit.mask.count > 0, `inconclusive: mark for ${stretch[0]} paints nothing`);
      for (const w of shown) {
        const n = shared(hit.mask, w.label);
        v.check("overflow_marks", n <= COVER_TOLERANCE_PX, `mark covers the label of ${w.summary} (${n} px)`);
      }
      for (const i of scene.samples(hit.mask, null, HOVER_SAMPLES)) {
        const { x, y } = scene.screenPoint(i);
        const top = scene.mounted.root.elementsFromPoint(x, y)[0];
        const tip = top ? tooltipAt(top) || "" : "";
        v.check("overflow_marks", stretch.every((s) => tip.includes(s)), `hover on mark at ${x},${y} shows ${JSON.stringify(tip)}`);
      }
    }
  }

  // Labels inside their ring and span, covering no other wedge, truncated with
  // an ellipsis when clipped; hover shows the full summary; zero-duration
  // marks visible at their time.
  for (const w of shown) {
    let outside = 0;
    for (let i = 0; i < length; i++) {
      if (!w.label.flags[i]) continue;
      const r = scene.grid.radius[i];
      const inBand = r >= w.band[0] - BAND_TOLERANCE_PX && r <= w.band[1] + BAND_TOLERANCE_PX;
      if (!inBand || !inSpan(scene.grid.angle[i], w.span, ANGLE_TOLERANCE_DEG)) outside++;
    }
    v.check("wedges", outside <= COVER_TOLERANCE_PX, `label of ${w.summary}: ${outside} px outside its ring and span`);
    if (labelElements(w.el).some(displayed)) {
      v.check("wedges", w.label.count > 0, `label of ${w.summary} is shown but paints nothing`);
    }
    for (const other of shown) {
      if (other === w) continue;
      const n = shared(w.label, other.mask);
      v.check("wedges", n <= COVER_TOLERANCE_PX, `label of ${w.summary} covers ${other.summary} (${n} px)`);
    }
    // A label cut short ends in "…". The label is read whole: its text
    // carriers' own text in document order, joined by single spaces, so a
    // line of a label of several lines is not a cut.
    const parts = [];
    let clippedNode = false;
    for (const el of labelElements(w.el)) {
      for (const node of [el, ...el.querySelectorAll("*")]) {
        if (!displayed(node) || !(node.textContent || "").trim()) continue;
        const tag = node.tagName.toLowerCase();
        if (tag === "title" || tag === "style") continue;
        // Clipped: a box that hides its overflowing text. Text overflowing
        // a box that does not clip it is caught by the containment check.
        const cs = getComputedStyle(node);
        const clipped =
          cs.overflowX !== "visible" &&
          node.clientWidth > 0 &&
          node.scrollWidth > node.clientWidth + 1;
        if (clipped) {
          clippedNode = true;
          v.check("wedges", cs.textOverflow === "ellipsis", `label of ${w.summary} is clipped without an ellipsis`);
        }
        for (const child of node.childNodes) {
          if (child.nodeType === Node.TEXT_NODE && child.textContent.trim()) parts.push(child.textContent);
        }
      }
    }
    const text = parts.join(" ").replace(/\s+/g, " ").trim();
    const title = titleOf(w.summary);
    const shortened = text !== "" && text !== title && title.includes(text.replace(/…$/, "")) && text.length < title.length;
    if (!clippedNode && shortened) {
      v.check("wedges", text.endsWith("…"), `label of ${w.summary} is cut to ${JSON.stringify(text)} without an ellipsis`);
    }
    if (w.event.zero_duration) {
      const at = w.span[0];
      let far = 0;
      for (let i = 0; i < length; i++) {
        if (!w.mask.flags[i]) continue;
        const arc = (scene.grid.radius[i] * angularDistance(scene.grid.angle[i], at) * Math.PI) / 180;
        if (arc > ZERO_MARK_ARC_PX) far++;
      }
      v.check("wedges", w.mask.count >= ZERO_MARK_MIN_PX, `zero-duration ${w.summary} paints ${w.mask.count} px`);
      v.check("wedges", far <= COVER_TOLERANCE_PX, `zero-duration ${w.summary}: ${far} px away from its time`);
    } else {
      v.check("wedges", w.mask.count > 0, `inconclusive: ${w.summary} paints nothing`);
    }
    const hovered = [
      ...scene.samples(w.mask, onTop, HOVER_SAMPLES),
      ...scene.samples(w.mask, onTop, HOVER_SAMPLES / 2, badges),
    ];
    for (const i of hovered) {
      const { x, y } = scene.screenPoint(i);
      const top = scene.mounted.root.elementsFromPoint(x, y)[0];
      const tip = top ? tooltipAt(top) : null;
      // The full summary (a blank one included), not the trimmed name.
      v.check("wedges", tip === w.event.summary, `hover on ${JSON.stringify(w.event.summary)} at ${x},${y} shows ${JSON.stringify(tip)}`);
    }
  }
  return { inv, numerals, shown, transit, marks };
}

// ---------------------------------------------------------------------------
// The sun icons and the day/night rim
// ---------------------------------------------------------------------------

function pathTokens(d) {
  const tokens =
    String(d || "").match(/[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?/g) || [];
  return tokens.map((t) => (/^[A-Za-z]$/.test(t) ? t : Number(t)));
}

function samePath(a, b) {
  const x = pathTokens(a);
  const y = pathTokens(b);
  return x.length === y.length && x.every((t, i) => t === y[i]);
}

// Elements in *marker* (itself included) carrying *name* as an attribute
// value.
function carriers(marker, name) {
  return [marker, ...marker.querySelectorAll("*")].filter((el) =>
    el.getAttributeNames().some((a) => (el.getAttribute(a) || "").trim() === name)
  );
}

// The <path> drawing *kind*'s icon inside an element that carries its name.
function iconPath(marker, kind) {
  const icon = SUN_ICONS[kind];
  for (const el of carriers(marker, icon.name)) {
    for (const p of [el, ...el.querySelectorAll("path")]) {
      if (p.tagName.toLowerCase() === "path" && samePath(p.getAttribute("d"), icon.path)) {
        return p;
      }
    }
  }
  return null;
}

// The icon box: the MDI 24-unit grid at the drawn path's scale on screen.
function iconBoxPx(path) {
  const m = path.getScreenCTM();
  if (!m) return 0;
  return MDI_GRID_UNITS * Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
}

// Whether *text* names *label* and a time within SUN_TIME_TOLERANCE_MIN of
// the local time of *truth* (ISO).
function namesTime(text, label, truth) {
  if (!text || !text.toLowerCase().includes(label.toLowerCase())) return false;
  const t = new Date(truth);
  const want = t.getHours() * 60 + t.getMinutes();
  for (const m of text.matchAll(/\b(\d{1,2})[:.](\d{2})\b/g)) {
    const got = Number(m[1]) * 60 + Number(m[2]);
    if (Math.abs(got - want) <= SUN_TIME_TOLERANCE_MIN) return true;
  }
  return false;
}

function rgbaAt(data, pixel) {
  const o = pixel * 4;
  return [data[o], data[o + 1], data[o + 2], data[o + 3]];
}

function gap(a, b) {
  return Math.max(...[0, 1, 2].map((k) => Math.abs(a[k] - b[k])));
}

function medianRgb(colors) {
  if (!colors.length) return null;
  return [0, 1, 2].map((k) => median(colors.map((c) => c[k])));
}

// *top* (RGBA, 0..255) painted over the opaque *bottom* (RGB).
function over(top, bottom) {
  const a = top[3] / 255;
  return [0, 1, 2].map((k) => top[k] * a + bottom[k] * (1 - a));
}

function luminance(rgb) {
  const lin = (v) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
}

function contrastOf(a, b) {
  const x = luminance(a);
  const y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

function hex(rgb) {
  return rgb
    ? "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("")
    : "none";
}

// Whether the rim changes pixel (x, y) of the image (any pixel, not only
// the polar grid's).
function rimChanges(renders, size, x, y) {
  if (x < 0 || y < 0 || x >= size || y >= size) return false;
  const p = y * size + x;
  const a = rgbaAt(renders.withRim.data, p);
  const b = rgbaAt(renders.withoutRim.data, p);
  return Math.max(gap(a, b), Math.abs(a[3] - b[3])) > RIM_DIFF_CHANNEL;
}

// Grid entry *i* lies inside the rim's footprint with all eight neighbour
// pixels in it too: never an anti-aliased edge.
function rimInterior(grid, renders, i) {
  const p = grid.pixels[i];
  const x = p % grid.size;
  const y = Math.floor(p / grid.size);
  for (let dy = -1; dy <= 1; dy++) {
    for (let dx = -1; dx <= 1; dx++) {
      if (!rimChanges(renders, grid.size, x + dx, y + dy)) return false;
    }
  }
  return true;
}

// The RIM_HIDE painters of the dial, but those of *keep*: each selector's
// elements, and for ALARM_PAINTER the alarm icons' painters.
function rimHidden(scene, keep = null) {
  const root = scene.mounted.root;
  return RIM_HIDE.filter((sel) => sel !== keep).flatMap((sel) =>
    sel === ALARM_PAINTER
      ? alarmIcons(root, scene.mounted.dial).inDial.map((i) => i.el)
      : [...root.querySelectorAll(sel)]
  );
}

// The dial with every painter but the rim and the RIM_HIDE painters
// matching *selector* hidden: those painters and the rim, each where the
// card paints it.
async function rimRenderShowing(scene, selector) {
  const hide = rimHidden(scene, selector).map((e) => [e, "hide"]);
  return scene.render(new Map([[scene.mounted.dial, "tree"], ...hide]));
}

// The dial with every painter but the rim hidden, with and without the
// .rim elements; the rim's footprint is where the two differ.
async function rimRenders(scene) {
  const root = scene.mounted.root;
  const dial = scene.mounted.dial;
  const hide = rimHidden(scene).map((e) => [e, "hide"]);
  const withRim = await scene.render(new Map([[dial, "tree"], ...hide]));
  const rims = [...root.querySelectorAll(".rim")];
  const withoutRim = await scene.render(
    new Map([[dial, "tree"], ...hide, ...rims.map((e) => [e, "hide"])])
  );
  const renders = { withRim, withoutRim, edge: scene.size / 2 - 1.5 };
  return { ...renders, footprint: rimFootprint(scene.grid, renders) };
}

// The rim's footprint on *grid*: the entries, out to `renders.edge`, whose
// pixel `renders.withRim` and `renders.withoutRim` paint differently.
export function rimFootprint(grid, renders) {
  const flags = new Uint8Array(grid.pixels.length);
  let count = 0;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (grid.radius[i] > renders.edge) continue;
    const p = grid.pixels[i];
    if (rimChanges(renders, grid.size, p % grid.size, Math.floor(p / grid.size))) {
      flags[i] = 1;
      count += 1;
    }
  }
  return { flags, count, data: null };
}

// The rim's colour per RIM_BIN_DEG: the median of the footprint's interior
// pixels in the bin, else the dial's own colour.
function rimProfile(scene, renders) {
  const grid = scene.grid;
  const bins = Array.from({ length: Math.round(360 / RIM_BIN_DEG) }, () => []);
  const plain = [];
  for (let i = 0; i < grid.pixels.length; i++) {
    if (grid.radius[i] > renders.edge) continue;
    const p = grid.pixels[i];
    if (!renders.footprint.flags[i]) {
      if (grid.radius[i] > scene.size / 4) plain.push(rgbaAt(renders.withoutRim.data, p));
      continue;
    }
    if (!rimInterior(grid, renders, i)) continue;
    const k = Math.floor(grid.angle[i] / RIM_BIN_DEG) % bins.length;
    bins[k].push(rgbaAt(renders.withRim.data, p));
  }
  const dial = medianRgb(plain) || DIAL_DARK;
  return bins.map((px, k) => ({
    angle: (k + 0.5) * RIM_BIN_DEG,
    rgb: px.length ? medianRgb(px) : dial,
  }));
}

// Bins strictly inside the arc *a0*..*a1* (a1 may pass 360) by the
// tolerance, ordered from a0.
function arcBins(profile, a0, a1) {
  const tol = RIM_ANGLE_TOLERANCE_DEG + RIM_BIN_DEG / 2;
  return profile
    .map((b) => ({ ...b, at: b.angle >= a0 + tol ? b.angle : b.angle + 360 }))
    .filter((b) => b.at >= a0 + tol && b.at <= a1 - tol)
    .sort((x, y) => x.at - y.at);
}

function progressOf(c, night, day) {
  const d = [0, 1, 2].map((k) => day[k] - night[k]);
  const norm = d.reduce((acc, x) => acc + x * x, 0);
  if (!norm) return 0;
  return [0, 1, 2].reduce((acc, k) => acc + (c[k] - night[k]) * d[k], 0) / norm;
}

// `twilight_rim` ("gradient") and `plain_rim` ("switch"): the rim's colours
// by angle.
function judgeRim(expect, profile, footprint, s) {
  const A = (iso) => angleOf(new Date(iso));
  const gradient = expect.mode === "gradient";
  const crit = gradient ? "twilight_rim" : "plain_rim";
  const rise = A(expect.rise);
  const set = A(expect.set);
  const [n0, n1] = gradient ? [A(expect.dusk), A(expect.dawn) + 360] : [set, rise + 360];
  s.check(crit, footprint.count > 0, "the rim is not colored: no .rim changes a pixel");
  const days = arcBins(profile, rise, set);
  const nights = arcBins(profile, n0, n1);
  const day = medianRgb(days.map((b) => b.rgb));
  const night = medianRgb(nights.map((b) => b.rgb));
  if (!day || !night) {
    s.check(crit, false, "inconclusive: no day or night bins");
    return { colored: false };
  }
  for (const b of days) {
    s.check(crit, gap(b.rgb, day) <= RIM_SAME_CHANNEL, `day at ${b.angle} deg is ${hex(b.rgb)}, not the day colour ${hex(day)}`);
  }
  for (const b of nights) {
    s.check(crit, gap(b.rgb, night) <= RIM_SAME_CHANNEL, `night at ${b.angle} deg is ${hex(b.rgb)}, not the night colour ${hex(night)}`);
  }
  const ratio = contrastOf(day, night);
  s.check(crit, ratio >= DAY_NIGHT_CONTRAST, `day ${hex(day)} and night ${hex(night)} contrast ${ratio.toFixed(2)}:1`);
  if (gradient) {
    const stretches = [
      ["dawn twilight", A(expect.dawn), rise, true],
      ["dusk twilight", set, A(expect.dusk), false],
    ];
    for (const [name, a0, a1, rising] of stretches) {
      const bins = arcBins(profile, a0, a1);
      s.check(crit, bins.length > 0, `inconclusive: no ${name} bins`);
      let last = null;
      for (const b of bins) {
        const flat = gap(b.rgb, night) <= RIM_SAME_CHANNEL || gap(b.rgb, day) <= RIM_SAME_CHANNEL;
        s.check(crit, !flat, `${name} at ${b.angle} deg is ${hex(b.rgb)}, the day or night colour`);
        const t = progressOf(b.rgb, night, day);
        s.check(crit, t > 0 && t < 1, `${name} at ${b.angle} deg is ${hex(b.rgb)}, not between night and day`);
        if (last !== null) {
          const back = rising ? last - t : t - last;
          s.check(crit, back <= RIM_PROGRESS_SLACK, `${name} turns back at ${b.angle} deg`);
        }
        last = t;
      }
    }
  }
  return { colored: footprint.count > 0 && ratio >= DAY_NIGHT_CONTRAST };
}

// `plain_rim` ("none"): the dial with every other painter hidden is the
// dark, uncoloured dial.
function judgeNone(scene, renders, s) {
  const grid = scene.grid;
  let bad = 0;
  let first = null;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (grid.radius[i] > renders.edge) continue;
    const px = rgbaAt(renders.withRim.data, grid.pixels[i]);
    if (gap(px, DIAL_DARK) > RIM_SAME_CHANNEL || px[3] < 250) {
      bad += 1;
      if (!first) first = { px, angle: grid.angle[i], radius: grid.radius[i] };
    }
  }
  s.check(
    "plain_rim",
    bad <= COVER_TOLERANCE_PX,
    first
      ? `the dial is not the dark, uncoloured dial: ${bad} px differ, first ${hex(first.px)} at ${first.angle.toFixed(1)} deg, r ${first.radius.toFixed(1)}`
      : "dial ok"
  );
}

// The strongly painted pixels of *mask* (an isolated render of ticks or an
// icon), split into groups. *joint* is the rim render with those painters
// shown as well. Where the rim lies under a strong pixel, the joint pixel must
// be *mask* painted over the rim (not the rim over it) at STACKING_SHARE of
// them; each group's colour, as the joint render paints it, is checked against
// every rim colour under its painted area. The verdicts go to the check *crit*
// of *s* (`rim_contrast`, or the gutter's `ticks`).
function contrastOnRim(scene, mask, joint, renders, groupOf, what, s, crit = "rim_contrast", minimum = RIM_ICON_CONTRAST) {
  const grid = scene.grid;
  let peak = 0;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (mask.flags[i]) peak = Math.max(peak, mask.data[grid.pixels[i] * 4 + 3]);
  }
  const groups = new Map();
  const entry = (k) => {
    if (!groups.has(k)) groups.set(k, { strong: [], under: [], onRim: 0, onTop: 0 });
    return groups.get(k);
  };
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!mask.flags[i]) continue;
    const p = grid.pixels[i];
    const g = entry(groupOf(i));
    const rim = rgbaAt(renders.withRim.data, p);
    const onRim = renders.footprint.flags[i];
    if (onRim) g.under.push(rim);
    const top = rgbaAt(mask.data, p);
    if (top[3] < STRONG_SHARE * peak) continue;
    const seen = rgbaAt(joint.data, p);
    g.strong.push(seen);
    if (onRim) {
      g.onRim += 1;
      if (gap(seen, over(top, rim)) <= RIM_SAME_CHANNEL) g.onTop += 1;
    }
  }
  let checked = 0;
  for (const [k, g] of groups) {
    if (!g.under.length || !g.strong.length) continue;
    checked += 1;
    if (g.onRim > 0) {
      s.check(
        crit,
        g.onTop >= STACKING_SHARE * g.onRim,
        `${what(k)} paints over the rim at ${((g.onTop / g.onRim) * 100).toFixed(0)}% of ${g.onRim} strong px on it`
      );
    }
    const color = medianRgb(g.strong);
    let worst = null;
    let low = Infinity;
    for (const rim of g.under) {
      const c = contrastOf(color, rim);
      if (c < low) {
        low = c;
        worst = rim;
      }
    }
    s.check(crit, low >= minimum, `${what(k)} ${hex(color)} on rim ${hex(worst)}: ${low.toFixed(2)}:1`);
  }
  return checked;
}

async function measureSunRim(scene, fixture, s, measured) {
  const { inv, numerals, shown, transit } = measured;
  const rimExpect = fixture.expect.rim;
  const colouredRim = rimExpect && rimExpect.mode !== "none";
  const sun = fixture.expect.sun;
  const icons = [];
  if (sun) {
    for (const kind of ["rise", "set"]) {
      const icon = SUN_ICONS[kind];
      const els = inv.sun.filter((el) => el.getAttribute("data-kind") === kind);
      s.check("sun_icons", els.length === 1, `${els.length} .sun-marker[data-kind=${kind}] shown`);
      if (els.length !== 1) continue;
      const marker = els[0];
      s.check("sun_icons", carriers(marker, icon.name).length > 0, `the ${kind} marker carries no ${icon.name}`);
      const path = iconPath(marker, kind);
      s.check("sun_icons", path !== null, `the ${kind} marker draws no ${icon.name} path`);
      if (path) {
        const box = iconBoxPx(path);
        s.check("sun_icons", box >= SUN_ICON_MIN_PX, `the ${kind} icon box is ${box.toFixed(1)} px`);
      }
      const mask = await scene.renderOne(marker, "tree");
      if (mask.count === 0) {
        s.check("sun_icons", false, `inconclusive: the ${kind} marker paints nothing`);
        continue;
      }
      icons.push({ kind, mask, path });
      const want = angleOf(new Date(sun[kind]));
      const got = meanAngle(scene.grid, mask);
      s.check("sun_icons", angularDistance(got, want) <= SUN_ANGLE_TOLERANCE_DEG, `${kind} icon paints at ${got.toFixed(2)} deg, want ${want.toFixed(2)}`);
      const hovered = scene.samples(mask, null, HOVER_SAMPLES);
      s.check("sun_icons", hovered.length > 0, `inconclusive: no hover sample on the ${kind} icon`);
      for (const i of hovered) {
        const { x, y } = scene.screenPoint(i);
        const top = scene.mounted.root.elementsFromPoint(x, y)[0];
        const tip = top ? tooltipAt(top) : null;
        s.check("sun_icons", namesTime(tip, icon.label, sun[kind]), `hover on the ${kind} icon at ${x},${y} shows ${JSON.stringify(tip)}`);
      }
      if (colouredRim) {
        const n = shared(mask, numerals);
        s.check("rim_contrast", n <= COVER_TOLERANCE_PX, `${kind} icon covers the numerals (${n} px)`);
        for (const w of shown) {
          const k = shared(mask, w.mask);
          s.check("rim_contrast", k <= COVER_TOLERANCE_PX, `${kind} icon covers ${w.summary} (${k} px)`);
          const l = shared(mask, w.label);
          s.check("rim_contrast", l <= COVER_TOLERANCE_PX, `${kind} icon covers the label of ${w.summary} (${l} px)`);
        }
        for (const [k, t] of transit.entries()) {
          const n2 = shared(mask, t.mask);
          s.check("rim_contrast", n2 <= COVER_TOLERANCE_PX, `${kind} icon covers transit ${k} (${n2} px)`);
        }
      }
    }
  }
  measured.sunIcons = icons;
  if (!rimExpect) return;
  const renders = await rimRenders(scene);
  measured.rim = { renders, colored: false };
  if (rimExpect.mode === "none") {
    judgeNone(scene, renders, s);
    return;
  }
  const profile = rimProfile(scene, renders);
  const judged = judgeRim(rimExpect, profile, renders.footprint, s);
  measured.rim.colored = judged.colored;
  if (!judged.colored) {
    s.check("rim_contrast", false, "inconclusive: the rim is not colored");
    return;
  }
  const fp = renders.footprint;
  const n = shared(fp, numerals);
  s.check("rim_contrast", n <= COVER_TOLERANCE_PX, `the rim covers the numerals (${n} px)`);
  for (const w of shown) {
    const k = shared(fp, w.mask);
    s.check("rim_contrast", k <= COVER_TOLERANCE_PX, `the rim covers ${w.summary} (${k} px)`);
    const l = shared(fp, w.label);
    s.check("rim_contrast", l <= COVER_TOLERANCE_PX, `the rim covers the label of ${w.summary} (${l} px)`);
  }
  for (const [k, t] of transit.entries()) {
    const m = shared(fp, t.mask);
    s.check("rim_contrast", m <= COVER_TOLERANCE_PX, `the rim covers transit ${k} (${m} px)`);
  }
  const ticks = await scene.render(new Map(inv.markings.map((e) => [e, "show"])));
  const withTicks = await rimRenderShowing(scene, ".marking");
  const steps = Math.round(360 / TICK_STEP_DEG);
  const tickGroup = (i) => Math.round(scene.grid.angle[i] / TICK_STEP_DEG) % steps;
  const tickCount = contrastOnRim(scene, ticks, withTicks, renders, tickGroup, (k) => `tick at ${(k * TICK_STEP_DEG).toFixed(2)} deg`, s);
  s.check("rim_contrast", tickCount > 0, "inconclusive: no tick mark lies on the rim");
  if (!icons.length) return;
  const withIcons = await rimRenderShowing(scene, ".sun-marker");
  for (const { kind, mask } of icons) {
    contrastOnRim(scene, mask, withIcons, renders, () => kind, () => `the ${kind} icon`, s);
  }
}

// ---------------------------------------------------------------------------
// The travel icons
// ---------------------------------------------------------------------------

// The 24-unit icon box of *path* on screen, as four corners relative to the
// dial's center (x right, y down): the box is the icon's own square, turned
// with it.
function iconBox(scene, path) {
  const m = path.getScreenCTM();
  if (!m) return null;
  const rect = scene.mounted.dial.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  return [
    [0, 0],
    [MDI_GRID_UNITS, 0],
    [MDI_GRID_UNITS, MDI_GRID_UNITS],
    [0, MDI_GRID_UNITS],
  ].map(([x, y]) => [m.a * x + m.c * y + m.e - cx, m.b * x + m.d * y + m.f - cy]);
}

// The dial angle of a point relative to the center.
function pointAngle([x, y]) {
  return ((Math.atan2(x, -y) * 180) / Math.PI + 360) % 360;
}

function boxCenter(box) {
  return [0, 1].map((k) => box.reduce((acc, p) => acc + p[k], 0) / box.length);
}

// *a* minus *b* on the dial, in (-180, 180].
function signedAngle(a, b) {
  const d = (((a - b) % 360) + 360) % 360;
  return d > 180 ? d - 360 : d;
}

// *box* turned about the dial center by *deg* degrees, clockwise.
function turnBox(box, deg) {
  const r = (deg * Math.PI) / 180;
  const c = Math.cos(r);
  const s = Math.sin(r);
  return box.map(([x, y]) => [x * c - y * s, x * s + y * c]);
}

function axesOf(poly) {
  const out = [];
  for (let i = 0; i < poly.length; i++) {
    const [x0, y0] = poly[i];
    const [x1, y1] = poly[(i + 1) % poly.length];
    const len = Math.hypot(x1 - x0, y1 - y0);
    if (len > 0) out.push([(y0 - y1) / len, (x1 - x0) / len]);
  }
  return out;
}

function pointSegment([px, py], [ax, ay], [bx, by]) {
  const dx = bx - ax;
  const dy = by - ay;
  const len2 = dx * dx + dy * dy;
  const t = len2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2)) : 0;
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

// The separation of two convex polygons: their distance apart when they do not
// meet, else zero or less (minus the smallest push that parts them along an
// edge normal). Boxes *overlap* when it is at most zero.
export function separation(a, b) {
  let gap = -Infinity;
  for (const ax of [...axesOf(a), ...axesOf(b)]) {
    const pa = a.map(([x, y]) => x * ax[0] + y * ax[1]);
    const pb = b.map(([x, y]) => x * ax[0] + y * ax[1]);
    gap = Math.max(gap, Math.min(...pb) - Math.max(...pa), Math.min(...pa) - Math.max(...pb));
  }
  if (gap <= 0) return gap;
  let d = Infinity;
  for (const [p, q] of [[a, b], [b, a]]) {
    for (const v of p) {
      for (let i = 0; i < q.length; i++) d = Math.min(d, pointSegment(v, q[i], q[(i + 1) % q.length]));
    }
  }
  return d;
}

const TIE_DEG = 1e-6;
const MOVE_STEP_DEG = 0.05;
const LAYOUT_ROUNDS = 64;

// The layout, from the trips' anchors (degrees), the sun icons ({ angle: the
// sun time's angle, box }) and one travel icon's box at the angle *at* (the
// template, turned to each place):
//   1. merge groups form at the anchors: icons whose boxes overlap,
//      directly or through a chain, become one icon at the anchor of the
//      group's earliest trip;
//   2. an icon whose box overlaps a sun icon's moves along the rim away
//      from it (later on a tie), just far enough that the boxes no longer
//      overlap;
//   3. icons that now overlap merge again, at the earliest trip's anchor;
//      steps 2 and 3 repeat until nothing overlaps.
// Returns the icons as { trips, angle, moved: null | { dir, sun } }, each
// trip being { key, leave (ms), anchor }.
export function travelLayout(trips, suns, template) {
  const boxAt = (angle) => turnBox(template.box, angle - template.at);
  const anchorOf = (group) =>
    group.reduce((best, t) => (t.leave < best.leave ? t : best)).anchor;
  const mergeAll = (items) => {
    const parent = items.map((_, i) => i);
    const find = (i) => (parent[i] === i ? i : (parent[i] = find(parent[i])));
    const boxes = items.map((it) => boxAt(it.angle));
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        if (separation(boxes[i], boxes[j]) <= 0) parent[find(i)] = find(j);
      }
    }
    const groups = new Map();
    items.forEach((it, i) => {
      const root = find(i);
      if (!groups.has(root)) groups.set(root, []);
      groups.get(root).push(it);
    });
    return [...groups.values()].map((members) => {
      if (members.length === 1) return members[0];
      const group = members.flatMap((m) => m.trips);
      return { trips: group, angle: anchorOf(group), moved: null };
    });
  };
  const clear = (angle, dir, sunBox) => {
    let inside = 0;
    let outside = MOVE_STEP_DEG;
    while (separation(boxAt(angle + dir * outside), sunBox) <= 0) {
      inside = outside;
      outside += MOVE_STEP_DEG;
      if (outside > 180) return angle;
    }
    for (let k = 0; k < 40; k++) {
      const mid = (inside + outside) / 2;
      if (separation(boxAt(angle + dir * mid), sunBox) <= 0) inside = mid;
      else outside = mid;
    }
    return (((angle + dir * outside) % 360) + 360) % 360;
  };
  let items = mergeAll(trips.map((t) => ({ trips: [t], angle: t.anchor, moved: null })));
  for (let round = 0; round < LAYOUT_ROUNDS; round++) {
    let changed = false;
    for (const it of items) {
      for (const sun of suns) {
        if (separation(boxAt(it.angle), sun.box) > 0) continue;
        const d = signedAngle(it.angle, sun.angle);
        const dir = d < -TIE_DEG ? -1 : 1;
        it.angle = clear(it.angle, dir, sun.box);
        it.moved = { dir, sun };
        changed = true;
      }
    }
    const merged = mergeAll(items);
    if (merged.length !== items.length) changed = true;
    items = merged;
    if (!changed) break;
  }
  return items;
}

// The element inside *icon* carrying *name* that draws its @mdi/js path.
function travelIconPath(icon, name) {
  for (const el of carriers(icon, name)) {
    for (const p of [el, ...el.querySelectorAll("path")]) {
      if (p.tagName.toLowerCase() === "path" && samePath(p.getAttribute("d"), TRAVEL_ICONS[name])) {
        return p;
      }
    }
  }
  return null;
}

// Whether *point*, relative to the dial's center, lies in the box one of
// *fixture*'s in-wedge icons must have on a dial *size* across.
function inWedgeIcon(size, fixture, point) {
  const trips = fixture.expect.travel ? fixture.expect.travel.trips : [];
  return trips.some(({ wedge }) => {
    if (wedge === null) return false;
    const [[x, y]] = turnBox([point], -wedge);
    return Math.max(Math.abs(x), Math.abs(y + size / 2 - WEDGE_ICON_INSET_PX)) <= WEDGE_ICON_PX / 2;
  });
}

// The grid entries in those boxes, as a mask.
function wedgeIconMask({ grid, size }, fixture) {
  const at = (p) => [(p % size) + 0.5 - size / 2, Math.floor(p / size) + 0.5 - size / 2];
  return { flags: Uint8Array.from(grid.pixels, (p) => Number(inWedgeIcon(size, fixture, at(p)))) };
}

function subtreeTooltips(el) {
  return [el, ...el.querySelectorAll("*")]
    .map(tooltipOf)
    .filter((t) => t !== null)
    .join("\n");
}

// The HH:MM times *text* shows ("7:05" reads as "07:05").
export function clocksIn(text) {
  const out = new Set();
  for (const m of String(text || "").matchAll(/(?<![\d:])(\d{1,2})[:.](\d{2})(?![\d:])/g)) {
    out.add(`${m[1].padStart(2, "0")}:${m[2]}`);
  }
  return out;
}

const BLANK_WORDS = /\b(?:undefined|null|none|nan|unknown|invalid date)\b/gi;
const SEPARATORS = "·•|,;/–—";
const EMPTY_FIELD = new RegExp(
  `(?:^|[${SEPARATORS}])\\s*(?=[${SEPARATORS}]|$)|[A-Za-z]:\\s*(?=[${SEPARATORS}]|$)|\\(\\s*\\)`,
  "g"
);

// Why *text* shows a blank where a value was left out.
export function blankFailures(text) {
  const out = [];
  for (const m of String(text || "").matchAll(BLANK_WORDS)) out.push(`shows ${JSON.stringify(m[0])}`);
  for (const line of String(text || "").split("\n")) {
    const l = line.trim();
    if (!l) continue;
    for (const m of l.matchAll(EMPTY_FIELD)) out.push(`an empty field at ${m.index} in ${JSON.stringify(l)}`);
  }
  return out;
}

function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Why *text* does not show the details of *trip* (the payload of
// tests/sectograph_card_trips.Trip).
export function detailFailures(text, trip) {
  const out = [];
  const t = String(text || "");
  const low = t.toLowerCase();
  if (!clocksIn(t).has(trip.leave_clock)) out.push(`no leave time ${trip.leave_clock}`);
  if (trip.duration && !low.includes(trip.duration.toLowerCase())) {
    out.push(`no duration ${JSON.stringify(trip.duration)}`);
  }
  if (trip.mode_words.length && !trip.mode_words.some((w) => new RegExp(`\\b${escapeRegExp(w)}\\b`).test(low))) {
    out.push(`no mode ${JSON.stringify(trip.mode)}`);
  }
  if (trip.person && !t.includes(trip.person)) out.push(`no person ${JSON.stringify(trip.person)}`);
  return out;
}

function groupIcon(trips) {
  if (trips.length === 1) return trips[0].icon;
  const same = trips.every((x) => x.mode !== null && x.mode === trips[0].mode);
  return same ? trips[0].icon : TRAVEL_GENERIC;
}

function clockList(trips) {
  return trips.map((x) => x.leave_clock).sort().join(", ");
}

async function measureTravel(scene, fixture, t, measured, av = null) {
  const travel = fixture.expect.travel;
  if (!travel) return;
  const { inv, numerals, shown, transit, marks } = measured;
  const trips = travel.trips;
  const grid = scene.grid;
  const length = grid.pixels.length;
  const press = [];
  measured.travelPress = press;

  // The icons as the card draws them.
  const icons = [];
  for (const el of inv.travel) {
    const names = Object.keys(TRAVEL_ICONS).filter((n) => travelIconPath(el, n));
    const path = names.length === 1 ? travelIconPath(el, names[0]) : null;
    const tip = subtreeTooltips(el);
    const named = trips.filter((x) => clocksIn(tip).has(x.leave_clock));
    const inWedge = named.length === 1 && named[0].wedge !== null;
    // Whatever an in-wedge icon paints beside its path fails `in_wedge`.
    const mask = await scene.renderOne((inWedge && path) || el, "tree");
    const box = path ? iconBox(scene, path) : null;
    icons.push({ el, names, path, tip, named, inWedge, mask, box, angle: mask.count ? meanAngle(grid, mask) : NaN });
  }
  measured.travelIcons = icons;
  const what = (i) => `icon ${i.names.join("/") || "?"} for [${clockList(i.named)}]`;
  t.check("icons", icons.length > 0 || trips.length === 0, `no .travel-icon for ${trips.length} trips`);
  for (const x of trips) {
    const holders = icons.filter((i) => i.named.includes(x));
    t.check("icons", holders.length === 1, `${holders.length} icons name the trip leaving ${x.leave_clock}`);
  }
  for (const e of travel.excluded) {
    if (!e.leave_clock) continue;
    const hit = icons.find((i) => clocksIn(i.tip).has(e.leave_clock));
    t.check("excluded", !hit, `an icon names the excluded sensor ${e.entity} (${e.leave_clock})`);
  }
  // Hovering over a travel wedge where no event wedge, "+N" mark or in-wedge
  // icon covers it shows every trip whose wedge is under the pointer.
  t.check("details", transit.length === trips.length, `${transit.length} travel wedges for ${trips.length} trips`);
  if (transit.length === trips.length) {
    const cover = union([...[...shown, ...marks].map((w) => w.mask), wedgeIconMask(scene, fixture)], length);
    for (const [k, tr] of transit.entries()) {
      const points = scene.samples(tr.mask, cover, HOVER_SAMPLES);
      for (const p of points) {
        const under = trips.filter((_, j) => transit[j].mask.flags[p]);
        const { x, y } = scene.screenPoint(p);
        const top = scene.mounted.root.elementsFromPoint(x, y)[0];
        const tip = top ? tooltipAt(top) || "" : "";
        const bad = [...under.flatMap((x2) => detailFailures(tip, x2)), ...blankFailures(tip)];
        t.check("details", bad.length === 0, `hover on travel wedge ${trips[k].leave_clock} at ${x},${y} shows ${JSON.stringify(tip)}: ${bad.join("; ")}`);
      }
      if (points.length) {
        const p = points[Math.floor(points.length / 2)];
        press.push({ kind: "travel-wedge", sample: p, trips: trips.filter((_, j) => transit[j].mask.flags[p]), label: `travel wedge ${trips[k].leave_clock}` });
      }
    }
  }

  await measureInWedge(scene, fixture, t, measured, icons);
  if (!icons.length) {
    if (trips.length) {
      t.check("merges_and_moves", false, "inconclusive: no travel icon to lay out");
      if (measured.rim && measured.rim.colored) {
        t.check("cover_and_contrast", false, "inconclusive: no travel icon on the rim");
      }
    }
    return;
  }

  // The icon, a gutter icon's 14 px box, the rim.
  let rNumeral = 0;
  for (let i = 0; i < length; i++) if (numerals.flags[i]) rNumeral = Math.max(rNumeral, grid.radius[i]);
  for (const i of icons) {
    t.check("icons", i.names.length === 1, `an icon carries and draws ${i.names.length} travel icons (tooltip ${JSON.stringify(i.tip)})`);
    if (i.path && !i.inWedge) {
      const px = iconBoxPx(i.path);
      t.check(
        "icons",
        Math.abs(px - GUTTER_TRAVEL_ICON_PX) <= BOX_SLACK_PX,
        `${what(i)}: box ${px.toFixed(1)} px in the gutter, want ${GUTTER_TRAVEL_ICON_PX}`
      );
    }
    if (!i.mask.count) {
      t.check("icons", false, `inconclusive: ${what(i)} paints nothing`);
      continue;
    }
    if (i.inWedge) continue;
    let inward = 0;
    for (let k = 0; k < length; k++) if (i.mask.flags[k] && grid.radius[k] < rNumeral) inward++;
    t.check("icons", inward <= COVER_TOLERANCE_PX, `${what(i)}: ${inward} px inside the numerals' radius ${rNumeral.toFixed(1)}`);
  }

  // Simulate the merges and moves with the boxes as laid out.
  const sunBoxes = [];
  const sun = fixture.expect.sun;
  for (const kind of sun ? ["rise", "set"] : []) {
    const marker = inv.sun.find((el) => el.getAttribute("data-kind") === kind);
    const path = marker && iconPath(marker, kind);
    const box = path && iconBox(scene, path);
    if (box) sunBoxes.push({ kind, angle: angleOf(new Date(sun[kind])), box });
  }
  // Only the gutter icons are laid out and merged.
  const gutter = icons.filter((i) => !i.inWedge);
  const gutterTrips = trips.filter((x) => x.wedge === null);
  const boxed = gutter.filter((i) => i.box);
  const sized = gutterTrips.length ? boxed : icons.filter((i) => i.box);
  if (!sized.length) {
    t.check("merges_and_moves", false, "inconclusive: no travel icon box to lay out with");
    return;
  }
  const area = (b) => Math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1]) * Math.hypot(b[3][0] - b[0][0], b[3][1] - b[0][1]);
  const smallest = sized.reduce((a, b) => (area(b.box) < area(a.box) ? b : a));
  const template = { box: smallest.box, at: pointAngle(boxCenter(smallest.box)) };
  const keyed = gutterTrips.map((x) => ({ ...x, key: x.leave_clock, leave: new Date(x.leave).getTime() }));
  // With an alarm icon shown, sun and alarm icons are obstacles
  // (edgeLayout), and the layout's verdicts count for the alarm's `moves`
  // too.
  const alarm =
    measured.alarm && measured.alarm.box
      ? { kind: "alarm", angle: measured.alarm.angle, box: measured.alarm.box }
      : null;
  const both = (crit, ok, detail) => {
    t.check(crit, ok, detail);
    if (alarm && av && crit === "merges_and_moves") av.check("moves", ok, detail);
  };
  const fixed = alarm ? [...sunBoxes, alarm] : sunBoxes;
  if (alarm && av && fixture.expect.alarm && fixture.expect.alarm.one_obstacle !== null) {
    const width = Math.hypot(template.box[1][0] - template.box[0][0], template.box[1][1] - template.box[0][1]);
    const near = sunBoxes.filter((x) => separation(x.box, alarm.box) < width + OBSTACLE_GAP_PX);
    const one = near.length > 0;
    av.check(
      "moves",
      one === fixture.expect.alarm.one_obstacle,
      `inconclusive: the fixture is built for the sun and alarm icons to be ${fixture.expect.alarm.one_obstacle ? "one obstacle" : "two"}, and their boxes are ${sunBoxes.map((x) => `${separation(x.box, alarm.box).toFixed(2)} px (${x.kind})`).join(", ")} apart against a ${width.toFixed(1)} px travel icon`
    );
  }
  const layout = alarm ? edgeLayout(keyed, fixed, template) : travelLayout(keyed, sunBoxes, template);
  both(
    "merges_and_moves",
    layout.length === gutter.length,
    `${gutter.length} icons in the gutter, want ${layout.length}: [${layout.map((g) => `[${clockList(g.trips)}]`).join(" ")}]`
  );
  for (const g of layout) {
    const crit = g.trips.length > 1 || g.moved ? "merges_and_moves" : "icons";
    const want = g.trips.map((x) => x.leave_clock).sort().join(", ");
    const icon = gutter.find((i) => clockList(i.named) === want);
    if (!icon) {
      both(crit, false, `no icon stands for exactly [${want}] (gutter icons: ${gutter.map((i) => `[${clockList(i.named)}]`).join(" ")})`);
      continue;
    }
    icon.group = g;
    const name = groupIcon(g.trips);
    both(crit, icon.names.length === 1 && icon.names[0] === name, `${what(icon)}: want ${name}`);
    if (!g.moved) {
      const at = g.trips.reduce((a, b) => (b.leave < a.leave ? b : a)).anchor;
      both(
        crit,
        Number.isFinite(icon.angle) && angularDistance(icon.angle, at) <= TRAVEL_ANGLE_TOLERANCE_DEG,
        `${what(icon)} paints at ${icon.angle.toFixed(2)} deg, want ${at.toFixed(2)}`
      );
    } else if (icon.box) {
      const { dir, sun: from } = g.moved;
      const side = signedAngle(pointAngle(boxCenter(icon.box)), from.angle);
      both("merges_and_moves", side * dir > 0, `${what(icon)} moved ${dir > 0 ? "later" : "earlier"} expected, sits ${side.toFixed(2)} deg from the ${from.kind} icon`);
      const gapPx = separation(icon.box, from.box);
      both(
        "merges_and_moves",
        gapPx >= -BOX_SLACK_PX && gapPx <= MOVE_GAP_MAX_PX + BOX_SLACK_PX,
        `${what(icon)}: ${gapPx.toFixed(2)} px from the ${from.kind} icon's box, want 0 to ${MOVE_GAP_MAX_PX}`
      );
    }
  }
  for (let a = 0; a < boxed.length; a++) {
    for (let b = a + 1; b < boxed.length; b++) {
      const gapPx = separation(boxed[a].box, boxed[b].box);
      both("merges_and_moves", gapPx > -BOX_SLACK_PX, `${what(boxed[a])} and ${what(boxed[b])} overlap (${gapPx.toFixed(2)} px)`);
    }
    for (const s of fixed) {
      const gapPx = separation(boxed[a].box, s.box);
      both("merges_and_moves", gapPx > -BOX_SLACK_PX, `${what(boxed[a])} overlaps the ${s.kind} icon (${gapPx.toFixed(2)} px)`);
    }
  }

  // No cover, and 3:1 against every rim colour under it.
  const rim = measured.rim;
  if (rim && rim.colored) {
    for (const i of gutter) {
      const n = shared(i.mask, numerals);
      t.check("cover_and_contrast", n <= COVER_TOLERANCE_PX, `${what(i)} covers the numerals (${n} px)`);
      for (const w of shown) {
        const k = shared(i.mask, w.mask);
        t.check("cover_and_contrast", k <= COVER_TOLERANCE_PX, `${what(i)} covers ${w.summary} (${k} px)`);
        const l = shared(i.mask, w.label);
        t.check("cover_and_contrast", l <= COVER_TOLERANCE_PX, `${what(i)} covers the label of ${w.summary} (${l} px)`);
      }
      for (const [k, tr] of transit.entries()) {
        const m = shared(i.mask, tr.mask);
        t.check("cover_and_contrast", m <= COVER_TOLERANCE_PX, `${what(i)} covers transit ${k} (${m} px)`);
      }
      for (const s of measured.sunIcons || []) {
        const m = shared(i.mask, s.mask);
        t.check("cover_and_contrast", m <= COVER_TOLERANCE_PX, `${what(i)} covers the ${s.kind} icon (${m} px)`);
      }
      for (const o of icons) {
        if (o === i) continue;
        const m = shared(i.mask, o.mask);
        t.check("cover_and_contrast", m <= COVER_TOLERANCE_PX, `${what(i)} covers ${what(o)} (${m} px)`);
      }
    }
    // An icon on a rim colour keeps 3:1 against it. These icons sit in the
    // gutter, on no rim colour at all, so lying on none is not
    // inconclusive: the gutter's `edge_icons` judges the icon against the
    // gutter (measureGutter).
    const joint = await rimRenderShowing(scene, ".travel-icon");
    for (const i of gutter) {
      if (!i.mask.count) continue;
      contrastOnRim(scene, i.mask, joint, rim.renders, () => 0, () => what(i), t);
    }
  }

  // Hovering over an icon shows every trip it stands for, and no other.
  for (const i of icons) {
    const group = i.group ? i.group.trips : i.named;
    const hovered = scene.samples(i.mask, null, HOVER_SAMPLES);
    t.check("details", hovered.length > 0, `inconclusive: no hover sample on ${what(i)}`);
    for (const k of hovered) {
      const { x, y } = scene.screenPoint(k);
      const top = scene.mounted.root.elementsFromPoint(x, y)[0];
      const tip = top ? tooltipAt(top) || "" : "";
      const bad = [...iconFailures(tip, group, trips), ...blankFailures(tip)];
      t.check("details", bad.length === 0, `hover on ${what(i)} at ${x},${y} shows ${JSON.stringify(tip)}: ${bad.join("; ")}`);
    }
    if (hovered.length) press.push({ kind: "travel-icon", sample: hovered[0], trips: group, label: what(i) });
  }

}

// Why *text* is not what an icon of the trips *group* shows: the details of
// each, and none of the other *trips*.
function iconFailures(text, group, trips) {
  const others = trips.filter((x) => !group.some((g) => g.leave_clock === x.leave_clock));
  return [
    ...group.flatMap((x) => detailFailures(text, x)),
    ...others.filter((x) => clocksIn(text).has(x.leave_clock)).map((x) => `also names the trip leaving ${x.leave_clock}`),
  ];
}

// The `in_wedge` checks on one fixture (see the header).
async function measureInWedge(scene, fixture, t, { shown, transit }, icons) {
  const { grid, size } = scene;
  const { dial, root } = scene.mounted;
  const { trips } = fixture.expect.travel;
  const placed = trips.filter((x) => x.wedge !== null);
  if (!placed.length) return;
  const boxes = wedgeIconMask(scene, fixture);
  for (const w of shown) {
    const n = shared(boxes, w.label);
    t.check("in_wedge", n <= COVER_TOLERANCE_PX, `the label of ${w.summary} paints ${n} px in the box of an icon`);
  }
  const full = await scene.render(new Map([[dial, "tree"]]));
  const rect = dial.getBoundingClientRect();
  for (const trip of placed) {
    const say = (ok, detail) => t.check("in_wedge", ok, `the icon of the trip leaving ${trip.leave_clock}: ${detail}`);
    const icon = icons.find((i) => i.inWedge && i.named[0] === trip && i.box);
    if (!icon) {
      say(false, "inconclusive: none that names it alone draws a travel icon");
      continue;
    }
    const middle = WEDGE_ICON_INSET_PX - size / 2;
    const [[x, y]] = turnBox([boxCenter(icon.box)], -trip.wedge);
    const off = [iconBoxPx(icon.path) - WEDGE_ICON_PX, x, y - middle];
    say(off.every((d) => Math.abs(d) <= BOX_SLACK_PX), `its box is off in size, along the ring and inward by ${off.map((d) => d.toFixed(2)).join(", ")} px`);
    const wedge = transit[trips.indexOf(trip)];
    if (wedge) {
      const [, outer] = outlineRadii(paintedGeometry(wedge.el), [rect.left + size / 2, rect.top + size / 2]);
      const inset = outer - Math.hypot(...boxCenter(icon.box)) - iconBoxPx(icon.path) / 2;
      say(Math.abs(inset - 1) <= BOX_SLACK_PX, `its outer side is ${inset.toFixed(2)} px inside the wedge's outer edge, want 1`);
    } else {
      say(false, "inconclusive: no travel wedge to read the outer edge of");
    }
    const reach = WEDGE_ICON_PX / 2 + BESIDE_ICON_PX;
    for (const [dx, dy] of [[0, -reach], [reach, 0], [0, reach], [-reach, 0]]) {
      const [[px, py]] = turnBox([[dx, middle + dy]], trip.wedge);
      const top = root.elementsFromPoint(rect.left + size / 2 + px, rect.top + size / 2 + py)[0];
      say(!icon.el.contains(top), `takes the pointer ${BESIDE_ICON_PX} px outside its box, at ${dx},${dy} from its middle`);
    }
    const beside = await scene.render(new Map([[icon.el, "tree"], [icon.path, "hide"]]));
    say(beside.count === 0, `has a background of its own: ${beside.count} px painted beside its path`);
    if (trip.past) continue;
    const under = await scene.render(new Map([[dial, "tree"], [icon.path, "hide"]]));
    let covered = 0;
    for (const [i, p] of grid.pixels.entries()) {
      if (!icon.mask.flags[i]) continue;
      const alone = over(rgbaAt(icon.mask.data, p), rgbaAt(under.data, p));
      if (gap(alone, rgbaAt(full.data, p)) > ON_TOP_CHANNEL) covered += 1;
    }
    say(covered <= COVER_TOLERANCE_PX, `${covered} of its ${icon.mask.count} px are not on top`);
    const plain = shown.flatMap((w) => [w.el, ...w.markers]).map((el) => [el, "plain"]);
    const others = transit.filter((w) => w !== wedge).map((w) => [w.el, "hide"]);
    const colors = await scene.render(new Map([[dial, "tree"], [icon.el, "hide"], ...plain, ...others]));
    const { color, low, worst } = contrastAgainst(grid, icon.mask, full, colors);
    say(low >= WEDGE_ICON_CONTRAST, `${hex(color)} on ${hex(worst)}: ${low.toFixed(2)}:1`);
  }
}

// ---------------------------------------------------------------------------
// The way an icon's top points
// ---------------------------------------------------------------------------

// How far *mask*'s image is from *path*'s icon drawn into *box* (iconBox),
// *turn* radians from its top pointing toward the dial's edge: the difference
// in painted area as a share of the icon's. The browser paints an <svg> laid
// out at a fraction of a pixel on the nearest whole one, so the drawing is
// tried up to half a pixel off the box too, and its closest one counts.
function topScore(scene, mask, path, box, turn) {
  const [cx, cy] = boxCenter(box).map((v) => v + scene.size / 2);
  const outward = (pointAngle(boxCenter(box)) * Math.PI) / 180;
  const side = iconBoxPx(path);
  const shape = new Path2D(path.getAttribute("d"));
  // The square around the icon, whatever its turn.
  const [left, top] = [Math.floor(cx - side), Math.floor(cy - side)];
  const extent = Math.ceil(2 * side) + 1;
  const painted = Array.from({ length: extent * extent }, (_, i) => {
    const [x, y] = [left + (i % extent), top + Math.floor(i / extent)];
    const inside = x >= 0 && y >= 0 && x < scene.size && y < scene.size;
    return inside ? mask.data[(y * scene.size + x) * 4 + 3] : 0;
  });
  const peak = Math.max(...painted);
  const canvas = document.createElement("canvas");
  canvas.width = extent;
  canvas.height = extent;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const offBy = (along, out) => {
    ctx.resetTransform();
    ctx.clearRect(0, 0, extent, extent);
    ctx.translate(cx - left, cy - top);
    ctx.rotate(outward);
    ctx.translate(along, out);
    ctx.rotate(turn);
    ctx.scale(side / MDI_GRID_UNITS, side / MDI_GRID_UNITS);
    ctx.translate(-MDI_GRID_UNITS / 2, -MDI_GRID_UNITS / 2);
    ctx.fill(shape);
    const drawn = ctx.getImageData(0, 0, extent, extent).data;
    let off = 0;
    let area = 0;
    for (let i = 0; i < painted.length; i++) {
      const want = drawn[i * 4 + 3] / 255;
      off += Math.abs(painted[i] / peak - want);
      area += want;
    }
    return off / area;
  };
  const slips = [-0.5, -0.25, 0, 0.25, 0.5];
  return Math.min(...slips.flatMap((along) => slips.map((out) => offBy(along, out))));
}

// The `upright` checks on one fixture, from the icons and masks the sun,
// alarm and travel checks read before.
function measureUpright(scene, fixture, g, measured) {
  const { sun, alarm } = fixture.expect;
  const icons = measured.sunIcons.map((i) => ({ ...i, what: `the ${i.kind} icon`, anchor: angleOf(new Date(sun[i.kind])) }));
  if (measured.alarm) icons.push({ ...measured.alarm, what: "the alarm icon", anchor: angleOf(new Date(alarm.at)) });
  for (const i of measured.travelIcons || []) {
    if (!i.named.length) continue;
    const first = i.named.reduce((a, b) => (new Date(b.leave) < new Date(a.leave) ? b : a));
    icons.push({ ...i, what: `the travel icon for [${clockList(i.named)}]`, anchor: i.inWedge ? first.wedge : first.anchor });
  }
  let one = null;
  for (const { what, mask, path, anchor, inWedge = false } of icons) {
    const box = path && mask.count ? iconBox(scene, path) : null;
    if (!box) {
      g.check("upright", false, `inconclusive: ${what} has no icon to read`);
      continue;
    }
    const edge = topScore(scene, mask, path, box, 0);
    const center = topScore(scene, mask, path, box, Math.PI);
    const want = anchor > 90 && anchor < 270 ? "center" : "edge";
    const top = `the top of ${what}, anchored at ${anchor.toFixed(2)} deg (off by ${edge.toFixed(2)} toward the edge, ${center.toFixed(2)} toward the center)`;
    const read = Math.min(edge, center) <= TOP_MISMATCH_MAX && Math.abs(edge - center) >= TOP_MARGIN;
    g.check("upright", read, `inconclusive: cannot read ${top}`);
    g.check("upright", (edge < center ? "edge" : "center") === want, `${top} should point toward the ${want}`);
    const side = iconBoxPx(path);
    const [x, y] = boxCenter(box);
    const [ux, uy] = [0, 1].map((k) => (box[0][k] - box[3][k]) / side);
    const at = { side, radius: Math.hypot(x, y) };
    // `in_wedge` checks an in-wedge icon's size and distance.
    const first = inWedge ? at : (one = one || at);
    const off = [x * uy - y * ux, at.side - first.side, at.radius - first.radius];
    g.check(
      "upright",
      off.every((d) => Math.abs(d) <= BOX_SLACK_PX),
      `the box of ${what} is off its radius, and off the first icon's size and distance from the center, by ${off.map((d) => d.toFixed(2)).join(", ")} px`
    );
  }
}

// ---------------------------------------------------------------------------
// The gutter
// ---------------------------------------------------------------------------

// How far a convex polygon (corners relative to the dial's center) reaches
// from the center: `inner`, the distance to its nearest point (zero when
// it holds the center), and `outer`, to its farthest corner.
export function boxRadii(box) {
  let inside = true;
  let sign = 0;
  let inner = Infinity;
  for (let i = 0; i < box.length; i++) {
    const a = box[i];
    const b = box[(i + 1) % box.length];
    const cross = (b[0] - a[0]) * -a[1] - (b[1] - a[1]) * -a[0];
    if (cross !== 0) {
      if (sign === 0) sign = Math.sign(cross);
      else if (Math.sign(cross) !== sign) inside = false;
    }
    inner = Math.min(inner, pointSegment([0, 0], a, b));
  }
  const outer = Math.max(...box.map(([x, y]) => Math.hypot(x, y)));
  return { inner: inside ? 0 : inner, outer };
}

// The sky band of a rim render (rimRenders): the least and greatest radius
// of its footprint's interior pixels, each widened by BAND_EDGE_PX; null
// when the .rim elements paint nothing.
export function skyBand(scene, renders) {
  const grid = scene.grid;
  let inner = Infinity;
  let outer = -Infinity;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!renders.footprint.flags[i] || !rimInterior(grid, renders, i)) continue;
    inner = Math.min(inner, grid.radius[i]);
    outer = Math.max(outer, grid.radius[i]);
  }
  if (!Number.isFinite(inner)) return null;
  return { inner: inner - BAND_EDGE_PX, outer: outer + BAND_EDGE_PX };
}

// A valid `sun.sun` for the dial day of *fixture*: dawn, sunrise, sunset
// and dusk at fixed hours of that day (the card steps any of them that has
// passed back onto the day).
function controlSky(fixture) {
  const day = new Date(fixture.frames[0]);
  day.setHours(0, 0, 0, 0);
  const at = (hours) => new Date(day.getTime() + hours * 3600000).toISOString();
  return {
    entity_id: "sun.sun",
    state: "below_horizon",
    attributes: {
      next_dawn: at(6.9),
      next_rising: at(7.5),
      next_setting: at(17.2),
      next_dusk: at(17.8),
      friendly_name: "Sun",
    },
  };
}

// The card controlBand measures for *fixture*: the same card with
// `show_sun: true`, controlSky and no `weather_entity`, so that no weather
// stripe paints over the rim and narrows its footprint.
export function controlCard(fixture) {
  const config = { ...fixture.config, show_sun: true };
  delete config.weather_entity;
  return {
    ...fixture,
    config,
    states: { ...(fixture.states || {}), "sun.sun": controlSky(fixture) },
  };
}

// Where a card *width* wide paints its sky band when it is coloured: the
// rim footprint's band of controlCard, measured once per width (*bands*).
async function controlBand(tag, fixture, width, bands) {
  if (bands.has(width)) return bands.get(width);
  const control = controlCard(fixture);
  let band = null;
  const mounted = await mount(tag, control, width);
  let scene = null;
  try {
    if (mounted.dial) {
      scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
      band = skyBand(scene, await rimRenders(scene));
    }
  } finally {
    if (scene) scene.cleanup();
    mounted.remove();
  }
  bands.set(width, band);
  return band;
}

// The sky band of a card that shows the weather (*radii* outermost first, as
// weatherStripes reads them): from the weather band's inner edge to the
// day/night stripe's outer edge.
export function stripeBand(radii) {
  return { inner: radii[2].inner, outer: radii[0].outer };
}

// The sky band measureGutter judges a card by, and what it is read from: where
// the card shows the weather stripes (*radii*), the band they span, since they
// paint over the rim's inner part and so hide it from the rim footprint; else
// the rim footprint's band (*own*, skyBand); null when the card paints neither
// (measureGutter then asks controlBand).
export function gutterBand(own, radii) {
  if (radii) return { band: stripeBand(radii), from: "stripes" };
  if (own) return { band: own, from: "rim" };
  return null;
}

// The entries of *grid* from *band*'s inner to its outer radius, as a
// footprint.
export function bandFootprint(grid, band) {
  const flags = new Uint8Array(grid.pixels.length);
  let count = 0;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (grid.radius[i] >= band.inner && grid.radius[i] <= band.outer) {
      flags[i] = 1;
      count += 1;
    }
  }
  return { flags, count, data: null };
}

// The placement on the painted entries (*flags*) of the tick marks: each tick,
// by its nearest TICK_STEP_DEG step, paints at most COVER_TOLERANCE_PX entries
// outside *band*, BAND_SLACK_PX either side. *where* names the band's source
// in the failure text. Returns the number of ticks judged.
export function judgeTickPlacement(grid, flags, band, g, where = "") {
  const steps = Math.round(360 / TICK_STEP_DEG);
  const groups = new Map();
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!flags[i]) continue;
    const k = Math.round(grid.angle[i] / TICK_STEP_DEG) % steps;
    if (!groups.has(k)) groups.set(k, { outside: 0, rmin: Infinity, rmax: -Infinity });
    const e = groups.get(k);
    const r = grid.radius[i];
    e.rmin = Math.min(e.rmin, r);
    e.rmax = Math.max(e.rmax, r);
    if (r < band.inner - BAND_SLACK_PX || r > band.outer + BAND_SLACK_PX) e.outside += 1;
  }
  g.check("ticks", groups.size > 0, "inconclusive: the tick marks paint nothing");
  const range = `${band.inner.toFixed(1)}..${band.outer.toFixed(1)} px`;
  for (const [k, e] of [...groups].sort((a, b) => a[0] - b[0])) {
    g.check(
      "ticks",
      e.outside <= COVER_TOLERANCE_PX,
      `tick at ${(k * TICK_STEP_DEG).toFixed(2)} deg paints ${e.outside} px outside the sky band${where} (${range}): r ${e.rmin.toFixed(1)}..${e.rmax.toFixed(1)}`
    );
  }
  return groups.size;
}

// The gutter checks on one fixture. *bandOf* gives the sky band's place on a
// card that paints none (controlBand); the weather stripes' radii, where the
// fixture shows them, are `measured.stripes` (weatherStripes, read before).
async function measureGutter(scene, fixture, g, measured, bandOf) {
  const { inv, numerals, shown, transit, marks } = measured;
  const grid = scene.grid;
  const length = grid.pixels.length;
  const edge = scene.size / 2;
  const rimRead = measured.rim ? measured.rim.renders : await rimRenders(scene);
  const own = skyBand(scene, rimRead);
  const colored = own !== null;
  const chosen = gutterBand(own, measured.stripes ? measured.stripes.radii : null);
  const band = chosen ? chosen.band : await bandOf();
  if (!band) {
    g.failAll("inconclusive: no sky band, not even on the same card with show_sun: true");
    return;
  }
  measured.skyBand = band;
  const byRim = chosen !== null && chosen.from === "rim";
  // Over the stripes, the band's pixels stand in for the rim footprint.
  const renders = byRim || !chosen ? rimRead : { ...rimRead, footprint: bandFootprint(grid, band) };
  const where = !chosen
    ? " (where the same card with show_sun: true paints it)"
    : byRim
      ? ""
      : " (the band the weather stripes span)";
  const range = `${band.inner.toFixed(1)}..${band.outer.toFixed(1)} px`;
  const onBand = (i) =>
    byRim ? renders.footprint.flags[i] === 1 : grid.radius[i] >= band.inner && grid.radius[i] <= band.outer;
  const onBandCount = (mask) => {
    let n = 0;
    for (let i = 0; i < length; i++) if (mask.flags[i] && onBand(i)) n++;
    return n;
  };
  const covers = (crit, name, mask) => {
    const n = shared(mask, numerals);
    g.check(crit, n <= COVER_TOLERANCE_PX, `${name} paints on the hour numerals (${n} px)`);
    for (const w of shown) {
      const k = shared(mask, w.mask);
      g.check(crit, k <= COVER_TOLERANCE_PX, `${name} paints on ${w.summary} (${k} px)`);
      const l = shared(mask, w.label);
      g.check(crit, l <= COVER_TOLERANCE_PX, `${name} paints on the label of ${w.summary} (${l} px)`);
    }
    for (const m of marks) {
      const k = shared(mask, m.mask);
      g.check(crit, k <= COVER_TOLERANCE_PX, `${name} paints on the mark ${shownText(m.el)} (${k} px)`);
    }
    for (const [k, t] of transit.entries()) {
      const m = shared(mask, t.mask);
      g.check(crit, m <= COVER_TOLERANCE_PX, `${name} paints on transit ${k} (${m} px)`);
    }
  };

  // A gutter outside the sky band, in the dial's dark colour.
  const gutterPx = edge - band.outer;
  g.check(
    "gutter",
    gutterPx >= GUTTER_MIN_PX,
    `the sky band${where} spans ${range} from the center, ${gutterPx.toFixed(1)} px short of the dial's edge (${edge}): no ${GUTTER_MIN_PX} px gutter outside it`
  );
  if (colored) {
    let bad = 0;
    let first = null;
    for (let i = 0; i < length; i++) {
      const r = grid.radius[i];
      if (r <= band.outer + BAND_SLACK_PX || r > renders.edge) continue;
      const px = rgbaAt(renders.withRim.data, grid.pixels[i]);
      if (gap(px, DIAL_DARK) > RIM_SAME_CHANNEL) {
        bad += 1;
        if (!first) first = { px, angle: grid.angle[i], r };
      }
    }
    g.check(
      "gutter",
      bad <= COVER_TOLERANCE_PX,
      first
        ? `the gutter is not the dial's dark colour: ${bad} px differ, first ${hex(first.px)} at ${first.angle.toFixed(1)} deg, r ${first.r.toFixed(1)}`
        : "gutter ok"
    );
  }
  // Every numeral fully visible.
  const hours = inv.numerals;
  g.check("gutter", hours.length === HOUR_NUMERALS, `${hours.length} hour numerals shown, want ${HOUR_NUMERALS}`);
  const sets = [];
  for (let k = 0; k < NUMERAL_CLASSES; k++) {
    const els = hours.filter((_, n) => n % NUMERAL_CLASSES === k);
    if (!els.length) continue;
    const name = `numerals ${els.map(shownText).join(",")}`;
    const mask = await scene.render(new Map(els.map((e) => [e, "tree"])));
    sets.push({ name, mask });
    g.check("gutter", mask.count > 0, `inconclusive: ${name} paint nothing`);
    const b = onBandCount(mask);
    g.check("gutter", b <= COVER_TOLERANCE_PX, `${name} paint ${b} px on the sky band${where} (${range})`);
    for (const w of shown) {
      const n = shared(mask, w.mask);
      g.check("gutter", n <= COVER_TOLERANCE_PX, `${name} overlap the ring of ${w.summary} (${n} px)`);
      const l = shared(mask, w.label);
      g.check("gutter", l <= COVER_TOLERANCE_PX, `${name} overlap the label of ${w.summary} (${l} px)`);
    }
    for (const m of marks) {
      const n = shared(mask, m.mask);
      g.check("gutter", n <= COVER_TOLERANCE_PX, `${name} overlap the mark ${shownText(m.el)} (${n} px)`);
    }
    for (const [j, t] of transit.entries()) {
      const n = shared(mask, t.mask);
      g.check("gutter", n <= COVER_TOLERANCE_PX, `${name} overlap transit ${j} (${n} px)`);
    }
  }
  for (let a = 0; a < sets.length; a++) {
    for (let b = a + 1; b < sets.length; b++) {
      const n = shared(sets[a].mask, sets[b].mask);
      g.check("gutter", n <= COVER_TOLERANCE_PX, `${sets[a].name} and ${sets[b].name} overlap (${n} px)`);
    }
  }

  // Every sun icon, and every travel icon that belongs there, in the gutter.
  const icons = [];
  for (const el of inv.sun) {
    const kind = el.getAttribute("data-kind");
    const known = (measured.sunIcons || []).find((x) => x.kind === kind);
    icons.push({
      what: `the ${kind} icon`,
      selector: ".sun-marker",
      path: SUN_ICONS[kind] ? iconPath(el, kind) : null,
      mask: known ? known.mask : await scene.renderOne(el, "tree"),
    });
  }
  for (const el of inv.travel) {
    const known = (measured.travelIcons || []).find((x) => x.el === el);
    if (known && known.inWedge) continue;
    const names = known ? known.names : Object.keys(TRAVEL_ICONS).filter((n) => travelIconPath(el, n));
    const path = known ? known.path : names.length === 1 ? travelIconPath(el, names[0]) : null;
    const tip = known ? known.tip : subtreeTooltips(el);
    icons.push({
      what: `travel icon ${names.join("/") || "?"} (${JSON.stringify(tip.split("\n")[0] || "")})`,
      selector: ".travel-icon",
      path,
      mask: known ? known.mask : await scene.renderOne(el, "tree"),
    });
  }
  const joints = new Map();
  for (const sel of [".sun-marker", ".travel-icon"]) {
    if (icons.some((i) => i.selector === sel)) joints.set(sel, await rimRenderShowing(scene, sel));
  }
  for (const icon of icons) {
    if (!icon.path) {
      g.check("edge_icons", false, `inconclusive: ${icon.what} draws no icon path to take its box from`);
    } else {
      const px = iconBoxPx(icon.path);
      g.check("edge_icons", px >= GUTTER_ICON_MIN_PX, `${icon.what}: box ${px.toFixed(1)} px`);
      const box = iconBox(scene, icon.path);
      if (!box) {
        g.check("edge_icons", false, `inconclusive: ${icon.what} has no box on screen`);
      } else {
        const { inner, outer } = boxRadii(box);
        g.check(
          "edge_icons",
          inner >= band.outer - BOX_SLACK_PX && outer <= edge + BOX_SLACK_PX,
          `${icon.what}: box ${inner.toFixed(1)}..${outer.toFixed(1)} px from the center, not wholly in the gutter ${band.outer.toFixed(1)}..${edge} px`
        );
      }
    }
    if (!icon.mask.count) {
      g.check("edge_icons", false, `inconclusive: ${icon.what} paints nothing`);
      continue;
    }
    const b = onBandCount(icon.mask);
    g.check("edge_icons", b <= COVER_TOLERANCE_PX, `${icon.what} paints ${b} px on the sky band${where} (${range})`);
    let inward = 0;
    for (let i = 0; i < length; i++) if (icon.mask.flags[i] && grid.radius[i] < band.outer) inward++;
    g.check("edge_icons", inward <= COVER_TOLERANCE_PX, `${icon.what} paints ${inward} px inward of the gutter (r < ${band.outer.toFixed(1)})`);
    covers("edge_icons", icon.what, icon.mask);
    // Its colour, as the joint render paints it, against the dial under it.
    const joint = joints.get(icon.selector);
    let peak = 0;
    for (let i = 0; i < length; i++) if (icon.mask.flags[i]) peak = Math.max(peak, icon.mask.data[grid.pixels[i] * 4 + 3]);
    const strong = [];
    const under = [];
    for (let i = 0; i < length; i++) {
      if (!icon.mask.flags[i]) continue;
      const p = grid.pixels[i];
      under.push(rgbaAt(renders.withRim.data, p));
      if (icon.mask.data[p * 4 + 3] >= STRONG_SHARE * peak) strong.push(rgbaAt(joint.data, p));
    }
    const color = medianRgb(strong);
    let low = Infinity;
    let worst = null;
    for (const u of under) {
      const c = contrastOf(color, u);
      if (c < low) {
        low = c;
        worst = u;
      }
    }
    g.check("edge_icons", low >= GUTTER_ICON_CONTRAST, `${icon.what} ${hex(color)} on ${hex(worst)}: ${low.toFixed(2)}:1`);
  }

  // Every tick within the sky band, and 3:1 on its colours.
  const ticks = inv.markings;
  if (!ticks.length) {
    g.check("ticks", false, "inconclusive: no tick mark shown");
    return;
  }
  const tickMask = await scene.render(new Map(ticks.map((e) => [e, "show"])));
  const steps = Math.round(360 / TICK_STEP_DEG);
  const tickGroup = (i) => Math.round(grid.angle[i] / TICK_STEP_DEG) % steps;
  judgeTickPlacement(grid, tickMask.flags, band, g, where);
  if (colored) {
    const joint = await rimRenderShowing(scene, ".marking");
    const checked = contrastOnRim(
      scene,
      tickMask,
      joint,
      renders,
      tickGroup,
      (k) => `tick at ${(k * TICK_STEP_DEG).toFixed(2)} deg`,
      g,
      "ticks",
      GUTTER_TICK_CONTRAST
    );
    g.check("ticks", checked > 0, "inconclusive: no tick mark lies on the coloured sky band");
  }
}

// The hour hand on one fixture (HAND_CHECKS): it paints nothing beyond the
// gutter's inner edge, the sky band's outer radius as measureGutter read
// it (`measured.skyBand`).
async function measureHand(scene, h, measured) {
  const band = measured.skyBand;
  if (!band) {
    h.check("stops_at_gutter", false, "inconclusive: no sky band to measure the hand against");
    return;
  }
  const hands = [...scene.mounted.root.querySelectorAll(".hand")].filter(displayed);
  if (hands.length !== 1) {
    h.check("stops_at_gutter", false, `inconclusive: ${hands.length} hour hands shown, want 1`);
    return;
  }
  const mask = await scene.renderOne(hands[0], "tree");
  if (!mask.count) {
    h.check("stops_at_gutter", false, "inconclusive: the hour hand paints nothing");
    return;
  }
  const grid = scene.grid;
  const limit = band.outer + BAND_SLACK_PX;
  let beyond = 0;
  let reach = 0;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!mask.flags[i]) continue;
    reach = Math.max(reach, grid.radius[i]);
    if (grid.radius[i] > limit) beyond++;
  }
  h.check(
    "stops_at_gutter",
    beyond <= COVER_TOLERANCE_PX,
    `the hour hand reaches r ${reach.toFixed(1)} px, ${beyond} px beyond the gutter's inner edge (r ${band.outer.toFixed(1)} px)`
  );
}

// ---------------------------------------------------------------------------
// The weather stripes
// ---------------------------------------------------------------------------

// The dial with every RIM_HIDE painter hidden: the gutter, the sky band
// and the dial's dark face.
async function skyRender(scene) {
  const hide = rimHidden(scene).map((e) => [e, "hide"]);
  return scene.render(new Map([[scene.mounted.dial, "tree"], ...hide]));
}

// The same card as *fixture* with no `weather_entity`, at *width*: its sky
// render (the day/night stripe alone) and its size.
async function controlNoWeather(tag, fixture, width) {
  const config = { ...fixture.config };
  delete config.weather_entity;
  const mounted = await mount(tag, { ...fixture, config }, width);
  let scene = null;
  try {
    if (!mounted.dial) return null;
    scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
    return { size: scene.size, sky: await skyRender(scene) };
  } finally {
    if (scene) scene.cleanup();
    mounted.remove();
  }
}

// The column of image *data* (*size* square) at dial angle *deg*: one
// sample per pixel of radius from the edge inward (r = edge - 0.5, ...),
// each the median colour of the STRIPE_RAY_DEG rays about *deg*, at the
// median radius of the pixels those rays hit.
export function column(data, size, deg, depth = STRIPE_PROBE_PX) {
  const c = size / 2;
  const out = [];
  for (let k = 0; k < depth; k++) {
    const r = c - 0.5 - k;
    const px = [];
    const radii = [];
    for (const d of STRIPE_RAY_DEG) {
      const a = ((deg + d) * Math.PI) / 180;
      const x = Math.floor(c + r * Math.sin(a));
      const y = Math.floor(c - r * Math.cos(a));
      if (x < 0 || y < 0 || x >= size || y >= size) continue;
      px.push(rgbaAt(data, y * size + x));
      radii.push(Math.hypot(x + 0.5 - c, y + 0.5 - c));
    }
    out.push({ r: radii.length ? median(radii) : r, rgb: medianRgb(px) });
  }
  return out;
}

// A column split into runs of one colour, outermost first: each sample
// joins the run before it when within STRIPE_RUN_CHANNEL of that run's
// last sample. A run of one or two samples between two others is a thin dark
// line, a run of its own, when it is at most half as far from *dark* as either
// of them; else it is an anti-aliased edge: each of its pixels goes to the run
// outside it by how far its colour lies from the inner run's toward the
// outer's, the rest to the inner run. Each run has its outer and inner radius, width, median
// colour, and whether it is the *dark* colour.
export function stripeRuns(col, dark) {
  const raw = [];
  for (const s of col) {
    if (!s.rgb) continue;
    const last = raw[raw.length - 1];
    if (last && gap(s.rgb, last.samples[last.samples.length - 1]) <= STRIPE_RUN_CHANNEL) {
      last.samples.push(s.rgb);
      last.inner = s.r - 0.5;
    } else {
      raw.push({ outer: s.r + 0.5, inner: s.r - 0.5, samples: [s.rgb] });
    }
  }
  const out = [];
  for (let i = 0; i < raw.length; i++) {
    const run = raw[i];
    const far = (samples) => gap(medianRgb(samples), dark);
    const line = i > 0 && i < raw.length - 1 && 2 * far(run.samples) <= Math.min(far(raw[i - 1].samples), far(raw[i + 1].samples));
    if (run.samples.length <= 2 && !line && out.length && i < raw.length - 1) {
      const before = out[out.length - 1];
      const after = raw[i + 1];
      const inner = medianRgb(after.samples);
      const per = (run.outer - run.inner) / run.samples.length;
      for (const rgb of run.samples) {
        const t = Math.min(1, Math.max(0, progressOf(rgb, before.rgb, inner)));
        before.inner -= per * (1 - t);
        after.outer += per * t;
      }
      continue;
    }
    const rgb = medianRgb(run.samples);
    out.push({ outer: run.outer, inner: run.inner, rgb, dark: gap(rgb, dark) <= RIM_SAME_CHANNEL });
  }
  return out.map((r) => ({ ...r, width: r.outer - r.inner }));
}

// The sky band's three parts in a column's runs: the day/night stripe, the
// run after the dark gutter, and the weather band's two halves inward of its
// inner edge, taken to the whole px; null when no colour follows the gutter.
export function skyStripes(runs) {
  if (runs.length < 3 || !runs[0].dark || runs[1].dark) return null;
  const width = WEATHER_BAND_PX / 2;
  const outer = Math.round(runs[1].inner);
  return [
    runs[1],
    { outer, inner: outer - width, width },
    { outer: outer - width, inner: outer - 2 * width, width },
  ];
}

// How many px of the *half* of the weather band an hour's arc colours: its
// width times its pixels' mean share of the way from *dark* to the fill's
// colour, read half a pixel from the band's *middle*.
function fillWidth(data, grid, hour, half, middle, dark) {
  const px = [];
  for (let i = 0; i < grid.pixels.length; i++) {
    const r = grid.radius[i];
    const minutes = (grid.angle[i] - hour * 15) * 4;
    if (r < half.inner || r > half.outer || minutes < 5 || minutes > 55) continue;
    px.push({ r, rgb: rgbaAt(data, grid.pixels[i]) });
  }
  const full = medianRgb(px.filter(({ r }) => Math.abs(Math.abs(r - middle) - 0.5) < 0.2).map(({ rgb }) => rgb));
  const shares = px.map(({ rgb }) => Math.min(1, Math.max(0, progressOf(rgb, dark, full))));
  return (half.width * shares.reduce((a, b) => a + b, 0)) / shares.length;
}

// The median radii of several columns' stripes.
export function medianStripes(found) {
  return [0, 1, 2].map((k) => {
    const outer = median(found.map((s) => s[k].outer));
    const inner = median(found.map((s) => s[k].inner));
    return { outer, inner, width: outer - inner };
  });
}

// The colour of *stripe* at dial angle *deg* in *data*: the median of the
// STRIPE_RAY_DEG rays over its interior radii (a pixel clear of each edge,
// the middle radius when it is thinner).
function stripeColor(data, size, deg, stripe) {
  const c = size / 2;
  const radii = [];
  for (let r = stripe.outer - 1; r >= stripe.inner + 1; r -= 1) radii.push(r);
  if (!radii.length) radii.push((stripe.outer + stripe.inner) / 2);
  const px = [];
  for (const r of radii) {
    for (const d of STRIPE_RAY_DEG) {
      const a = ((deg + d) * Math.PI) / 180;
      const x = Math.floor(c + r * Math.sin(a));
      const y = Math.floor(c - r * Math.cos(a));
      if (x < 0 || y < 0 || x >= size || y >= size) continue;
      px.push(rgbaAt(data, y * size + x));
    }
  }
  return medianRgb(px);
}

// The gutter's colour in a sky render: the median of the pixels 2 to 4 px
// in from the dial's edge.
function gutterColor(data, size) {
  const px = [];
  for (let deg = 2.5; deg < 360; deg += 5) {
    for (const s of column(data, size, deg, 5).slice(2, 4)) if (s.rgb) px.push(s.rgb);
  }
  return medianRgb(px) || DIAL_DARK;
}

export function hslOf(rgb) {
  const [r, g, b] = rgb.map((v) => v / 255);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  const d = max - min;
  if (d === 0) return [0, 0, l];
  const s = d / (1 - Math.abs(2 * l - 1));
  let h;
  if (max === r) h = ((g - b) / d) % 6;
  else if (max === g) h = (b - r) / d + 2;
  else h = (r - g) / d + 4;
  return [(h * 60 + 360) % 360, s, l];
}

// On the hour colours read from the stripes: *temps* and *chances* are lists
// of { value, rgb, hour }, *dark* the gutter's colour.
export function judgeWeatherValues(temps, chances, dark, wv) {
  const hh = (h) => `${String(h).padStart(2, "0")}:00`;
  for (const t of temps) {
    const [h, s] = hslOf(t.rgb);
    t.hue = h > 300 ? h - 360 : h;
    wv.check("temperature", s >= MIN_SATURATION, `${t.value} °C at ${hh(t.hour)} is ${hex(t.rgb)}, which has no hue`);
    if (t.value <= COLD_C) {
      wv.check("temperature", Math.abs(t.hue - COLD_HUE) <= HUE_TOLERANCE, `${t.value} °C at ${hh(t.hour)} is ${hex(t.rgb)}, hue ${t.hue.toFixed(1)}, want ${COLD_HUE}`);
    }
    if (t.value >= HOT_C) {
      wv.check("temperature", Math.abs(t.hue) <= HUE_TOLERANCE, `${t.value} °C at ${hh(t.hour)} is ${hex(t.rgb)}, hue ${t.hue.toFixed(1)}, want 0`);
    }
  }
  for (const a of temps) {
    for (const b of temps) {
      if (a.value < b.value && a.hue < b.hue - HUE_SLACK) {
        wv.check("temperature", false, `${a.value} °C (${hh(a.hour)}) hue ${a.hue.toFixed(1)} is under ${b.value} °C (${hh(b.hour)}) hue ${b.hue.toFixed(1)}`);
      }
    }
  }
  for (const c of chances) {
    c.contrast = contrastOf(c.rgb, dark);
    if (c.value === 0) {
      wv.check("precipitation", gap(c.rgb, dark) <= RIM_SAME_CHANNEL, `0 % at ${hh(c.hour)} is ${hex(c.rgb)}, not the gutter's ${hex(dark)}`);
    }
    if (c.value === 100) {
      wv.check("precipitation", c.contrast >= FULL_CHANCE_CONTRAST, `100 % at ${hh(c.hour)} is ${hex(c.rgb)}, ${c.contrast.toFixed(2)}:1 against ${hex(dark)}`);
    }
  }
  for (const a of chances) {
    for (const b of chances) {
      if (a.value < b.value && b.contrast < a.contrast - CONTRAST_SLACK) {
        wv.check("precipitation", false, `${b.value} % (${hh(b.hour)}) at ${b.contrast.toFixed(2)}:1 is under ${a.value} % (${hh(a.hour)}) at ${a.contrast.toFixed(2)}:1`);
      }
    }
  }
}

// The weather band's two edges at each hour, dark (see `stripes` at the top).
function judgeDarkEdges(grid, data, edge, hours, dark, wv) {
  const line = hours.map(() => []);
  const lit = [];
  const [from, to] = RIM_INNER_EDGE_PX;
  for (let i = 0; i < grid.pixels.length; i++) {
    const depth = edge - grid.radius[i];
    const hour = Math.floor(grid.angle[i] / 15);
    const minutes = (grid.angle[i] - hour * 15) * 4;
    const off = gap(rgbaAt(data, grid.pixels[i]), dark);
    if (Math.abs(depth - DARK_LINE_PX) < 0.1) line[hour].push(off);
    const clear = Math.max(from, GRAPHS_MIDDLE_PX + hours[hour].precipitation_px + 1.5);
    if (minutes < 5 || minutes > 55 || depth < clear || depth > to) continue;
    if (off > RIM_SAME_CHANNEL) lit.push(grid.angle[i]);
  }
  for (const [hour, offs] of line.entries()) {
    offs.sort((a, b) => a - b);
    const off = offs[Math.floor(offs.length / 4)];
    wv.check("stripes", off <= DARK_LINE_CHANNEL, `no dark px beside the day/night stripe at ${String(hour).padStart(2, "0")}:00: three in four pixels are at least ${off} off ${hex(dark)}`);
  }
  wv.check("stripes", lit.length <= COVER_TOLERANCE_PX, `the band's inner edge is not dark: ${lit.length} px, first at ${(lit[0] ?? 0).toFixed(1)} deg`);
}

// The weather stripes of a `mode: "stripes"` fixture, read once and kept as
// `measured.stripes` (measureGutter and measureWeather both judge by them):
// its sky render, the gutter's colour, the hours the day/night stripe is read
// at (none when the card shows no sun), the three parts found at each, and
// their radii (the median over those hours when at least
// STRIPE_CALIBRATION_HOURS show them, which *cache* then holds for the dial
// *width*; else the radii of the last card of that width that showed them;
// null when none did). Null on any other fixture.
async function weatherStripes(scene, fixture, measured, cache, width) {
  const expect = fixture.expect.weather;
  if (!expect || expect.mode !== "stripes") return null;
  if (measured.stripes) return measured.stripes;
  const sky = await skyRender(scene);
  const size = scene.size;
  const dark = gutterColor(sky.data, size);
  const calibrating = fixture.expect.sun ? expect.hours : [];
  const found = [];
  for (const h of calibrating) {
    const st = skyStripes(stripeRuns(column(sky.data, size, h.hour * 15 + 7.5), dark));
    if (st) found.push(st);
  }
  let radii = null;
  if (found.length >= STRIPE_CALIBRATION_HOURS) {
    radii = medianStripes(found);
    cache.set(width, radii);
  } else {
    radii = cache.get(width) || null;
  }
  measured.stripes = { sky, dark, calibrating, found, radii };
  return measured.stripes;
}

// The weather stripe checks on one fixture. *controlOf* mounts the same card
// with no weather entity; *cache* holds the stripe radii per dial width from
// the last card that showed them.
async function measureWeather(scene, fixture, wv, measured, controlOf, cache, width) {
  const expect = fixture.expect.weather;
  if (!expect) return;
  const control = await controlOf();
  if (!control || control.size !== scene.size) {
    wv.failAll("inconclusive: the same card with no weather_entity did not render at this size");
    return;
  }
  const size = scene.size;
  const edge = size / 2;
  const grid = scene.grid;
  if (expect.mode === "none") {
    const sky = await skyRender(scene);
    let bad = 0;
    let first = null;
    for (let i = 0; i < grid.pixels.length; i++) {
      if (grid.radius[i] > edge - 1.5) continue;
      const a = rgbaAt(sky.data, grid.pixels[i]);
      const b = rgbaAt(control.sky.data, grid.pixels[i]);
      if (Math.max(gap(a, b), Math.abs(a[3] - b[3])) > RIM_SAME_CHANNEL) {
        bad += 1;
        if (!first) first = { a, b, angle: grid.angle[i], r: grid.radius[i] };
      }
    }
    wv.check(
      "no_value",
      bad <= COVER_TOLERANCE_PX,
      first
        ? `the sky band is not as without the weather entity: ${bad} px differ, first ${hex(first.a)} for ${hex(first.b)} at ${first.angle.toFixed(1)} deg, r ${first.r.toFixed(1)}`
        : "sky band ok"
    );
    return;
  }
  const { sky, dark, calibrating, found, radii } = await weatherStripes(scene, fixture, measured, cache, width);
  const hours = expect.hours;
  if (!radii) {
    const why = `no day/night stripe inside the gutter: ${found.length} of ${calibrating.length} hours show it, and no card ${width} px wide did`;
    wv.check("stripes", false, why);
    for (const c of ["ticks", "temperature", "precipitation", "no_value", "numerals"]) wv.check(c, false, `inconclusive: ${why}`);
    return;
  }
  const [dayNight, temperature, chance] = radii;
  const where = `${dayNight.inner.toFixed(1)}..${dayNight.outer.toFixed(1)} px from the center`;
  wv.check("stripes", dayNight.width >= STRIPE_MIN_PX - STRIPE_WIDTH_SLACK_PX, `the day/night stripe is ${dayNight.width.toFixed(2)} px wide (${where})`);
  wv.check("stripes", edge - dayNight.outer >= GUTTER_MIN_PX, `the day/night stripe reaches ${dayNight.outer.toFixed(1)} px, ${(edge - dayNight.outer).toFixed(1)} px from the dial's edge: no ${GUTTER_MIN_PX} px gutter`);
  // The day/night stripe keeps the card's day/night colours.
  let off = 0;
  let firstOff = null;
  const bins = Math.round(360 / RIM_BIN_DEG);
  for (let k = 0; k < bins; k++) {
    const deg = (k + 0.5) * RIM_BIN_DEG;
    const got = stripeColor(sky.data, size, deg, dayNight);
    const want = stripeColor(control.sky.data, size, deg, dayNight);
    if (!got || !want || gap(got, want) > RIM_SAME_CHANNEL) {
      off += 1;
      if (!firstOff) firstOff = `${hex(got)} for ${hex(want)} at ${deg.toFixed(2)} deg`;
    }
  }
  wv.check("stripes", off === 0, `the day/night stripe is not the card's day/night colour at ${off} bins, first ${firstOff}`);
  // Each hour's two fills.
  const middle = temperature.inner;
  const hh = (h) => `${String(h).padStart(2, "0")}:00`;
  const hourColor = (stripe, hour) => {
    const lo = hour * 15 + WEATHER_EDGE_DEG + RIM_BIN_DEG / 2;
    const hi = (hour + 1) * 15 - WEATHER_EDGE_DEG - RIM_BIN_DEG / 2;
    const colors = [];
    for (let deg = lo; deg <= hi + 1e-9; deg += RIM_BIN_DEG) colors.push({ deg, rgb: stripeColor(sky.data, size, deg, stripe) });
    const rgb = medianRgb(colors.map((c) => c.rgb).filter(Boolean));
    const stray = colors.find((c) => !c.rgb || gap(c.rgb, rgb) > RIM_SAME_CHANNEL);
    return { rgb, stray };
  };
  const temps = [];
  const chances = [];
  for (const h of hours) {
    const pairs = [
      [temperature, h.temperature, h.temperature_px, temps, "temperature"],
      [chance, h.precipitation, h.precipitation_px, chances, "precipitation"],
    ];
    for (const [half, value, px, list, name] of pairs) {
      if (px > 0) {
        const got = fillWidth(sky.data, grid, h.hour, half, middle, dark);
        wv.check("stripes", Math.abs(got - px) <= FILL_WIDTH_TOLERANCE_PX, `the ${name} over ${hh(h.hour)} fills ${got.toFixed(2)} px, want ${px.toFixed(2)}`);
        if (px < FILL_COLOR_MIN_PX) continue;
      }
      const fill = px === 0 ? half : half === temperature ? { outer: middle + px, inner: middle } : { outer: middle, inner: middle - px };
      const c = hourColor(fill, h.hour);
      wv.check("stripes", !c.stray, c.stray ? `the ${name} fill over ${hh(h.hour)} is ${hex(c.rgb)} but ${hex(c.stray.rgb)} at ${c.stray.deg.toFixed(2)} deg` : "ok");
      if (value === null) {
        wv.check("no_value", gap(c.rgb, dark) <= RIM_SAME_CHANNEL, `the ${name} half over ${hh(h.hour)}, which has no value there, is ${hex(c.rgb)}, not the gutter's ${hex(dark)}`);
      } else {
        list.push({ value, rgb: c.rgb, hour: h.hour });
      }
    }
  }
  judgeDarkEdges(grid, sky.data, edge, hours, dark, wv);
  judgeWeatherValues(temps, chances, dark, wv);
  // The ticks and numerals over the sky band.
  const band = stripeBand(radii);
  const footprint = bandFootprint(grid, band);
  const { flags } = footprint;
  const renders = { withRim: sky, footprint };
  const inv = measured.inv;
  const ticks = await scene.render(new Map(inv.markings.map((e) => [e, "show"])));
  let outside = 0;
  let firstOut = null;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!ticks.flags[i]) continue;
    const r = grid.radius[i];
    if (r < band.inner - BAND_SLACK_PX || r > band.outer + BAND_SLACK_PX) {
      outside += 1;
      if (!firstOut) firstOut = { angle: grid.angle[i], r };
    }
  }
  const range = `${band.inner.toFixed(1)}..${band.outer.toFixed(1)} px`;
  wv.check("ticks", outside <= COVER_TOLERANCE_PX, firstOut ? `${outside} tick px lie outside the sky band (${range}), first at ${firstOut.angle.toFixed(1)} deg, r ${firstOut.r.toFixed(1)}` : "ok");
  const joint = await rimRenderShowing(scene, ".marking");
  const steps = Math.round(360 / TICK_STEP_DEG);
  const tickGroup = (i) => Math.round(grid.angle[i] / TICK_STEP_DEG) % steps;
  const checked = contrastOnRim(scene, ticks, joint, renders, tickGroup, (k) => `tick at ${(k * TICK_STEP_DEG).toFixed(2)} deg`, wv, "ticks", WEATHER_TICK_CONTRAST);
  wv.check("ticks", checked > 0, "inconclusive: no tick mark lies on the sky band");
  let onBand = 0;
  for (let i = 0; i < grid.pixels.length; i++) if (measured.numerals.flags[i] && flags[i]) onBand += 1;
  wv.check("numerals", onBand <= COVER_TOLERANCE_PX, `the hour numerals paint ${onBand} px on the sky band (${range})`);
}

// Pressing a travel icon or an uncovered part of a travel wedge leaves each
// trip's details visible as text in the card, and an icon's press no other
// trip's.
async function pressTravel(tag, fixture, width, t, plan) {
  for (const target of plan) {
    const mounted = await mount(tag, fixture, width);
    let scene = null;
    try {
      if (!mounted.dial) {
        t.check("details", false, "inconclusive: no dial on remount");
        continue;
      }
      scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
      const { x, y } = scene.screenPoint(target.sample);
      const top = mounted.root.elementsFromPoint(x, y)[0];
      if (!top) {
        t.check("details", false, `press: nothing at ${x},${y} for ${target.label}`);
        continue;
      }
      for (const type of ["pointerdown", "pointerup", "click"]) {
        const Ctor = type === "click" ? MouseEvent : PointerEvent;
        top.dispatchEvent(new Ctor(type, { bubbles: true, composed: true, clientX: x, clientY: y }));
      }
      if (mounted.el.updateComplete) await mounted.el.updateComplete;
      await tick();
      const texts = visibleText(mounted.root).join("\n");
      // A wedge also lists the trips whose windows meet it.
      const trips = target.kind === "travel-icon" ? fixture.expect.travel.trips : [];
      const bad = iconFailures(texts, target.trips, trips);
      t.check("details", bad.length === 0, `press on ${target.label} leaves ${bad.join("; ")} (visible: ${JSON.stringify(texts.slice(0, 200))})`);
    } finally {
      if (scene) scene.cleanup();
      mounted.remove();
    }
  }
}

// ---------------------------------------------------------------------------
// The alarm icon
// ---------------------------------------------------------------------------

// Every painter the alarm icon's painter may not hold.
const DIAL_PAINTERS =
  ".event, .overflow-mark, .sun-marker, .travel-icon, .hour, .marking, " +
  ".rim, .wrapper, .hand, .full-day-event, " +
  MARK_PAINTER;

function drawsAlarm(el) {
  return [el, ...el.querySelectorAll("path")].find(
    (p) => p.tagName.toLowerCase() === "path" && samePath(p.getAttribute("d"), ALARM_ICON.path)
  ) || null;
}

// The alarm icons the card shows: each displayed element carrying
// ALARM_ICON.name as an attribute value and drawing its path, outermost of
// nested carriers, as { el: its painter, carrier, path }. `inDial` holds
// those inside *dial*, `outside` the rest. A painter is the carrier's
// outermost ancestor below the dial holding no other painter.
export function alarmIcons(root, dial) {
  const found = [...root.querySelectorAll("*")].filter(
    (el) =>
      displayed(el) &&
      el.getAttributeNames().some((n) => (el.getAttribute(n) || "").trim() === ALARM_ICON.name) &&
      drawsAlarm(el)
  );
  const outer = found.filter((el) => !found.some((o) => o !== el && o.contains(el)));
  const inDial = [];
  const outside = [];
  for (const carrier of outer) {
    if (!dial || !dial.contains(carrier)) {
      outside.push({ el: carrier, carrier, path: drawsAlarm(carrier) });
      continue;
    }
    let el = carrier;
    for (let up = el.parentElement; up && up !== dial; up = up.parentElement) {
      if (up.matches(DIAL_PAINTERS) || up.querySelector(DIAL_PAINTERS)) break;
      el = up;
    }
    inDial.push({ el, carrier, path: drawsAlarm(carrier) });
  }
  return { inDial, outside };
}

// Whether *text* names the wake-up alarm and *clock* (HH:MM).
export function namesAlarm(text, clock) {
  return (
    String(text || "").toLowerCase().includes(ALARM_ICON.label.toLowerCase()) &&
    clocksIn(text).has(clock)
  );
}

// The travel layout beside an alarm icon, from the trips' anchors (degrees),
// the sun and alarm icons in their final places ({ kind, angle, box }) and
// one travel icon's box at the angle *at* (the template, turned to each
// place):
//   1. sun and alarm icons whose boxes are less than a travel icon's width
//      plus OBSTACLE_GAP_PX apart, directly or through a chain, are one
//      obstacle; its ends are the earliest and latest corners of its boxes;
//   2. merge groups form at the anchors, as in travelLayout;
//   3. an icon on an obstacle (its box overlaps a box of it, or it lies
//      between the obstacle's ends, in a gap between its icons) moves to
//      the obstacle's end nearer the anchor of its group's earliest trip
//      (the later end on a tie), just far enough that it overlaps none of
//      the obstacle's boxes;
//   4. icons that now overlap merge again at their earliest trip's anchor,
//      and steps 3 and 4 repeat until nothing overlaps.
// Returns the icons as travelLayout does, `moved.sun` being the box at
// the end the icon moved to. A lone sun icon is an obstacle with that
// box at both ends, so travelLayout's moves are this one's on a card with
// no alarm icon.
export function edgeLayout(trips, fixed, template) {
  const boxAt = (angle) => turnBox(template.box, angle - template.at);
  const width = Math.hypot(template.box[1][0] - template.box[0][0], template.box[1][1] - template.box[0][1]);
  const anchorOf = (group) =>
    group.reduce((best, t) => (t.leave < best.leave ? t : best)).anchor;
  const root = fixed.map((_, i) => i);
  const findRoot = (i) => (root[i] === i ? i : (root[i] = findRoot(root[i])));
  for (let i = 0; i < fixed.length; i++) {
    for (let j = i + 1; j < fixed.length; j++) {
      if (separation(fixed[i].box, fixed[j].box) < width + OBSTACLE_GAP_PX) root[findRoot(i)] = findRoot(j);
    }
  }
  const clusters = new Map();
  fixed.forEach((f, i) => {
    const k = findRoot(i);
    if (!clusters.has(k)) clusters.set(k, []);
    clusters.get(k).push(f);
  });
  const obstacles = [...clusters.values()].map((members) => {
    const ref = members[0].angle;
    let lo = { d: Infinity, member: null };
    let hi = { d: -Infinity, member: null };
    for (const m of members) {
      for (const corner of m.box) {
        const d = signedAngle(pointAngle(corner), ref);
        if (d < lo.d) lo = { d, member: m };
        if (d > hi.d) hi = { d, member: m };
      }
    }
    return {
      members,
      start: (((ref + lo.d) % 360) + 360) % 360,
      end: (((ref + hi.d) % 360) + 360) % 360,
      first: lo.member,
      last: hi.member,
    };
  });
  // On the obstacle: between its ends (a gap between its icons included),
  // or overlapping a box of it.
  const clash = (angle, ob) => {
    const along = signedAngle(angle, ob.start);
    if (along > 0 && along < signedAngle(ob.end, ob.start)) return true;
    return ob.members.some((m) => separation(boxAt(angle), m.box) <= 0);
  };
  const clearOf = (ob, dir) => {
    const base = dir > 0 ? ob.end : ob.start;
    let inside = 0;
    let outside = MOVE_STEP_DEG;
    while (clash(base + dir * outside, ob)) {
      inside = outside;
      outside += MOVE_STEP_DEG;
      if (outside > 180) return base;
    }
    for (let k = 0; k < 40; k++) {
      const mid = (inside + outside) / 2;
      if (clash(base + dir * mid, ob)) inside = mid;
      else outside = mid;
    }
    // Wrapping the angle into [0, 360) can round it back onto the box.
    const wrap = (d) => (((base + dir * d) % 360) + 360) % 360;
    for (let k = 0; k < 20 && clash(wrap(outside), ob); k++) outside += 1e-9;
    return wrap(outside);
  };
  const mergeAll = (items) => {
    const parent = items.map((_, i) => i);
    const find = (i) => (parent[i] === i ? i : (parent[i] = find(parent[i])));
    const boxes = items.map((it) => boxAt(it.angle));
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        if (separation(boxes[i], boxes[j]) <= 0) parent[find(i)] = find(j);
      }
    }
    const groups = new Map();
    items.forEach((it, i) => {
      const k = find(i);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(it);
    });
    return [...groups.values()].map((members) => {
      if (members.length === 1) return members[0];
      const group = members.flatMap((m) => m.trips);
      return { trips: group, angle: anchorOf(group), moved: null };
    });
  };
  let items = mergeAll(trips.map((t) => ({ trips: [t], angle: t.anchor, moved: null })));
  for (let round = 0; round < LAYOUT_ROUNDS; round++) {
    let changed = false;
    for (const it of items) {
      for (const ob of obstacles) {
        if (!clash(it.angle, ob)) continue;
        const anchor = anchorOf(it.trips);
        const toStart = angularDistance(anchor, ob.start);
        const toEnd = angularDistance(anchor, ob.end);
        const dir = toEnd <= toStart + TIE_DEG ? 1 : -1;
        it.angle = clearOf(ob, dir);
        it.moved = { dir, sun: dir > 0 ? ob.last : ob.first };
        changed = true;
      }
    }
    const merged = mergeAll(items);
    if (merged.length !== items.length) changed = true;
    items = merged;
    if (!changed) break;
  }
  return items;
}

// The sun icons' boxes as the page lays them out, at their sun times.
function sunIconBoxes(scene, fixture, inv) {
  const out = [];
  const sun = fixture.expect.sun;
  for (const kind of sun ? ["rise", "set"] : []) {
    const marker = inv.sun.find((el) => el.getAttribute("data-kind") === kind);
    const path = marker && iconPath(marker, kind);
    const box = path && iconBox(scene, path);
    if (box) out.push({ kind, angle: angleOf(new Date(sun[kind])), box });
  }
  return out;
}

// The alarm icon checks on one fixture. *bandOf* gives the sky band's place on
// a card that paints none.
async function measureAlarm(scene, fixture, a, measured, bandOf) {
  const expect = fixture.expect.alarm;
  if (!expect) return;
  const { inv, numerals, shown, transit, marks } = measured;
  const grid = scene.grid;
  const length = grid.pixels.length;
  const edge = scene.size / 2;
  const { inDial, outside } = alarmIcons(scene.mounted.root, scene.mounted.dial);
  measured.alarmPress = [];
  if (!expect.shown) {
    a.check("no_icon", inDial.length + outside.length === 0, `${inDial.length + outside.length} alarm icons shown`);
    const named = visibleText(scene.mounted.root).filter((x) => x.toLowerCase().includes(ALARM_ICON.label.toLowerCase()));
    a.check("no_icon", named.length === 0, `the card shows ${JSON.stringify(named)}`);
    return;
  }
  a.check("icon", outside.length === 0, `${outside.length} alarm icons outside the dial`);
  a.check(
    "icon",
    inDial.length === 1,
    `${inDial.length} alarm icons (an element carrying ${ALARM_ICON.name} and drawing its path) in the dial, want 1`
  );
  if (inDial.length !== 1) {
    if (expect.moves || fixture.expect.travel) a.check("moves", false, "inconclusive: no alarm icon to lay out");
    return;
  }
  const [icon] = inDial;
  const px = iconBoxPx(icon.path);
  a.check("icon", px >= ALARM_ICON_MIN_PX, `the alarm icon box is ${px.toFixed(1)} px`);
  const box = iconBox(scene, icon.path);
  const mask = await scene.renderOne(icon.el, "tree");
  if (!mask.count) {
    a.check("icon", false, "inconclusive: the alarm icon paints nothing");
    return;
  }

  // In the gutter, clear of everything else.
  const renders = measured.rim ? measured.rim.renders : await rimRenders(scene);
  const band = skyBand(scene, renders) || (await bandOf());
  if (!band) {
    a.check("icon", false, "inconclusive: no sky band, not even on the same card with show_sun: true");
  } else {
    if (box) {
      const { inner, outer } = boxRadii(box);
      a.check(
        "icon",
        inner >= band.outer - BOX_SLACK_PX && outer <= edge + BOX_SLACK_PX,
        `the alarm icon's box ${inner.toFixed(1)}..${outer.toFixed(1)} px from the center, not wholly in the gutter ${band.outer.toFixed(1)}..${edge} px`
      );
    }
    let inward = 0;
    for (let i = 0; i < length; i++) if (mask.flags[i] && grid.radius[i] < band.outer) inward++;
    a.check("icon", inward <= COVER_TOLERANCE_PX, `the alarm icon paints ${inward} px inward of the gutter (r < ${band.outer.toFixed(1)})`);
  }
  const n = shared(mask, numerals);
  a.check("icon", n <= COVER_TOLERANCE_PX, `the alarm icon paints on the hour numerals (${n} px)`);
  for (const w of shown) {
    const k = shared(mask, w.mask);
    a.check("icon", k <= COVER_TOLERANCE_PX, `the alarm icon paints on ${w.summary} (${k} px)`);
    const l = shared(mask, w.label);
    a.check("icon", l <= COVER_TOLERANCE_PX, `the alarm icon paints on the label of ${w.summary} (${l} px)`);
  }
  for (const m of marks) {
    const k = shared(mask, m.mask);
    a.check("icon", k <= COVER_TOLERANCE_PX, `the alarm icon paints on the mark ${shownText(m.el)} (${k} px)`);
  }
  for (const [k, tr] of transit.entries()) {
    const m = shared(mask, tr.mask);
    a.check("icon", m <= COVER_TOLERANCE_PX, `the alarm icon paints on transit ${k} (${m} px)`);
  }
  for (const si of measured.sunIcons || []) {
    const m = shared(mask, si.mask);
    a.check("moves", m <= COVER_TOLERANCE_PX, `the alarm icon paints on the ${si.kind} icon (${m} px)`);
  }

  // 3:1 against the dial under it, its colour read from a joint render.
  const joint = await rimRenderShowing(scene, ALARM_PAINTER);
  let peak = 0;
  for (let i = 0; i < length; i++) if (mask.flags[i]) peak = Math.max(peak, mask.data[grid.pixels[i] * 4 + 3]);
  const strong = [];
  const under = [];
  for (let i = 0; i < length; i++) {
    if (!mask.flags[i]) continue;
    const p = grid.pixels[i];
    under.push(rgbaAt(renders.withRim.data, p));
    if (mask.data[p * 4 + 3] >= STRONG_SHARE * peak) strong.push(rgbaAt(joint.data, p));
  }
  const color = medianRgb(strong);
  let low = Infinity;
  let worst = null;
  for (const u of under) {
    const c = contrastOf(color, u);
    if (c < low) {
      low = c;
      worst = u;
    }
  }
  a.check("icon", low >= ALARM_CONTRAST, `the alarm icon ${hex(color)} on ${hex(worst)}: ${low.toFixed(2)}:1`);

  // Its place: at its time, or moved off a sun icon.
  const want = angleOf(new Date(expect.at));
  const got = meanAngle(grid, mask);
  const sunBoxes = sunIconBoxes(scene, fixture, inv);
  if (!box) {
    a.check("icon", false, "inconclusive: the alarm icon has no box on screen");
  } else {
    const center = pointAngle(boxCenter(box));
    const atTime = turnBox(box, want - center);
    const hit = sunBoxes.filter((x) => separation(atTime, x.box) <= 0);
    a.check(
      "moves",
      expect.moves === hit.length > 0,
      `inconclusive: the fixture is built for the alarm icon ${expect.moves ? "to overlap" : "to clear"} a sun icon at ${expect.clock}, and there its box ${hit.length ? `overlaps the ${hit[0].kind} icon` : "overlaps none"}`
    );
    if (hit.length) {
      const from = hit[0];
      const dir = signedAngle(want, from.angle) < -TIE_DEG ? -1 : 1;
      const side = signedAngle(center, from.angle);
      a.check("moves", side * dir > 0, `the alarm icon should move ${dir > 0 ? "later" : "earlier"} off the ${from.kind} icon, and sits ${side.toFixed(2)} deg from it`);
      const gapPx = separation(box, from.box);
      a.check(
        "moves",
        gapPx >= -BOX_SLACK_PX && gapPx <= MOVE_GAP_MAX_PX + BOX_SLACK_PX,
        `the alarm icon's box is ${gapPx.toFixed(2)} px from the ${from.kind} icon's, want 0 to ${MOVE_GAP_MAX_PX}`
      );
    } else {
      a.check(
        "icon",
        angularDistance(got, want) <= ALARM_ANGLE_TOLERANCE_DEG,
        `the alarm icon paints at ${got.toFixed(2)} deg, want ${want.toFixed(2)} (${expect.clock})`
      );
    }
    for (const x of sunBoxes) {
      const g = separation(box, x.box);
      a.check("moves", g > -BOX_SLACK_PX, `the alarm icon's box overlaps the ${x.kind} icon's (${g.toFixed(2)} px)`);
    }
    measured.alarm = { box, angle: center, mask, path: icon.path };
  }

  // Hovering shows "Wake-up alarm" and its time.
  const hovered = scene.samples(mask, null, HOVER_SAMPLES);
  a.check("icon", hovered.length > 0, "inconclusive: no hover sample on the alarm icon");
  for (const k of hovered) {
    const { x, y } = scene.screenPoint(k);
    const top = scene.mounted.root.elementsFromPoint(x, y)[0];
    const tip = top ? tooltipAt(top) : null;
    a.check("icon", namesAlarm(tip, expect.clock), `hover on the alarm icon at ${x},${y} shows ${JSON.stringify(tip)}, want "${ALARM_ICON.label}" and ${expect.clock}`);
  }
  if (hovered.length) measured.alarmPress.push({ sample: hovered[0], clock: expect.clock });
}

// Pressing the alarm icon leaves "Wake-up alarm" and its time visible together
// in one text in the card.
async function pressAlarm(tag, fixture, width, a, plan) {
  for (const target of plan) {
    const mounted = await mount(tag, fixture, width);
    let scene = null;
    try {
      if (!mounted.dial) {
        a.check("icon", false, "inconclusive: no dial on remount");
        continue;
      }
      scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
      const { x, y } = scene.screenPoint(target.sample);
      const top = mounted.root.elementsFromPoint(x, y)[0];
      if (!top) {
        a.check("icon", false, `press: nothing at ${x},${y} on the alarm icon`);
        continue;
      }
      for (const type of ["pointerdown", "pointerup", "click"]) {
        const Ctor = type === "click" ? MouseEvent : PointerEvent;
        top.dispatchEvent(new Ctor(type, { bubbles: true, composed: true, clientX: x, clientY: y }));
      }
      if (mounted.el.updateComplete) await mounted.el.updateComplete;
      await tick();
      const texts = visibleText(mounted.root);
      a.check(
        "icon",
        texts.some((t) => namesAlarm(t, target.clock)),
        `press on the alarm icon shows no "${ALARM_ICON.label}" with ${target.clock} (visible: ${JSON.stringify(texts.slice(0, 8))})`
      );
    } finally {
      if (scene) scene.cleanup();
      mounted.remove();
    }
  }
}

// ---------------------------------------------------------------------------
// The weather marks
// ---------------------------------------------------------------------------

const escapeRe = (s) => String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const MARK_DEGREES = new RegExp(`([${MINUS}-]?)(\\d+(?:[.,]\\d+)?)\\s?°(?!\\s?[CF])`, "g");
const MARK_CELSIUS = new RegExp(`([${MINUS}-]?)(\\d+(?:[.,]\\d+)?)\\s?°\\s?C`, "g");

// The temperature text of a whole degree *value*: "−1°", "0°", "12°".
export function degreesText(value) {
  return value < 0 ? `${MINUS}${-value}°` : `${value}°`;
}

// Why a mark's own text (tooltips aside) is not what must stand on *mark* (a
// tests/sectograph_card_marks.MarkHour payload): its temperature rounded,
// halves up, "0°" never "−0°", and nothing at all for a missing temperature.
// The same rules as marks.text_failures.
export function markTextFailures(text, mark) {
  const flat = String(text || "").replace(/\s+/g, " ").trim();
  if (mark.text === null) {
    return flat ? [`${mark.clock}: a missing temperature leaves only the icon, but the mark shows ${JSON.stringify(flat)}`] : [];
  }
  const shown = [...flat.matchAll(MARK_DEGREES)].map((m) => `${m[1] ? MINUS : ""}${m[2]}°`);
  if (shown.length !== 1 || shown[0] !== mark.text) {
    return [`${mark.clock}: the mark shows ${JSON.stringify(flat)} (temperatures ${JSON.stringify(shown)}), want ${JSON.stringify(mark.text)} for ${mark.temperature} °C`];
  }
  return [];
}

// Why *text* is not the read-out of *mark*: the hour, the condition's name,
// the temperature in °C rounded as on the mark and the chance of precipitation
// as a whole percent (halves up), each left out (never blank) when missing.
// The same rules as marks.readout_failures.
export function markReadoutFailures(text, mark) {
  if (!text) return [`${mark.clock}: no read-out`];
  const flat = String(text).replace(/\s+/g, " ").trim();
  const out = [];
  if (!clocksIn(flat).has(mark.clock)) out.push(`${mark.clock}: the read-out ${JSON.stringify(flat)} names no ${mark.clock}`);
  const name = mark.name;
  if (name !== null && !flat.includes(name)) out.push(`${mark.clock}: the read-out ${JSON.stringify(flat)} names no ${JSON.stringify(name)}`);
  const others = MARK_NAMES.filter((n) => n !== name && (name === null || !name.includes(n)));
  const wrong = others.filter((n) => new RegExp(`\\b${escapeRe(n)}\\b`).test(flat));
  if (wrong.length) out.push(`${mark.clock}: the read-out ${JSON.stringify(flat)} names ${JSON.stringify(wrong)}`);
  const celsius = [...flat.matchAll(MARK_CELSIUS)].map((m) => `${m[1] ? MINUS : ""}${m[2]}`);
  if (mark.degrees === null) {
    if (flat.includes("°")) out.push(`${mark.clock}: a missing temperature is left out, but the read-out is ${JSON.stringify(flat)}`);
  } else {
    const want = degreesText(mark.degrees).slice(0, -1);
    if (celsius.length !== 1 || celsius[0] !== want) {
      out.push(`${mark.clock}: the read-out ${JSON.stringify(flat)} shows ${JSON.stringify(celsius)} °C, want ${want} °C`);
    }
  }
  const hasChance = flat.includes("%") || flat.toLowerCase().includes("precipitation");
  if (mark.chance === null) {
    if (hasChance) out.push(`${mark.clock}: a missing chance is left out, but the read-out is ${JSON.stringify(flat)}`);
  } else {
    const shown = String(Math.round(mark.chance));
    const ok = new RegExp(`(?<![\\d.])${escapeRe(shown)}\\s?%`).test(flat) && flat.toLowerCase().includes("precipitation");
    if (!ok) out.push(`${mark.clock}: the read-out ${JSON.stringify(flat)} shows no ${shown} % precipitation`);
  }
  for (const b of blankFailures(flat)) out.push(`${mark.clock}: ${b}`);
  return out;
}

// The weather marks *root* shows: each displayed MARK_PAINTER element,
// outermost of nested ones; `inDial` those inside *dial*, `outside` the
// rest.
export function weatherMarks(root, dial) {
  const found = [...root.querySelectorAll(MARK_PAINTER)].filter(displayed);
  const outer = found.filter((el) => !found.some((o) => o !== el && o.contains(el)));
  return {
    inDial: outer.filter((el) => dial && dial.contains(el)),
    outside: outer.filter((el) => !dial || !dial.contains(el)),
  };
}

function markPaths(el) {
  return [...el.querySelectorAll("path")].filter(
    (p) => !p.closest("title") && displayed(p) && (p.getAttribute("d") || "").trim()
  );
}

// The elements of a mark holding text of their own (no <title>).
function markTextElements(el) {
  return [el, ...el.querySelectorAll("*")].filter((n) => {
    const tag = n.tagName.toLowerCase();
    if (tag === "title" || tag === "style" || n.closest("title")) return false;
    const own = [...n.childNodes]
      .filter((c) => c.nodeType === Node.TEXT_NODE)
      .map((c) => c.textContent)
      .join("")
      .trim();
    return own !== "" && displayed(n);
  });
}

// The WEATHER_ICONS names whose path one of *paths* draws.
function drawnWeatherIcons(paths) {
  return Object.entries(WEATHER_ICONS)
    .filter(([, d]) => paths.some((p) => samePath(p.getAttribute("d"), d)))
    .map(([name]) => name);
}

export function circularMean(angles) {
  let sx = 0;
  let sy = 0;
  for (const a of angles) {
    sx += Math.sin((a * Math.PI) / 180);
    sy += Math.cos((a * Math.PI) / 180);
  }
  return ((Math.atan2(sx, sy) * 180) / Math.PI + 360) % 360;
}

// The smallest box holding *points* (dial-centered px, y down) with its sides
// along and across the radial at dial angle *deg*, grown by *pad* px on every
// side: four corners.
export function orientedBox(points, deg, pad = 0) {
  const r = (deg * Math.PI) / 180;
  const t = [Math.cos(r), Math.sin(r)];
  const n = [Math.sin(r), -Math.cos(r)];
  let [u0, u1, v0, v1] = [Infinity, -Infinity, Infinity, -Infinity];
  for (const [x, y] of points) {
    const u = x * t[0] + y * t[1];
    const v = x * n[0] + y * n[1];
    [u0, u1] = [Math.min(u0, u), Math.max(u1, u)];
    [v0, v1] = [Math.min(v0, v), Math.max(v1, v)];
  }
  return [
    [u0 - pad, v0 - pad],
    [u1 + pad, v0 - pad],
    [u1 + pad, v1 + pad],
    [u0 - pad, v1 + pad],
  ].map(([u, v]) => [u * t[0] + v * n[0], u * t[1] + v * n[1]]);
}

// The dial-centered centers of every pixel of *mask*'s image painted above
// its threshold (read from the raw image, which the polar grid thins out
// at the edge).
function paintedPoints(scene, mask) {
  const out = [];
  const size = scene.size;
  const c = size / 2;
  for (let p = 0; p < size * size; p++) {
    if (mask.data[p * 4 + 3] > mask.threshold) out.push([(p % size) + 0.5 - c, Math.floor(p / size) + 0.5 - c]);
  }
  return out;
}

// One mark as the page lays it out: its icon (the first path it draws) and the
// icon's box, its text elements, their painted box, each one's angle (its box
// center's), the mark's angle (the mean of the two: its position) and its box
// (the smallest box holding both, along the radial at that angle).
async function markParts(scene, el) {
  const paths = markPaths(el);
  const icon = paths[0] || null;
  const iconBoxPts = icon ? iconBox(scene, icon) : null;
  const iconAngle = iconBoxPts ? pointAngle(boxCenter(iconBoxPts)) : null;
  const texts = markTextElements(el);
  let textMask = null;
  let textBox = null;
  let textAngle = null;
  if (texts.length) {
    textMask = await scene.render(new Map(texts.map((t) => [t, "tree"])));
    const pts = paintedPoints(scene, textMask);
    if (pts.length) {
      const ref = iconAngle !== null ? iconAngle : circularMean(pts.map(pointAngle));
      textBox = orientedBox(pts, ref, 0.5);
      textAngle = pointAngle(boxCenter(textBox));
    }
  }
  const angles = [iconAngle, textAngle].filter((a) => a !== null);
  const angle = angles.length ? circularMean(angles) : null;
  const box = angle === null ? null : orientedBox([...(iconBoxPts || []), ...(textBox || [])], angle);
  return {
    el,
    paths,
    icon,
    iconBox: iconBoxPts,
    iconAngle,
    texts,
    text: shownText(el),
    textMask,
    textBox,
    textAngle,
    angle,
    box,
    names: drawnWeatherIcons(paths),
  };
}

// The marks of *found* (markParts) by the hour of *hours* (the fixture's
// expect.marks.hours) each stands for: within MARK_ANGLE_TOLERANCE_DEG of
// its angle. `stray` lists the marks standing for none, or for an hour
// another mark already stands for.
export function marksByHour(found, hours) {
  const byHour = new Map();
  const stray = [];
  for (const m of found) {
    const near = m.angle === null ? [] : hours.filter((h) => angularDistance(m.angle, h.angle) <= MARK_ANGLE_TOLERANCE_DEG);
    if (near.length !== 1 || byHour.has(near[0].hour)) stray.push(m);
    else byHour.set(near[0].hour, m);
  }
  return { byHour, stray };
}

// On boxes: *marks* ({ hour, box }) in time order, each left out when its box
// overlaps a box of *fixed* (the sun, alarm and travel icons in their final
// places, { kind, box }) or of an earlier mark that shows. Each result says
// whether it shows, what it is on, and whether a box it was judged against
// lies within *slack* px either way (then either outcome stands).
export function marksShown(marks, fixed, slack = 0) {
  const kept = [];
  return [...marks]
    .sort((a, b) => a.hour - b.hour)
    .map((m) => {
      const seps = [
        ...fixed.map((f) => ({ kind: f.kind, sep: separation(m.box, f.box) })),
        ...kept.map((k) => ({ kind: `the ${String(k.hour).padStart(2, "0")}:00 mark`, sep: separation(m.box, k.box) })),
      ];
      const on = seps.filter((s) => s.sep <= 0).map((s) => s.kind);
      const borderline = seps.some((s) => Math.abs(s.sep) < slack);
      const shown = on.length === 0;
      if (shown) kept.push(m);
      return { hour: m.hour, shown, on, borderline, nearest: Math.min(Infinity, ...seps.map((s) => s.sep)) };
    });
}

// The sun, alarm and travel icons' boxes as the page lays them out.
function edgeIconBoxes(scene, inv) {
  const out = [];
  for (const marker of inv.sun) {
    const kind = marker.getAttribute("data-kind");
    const path = SUN_ICONS[kind] ? iconPath(marker, kind) : null;
    const box = path && iconBox(scene, path);
    if (box) out.push({ kind: `the ${kind === "rise" ? "sunrise" : "sunset"} icon`, travel: false, box });
  }
  for (const a of alarmIcons(scene.mounted.root, scene.mounted.dial).inDial) {
    const box = iconBox(scene, a.path);
    if (box) out.push({ kind: "the alarm icon", travel: false, box });
  }
  for (const t of inv.travel) {
    const path = [...t.querySelectorAll("path")].find((p) =>
      Object.values(TRAVEL_ICONS).some((d) => samePath(p.getAttribute("d"), d))
    );
    const box = path && iconBox(scene, path);
    if (box) out.push({ kind: `a travel icon (${subtreeTooltips(t).split("\n")[0] || "?"})`, travel: true, box });
  }
  return out;
}

// The same card as *fixture* with no sun, alarm or travel icon, at
// *width*: its marks' parts by hour (marks never move, so a mark the card
// leaves out has its box here).
async function controlMarks(tag, fixture, width) {
  const config = { ...fixture.config, show_sun: false };
  delete config.alarm_time_entity;
  delete config.alarm_switch_entity;
  delete config.transit_entities;
  const mounted = await mount(tag, { ...fixture, config }, width);
  let scene = null;
  try {
    if (!mounted.dial) return null;
    scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
    const found = [];
    for (const el of weatherMarks(mounted.root, mounted.dial).inDial) found.push(await markParts(scene, el));
    return { size: scene.size, ...marksByHour(found, fixture.expect.marks.hours) };
  } finally {
    if (scene) scene.cleanup();
    mounted.remove();
  }
}

// The colour of *mask*'s strongly painted pixels as *joint* paints them,
// and its lowest contrast against the pixels of *under* below its painted
// area.
function contrastAgainst(grid, mask, joint, under) {
  let peak = 0;
  for (let i = 0; i < grid.pixels.length; i++) if (mask.flags[i]) peak = Math.max(peak, mask.data[grid.pixels[i] * 4 + 3]);
  const strong = [];
  const below = [];
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!mask.flags[i]) continue;
    const p = grid.pixels[i];
    below.push(rgbaAt(under.data, p));
    if (mask.data[p * 4 + 3] >= STRONG_SHARE * peak) strong.push(rgbaAt(joint.data, p));
  }
  const color = medianRgb(strong);
  let low = Infinity;
  let worst = null;
  for (const u of below) {
    const c = contrastOf(color, u);
    if (c < low) [low, worst] = [c, u];
  }
  return { color, low, worst };
}

// The weather mark checks on one fixture. *controlOf* mounts the same card
// with no other edge icon.
async function measureMarks(scene, fixture, mv, measured, controlOf) {
  const expect = fixture.expect.marks;
  if (!expect) return;
  const { inv, numerals, shown, transit, marks } = measured;
  const grid = scene.grid;
  const length = grid.pixels.length;
  const edge = scene.size / 2;
  const hours = expect.hours;
  const clock = (h) => `${String(h).padStart(2, "0")}:00`;
  measured.marksPress = [];
  const { inDial, outside } = weatherMarks(scene.mounted.root, scene.mounted.dial);
  mv.check("marks", outside.length === 0, `${outside.length} weather marks outside the dial`);
  const found = [];
  for (const el of inDial) found.push(await markParts(scene, el));
  const { byHour, stray } = marksByHour(found, hours);
  for (const m of stray) {
    mv.check(
      "marks",
      false,
      m.angle === null
        ? "inconclusive: a weather mark shows neither an icon nor a text"
        : `a weather mark at ${m.angle.toFixed(2)} deg (${(m.angle / 15).toFixed(3)} h) stands for no forecast hour's mark (${hours.map((h) => h.clock).join(", ") || "none"})`
    );
  }

  // The marks yield to the sun, alarm and travel icons in their final places;
  // a missing mark's box comes from the control card.
  const fixed = edgeIconBoxes(scene, inv);
  const needControl = hours.some((h) => !byHour.has(h.hour)) || expect.temperature_only !== null;
  const control = needControl ? await controlOf() : null;
  if (needControl && (!control || control.size !== scene.size)) {
    mv.check("left_out", false, "inconclusive: the same card with no other edge icon did not render at this size");
  }
  for (const h of hours) {
    if (byHour.has(h.hour) || (control && control.byHour.has(h.hour))) continue;
    mv.check("marks", false, `no weather mark at ${h.clock}, not even on the same card with no other edge icon`);
  }
  const partsOf = (h) => byHour.get(h) || (control && control.byHour.get(h)) || null;
  const boxed = [];
  for (const h of hours) {
    const parts = partsOf(h.hour);
    if (parts && parts.box) boxed.push({ hour: h.hour, box: parts.box });
    else mv.check("left_out", false, `inconclusive: no box for the ${h.clock} mark, not even on the same card with no other edge icon`);
  }
  const layout = marksShown(boxed, fixed, MARK_BOX_SLACK_PX);
  for (const r of layout) {
    if (r.borderline) continue;
    const isShown = byHour.has(r.hour);
    mv.check(
      "left_out",
      isShown === r.shown,
      r.shown
        ? `the ${clock(r.hour)} mark is left out, but its box overlaps no other edge icon (${r.nearest.toFixed(1)} px from the nearest)`
        : `the ${clock(r.hour)} mark shows, but its box overlaps ${r.on.join(" and ")}`
    );
  }
  if (expect.left_out !== null) {
    const built = [...expect.left_out].sort((a, b) => a - b);
    const ruled = layout.filter((r) => !r.shown).map((r) => r.hour);
    const edgy = layout.filter((r) => r.borderline).map((r) => clock(r.hour));
    mv.check(
      "left_out",
      JSON.stringify(built) === JSON.stringify(ruled) && edgy.length === 0,
      `inconclusive: the fixture is built to leave out ${JSON.stringify(built.map(clock))}, and the boxes as laid out leave out ${JSON.stringify(ruled.map(clock))}${edgy.length ? ` (within ${MARK_BOX_SLACK_PX} px: ${edgy.join(", ")})` : ""}`
    );
  }
  if (expect.temperature_only) {
    const t = expect.temperature_only;
    const parts = (control && control.byHour.get(t.hour)) || byHour.get(t.hour) || null;
    if (!parts || !parts.textBox || !parts.iconBox) {
      mv.check("left_out", false, `inconclusive: no icon and temperature box for the ${clock(t.hour)} mark`);
    } else {
      const side = signedAngle(parts.textAngle, parts.iconAngle) > 0 ? "later" : "earlier";
      if (side === t.side) {
        const onText = fixed.filter(
          (f) =>
            f.travel &&
            separation(f.box, parts.textBox) <= -MARK_BOX_SLACK_PX &&
            separation(f.box, parts.iconBox) >= MARK_BOX_SLACK_PX
        );
        mv.check(
          "left_out",
          onText.length > 0,
          `inconclusive: the ${clock(t.hour)} mark's temperature lies ${side} of its icon, and no travel icon lies on the temperature only (more than ${MARK_BOX_SLACK_PX} px into it, as far clear of the icon)`
        );
        mv.check("left_out", !byHour.has(t.hour), `the ${clock(t.hour)} mark shows with a travel icon on its temperature`);
        if (onText.length) measured.marksTemperatureOnly = true;
      }
    }
  }
  if (expect.moved_onto !== null && expect.moved_onto !== undefined) {
    const hour = expect.moved_onto;
    const parts = partsOf(hour);
    const anchors = ((fixture.expect.travel && fixture.expect.travel.trips) || []).map((t) => t.anchor);
    if (parts && parts.box) {
      const landed = fixed.filter((f) => {
        if (!f.travel || separation(f.box, parts.box) > -MARK_BOX_SLACK_PX) return false;
        const at = pointAngle(boxCenter(f.box));
        return anchors.some(
          (a) => angularDistance(a, at) > 0.1 && separation(turnBox(f.box, signedAngle(a, at)), parts.box) >= MARK_BOX_SLACK_PX
        );
      });
      if (landed.length) {
        measured.marksMovedOnto = true;
        mv.check("left_out", !byHour.has(hour), `the ${clock(hour)} mark shows with a travel icon moved onto it`);
      }
    }
  }

  // Each mark's icon, temperature, place and contrast; Its read-out on hover.
  const renders = measured.rim ? measured.rim.renders : await rimRenders(scene);
  const band = measured.skyBand || skyBand(scene, renders);
  const joint = byHour.size ? await rimRenderShowing(scene, MARK_PAINTER) : null;
  const generic = [];
  for (const h of hours) {
    const m = byHour.get(h.hour);
    if (!m) continue;
    if (h.generic) {
      mv.check("marks", m.paths.length > 0 && m.names.length === 0, `the ${h.clock} mark (${JSON.stringify(h.condition)}) draws ${m.names.join(", ") || (m.paths.length ? "an icon" : "no icon")}, want the generic weather icon`);
      generic.push(m);
    } else {
      const ok = m.names.length === 1 && h.icons.some((d) => samePath(d, WEATHER_ICONS[m.names[0]]));
      mv.check("marks", ok, `the ${h.clock} mark (${h.condition}) draws ${m.names.join(", ") || "no listed weather icon"}`);
    }
    const px = m.icon ? iconBoxPx(m.icon) : 0;
    mv.check("marks", px >= MARK_ICON_MIN_PX, `the ${h.clock} mark's icon box is ${px.toFixed(1)} px`);
    for (const f of markTextFailures(m.text, h)) mv.check("marks", false, f);
    mv.check(
      "marks",
      angularDistance(m.angle, h.angle) <= MARK_ANGLE_TOLERANCE_DEG,
      `the ${h.clock} mark sits at ${m.angle.toFixed(2)} deg, want ${h.angle} within ${MARK_ANGLE_TOLERANCE_DEG}`
    );
    const mask = await scene.renderOne(m.el, "tree");
    if (!mask.count) {
      mv.check("marks", false, `inconclusive: the ${h.clock} mark paints nothing`);
      continue;
    }
    if (!band) {
      mv.check("marks", false, "inconclusive: no sky band to find the gutter by");
    } else {
      const { inner, outer } = boxRadii(m.box);
      mv.check(
        "marks",
        inner >= band.outer - BOX_SLACK_PX && outer <= edge + BOX_SLACK_PX,
        `the ${h.clock} mark's box ${inner.toFixed(1)}..${outer.toFixed(1)} px from the center, not wholly in the gutter ${band.outer.toFixed(1)}..${edge} px`
      );
      let inward = 0;
      for (let i = 0; i < length; i++) if (mask.flags[i] && grid.radius[i] < band.outer) inward++;
      mv.check("marks", inward <= COVER_TOLERANCE_PX, `the ${h.clock} mark paints ${inward} px inward of the gutter`);
    }
    const n = shared(mask, numerals);
    mv.check("marks", n <= COVER_TOLERANCE_PX, `the ${h.clock} mark paints on the hour numerals (${n} px)`);
    for (const w of shown) {
      const k = shared(mask, w.mask) + shared(mask, w.label);
      mv.check("marks", k <= COVER_TOLERANCE_PX, `the ${h.clock} mark paints on ${w.summary} or its label (${k} px)`);
    }
    for (const mk of marks) {
      const k = shared(mask, mk.mask);
      mv.check("marks", k <= COVER_TOLERANCE_PX, `the ${h.clock} mark paints on the mark ${shownText(mk.el)} (${k} px)`);
    }
    for (const [k, tr] of transit.entries()) {
      const s = shared(mask, tr.mask);
      mv.check("marks", s <= COVER_TOLERANCE_PX, `the ${h.clock} mark paints on transit ${k} (${s} px)`);
    }
    // 3:1 for the icon and 4.5:1 for the temperature, against the gutter.
    const iconMask = m.icon ? await scene.renderOne(m.icon.closest("svg") || m.icon, "tree") : null;
    if (iconMask && iconMask.count) {
      const c = contrastAgainst(grid, iconMask, joint, renders.withRim);
      mv.check("marks", c.low >= MARK_ICON_CONTRAST, `the ${h.clock} mark's icon ${hex(c.color)} on ${hex(c.worst)}: ${c.low.toFixed(2)}:1`);
    } else {
      mv.check("marks", false, `inconclusive: the ${h.clock} mark's icon paints nothing`);
    }
    if (h.text !== null) {
      if (m.textMask && m.textMask.count) {
        const c = contrastAgainst(grid, m.textMask, joint, renders.withRim);
        mv.check("marks", c.low >= MARK_TEXT_CONTRAST, `the ${h.clock} mark's temperature ${hex(c.color)} on ${hex(c.worst)}: ${c.low.toFixed(2)}:1`);
      } else {
        mv.check("marks", false, `inconclusive: the ${h.clock} mark's temperature paints nothing`);
      }
    }
    // Hovering shows the read-out.
    const hovered = scene.samples(mask, null, HOVER_SAMPLES);
    mv.check("read_out", hovered.length > 0, `inconclusive: no hover sample on the ${h.clock} mark`);
    for (const k of hovered) {
      const { x, y } = scene.screenPoint(k);
      const top = scene.mounted.root.elementsFromPoint(x, y)[0];
      const tip = top ? tooltipAt(top) : null;
      for (const f of markReadoutFailures(tip, h)) mv.check("read_out", false, `hover at ${x},${y}: ${f}`);
    }
    if (hovered.length) measured.marksPress.push({ sample: hovered[0], mark: h });
  }
  // "A generic weather icon" is one icon.
  const shapes = new Set(generic.map((m) => m.paths.map((p) => pathTokens(p.getAttribute("d")).join(" ")).join("|")));
  mv.check("marks", shapes.size <= 1, `the generic weather icon has ${shapes.size} shapes`);
}

// Pressing a weather mark leaves its read-out visible in one text in the card.
async function pressMarks(tag, fixture, width, mv, plan) {
  for (const target of plan) {
    const mounted = await mount(tag, fixture, width);
    let scene = null;
    try {
      if (!mounted.dial) {
        mv.check("read_out", false, "inconclusive: no dial on remount");
        continue;
      }
      scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
      const { x, y } = scene.screenPoint(target.sample);
      const top = mounted.root.elementsFromPoint(x, y)[0];
      if (!top) {
        mv.check("read_out", false, `press: nothing at ${x},${y} on the ${target.mark.clock} mark`);
        continue;
      }
      for (const type of ["pointerdown", "pointerup", "click"]) {
        const Ctor = type === "click" ? MouseEvent : PointerEvent;
        top.dispatchEvent(new Ctor(type, { bubbles: true, composed: true, clientX: x, clientY: y }));
      }
      if (mounted.el.updateComplete) await mounted.el.updateComplete;
      await tick();
      const texts = visibleText(mounted.root);
      mv.check(
        "read_out",
        texts.some((t) => markReadoutFailures(t, target.mark).length === 0),
        `press on the ${target.mark.clock} mark shows no read-out (${markReadoutFailures(texts.find((t) => clocksIn(t).has(target.mark.clock)) || "", target.mark)[0] || ""}; visible: ${JSON.stringify(texts.slice(0, 8))})`
      );
    } finally {
      if (scene) scene.cleanup();
      mounted.remove();
    }
  }
}

// Share of shared pixels where the joint render matches "event over
// transit" better than "transit over event".
function eventOnTopShare(grid, eventMask, transitMask, joint) {
  const rgba = (data, p) => [0, 1, 2, 3].map((k) => data[p * 4 + k] / 255);
  const over = (top, bottom) => {
    const a = top[3] + bottom[3] * (1 - top[3]);
    if (a === 0) return [0, 0, 0, 0];
    const c = [0, 1, 2].map(
      (k) => (top[k] * top[3] + bottom[k] * bottom[3] * (1 - top[3])) / a
    );
    return [...c, a];
  };
  const dist = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
  let total = 0;
  let eventTop = 0;
  for (let i = 0; i < grid.pixels.length; i++) {
    if (!(eventMask.flags[i] && transitMask.flags[i])) continue;
    const p = grid.pixels[i];
    const e = rgba(eventMask.data, p);
    const t = rgba(transitMask.data, p);
    const j = rgba(joint.data, p);
    total += 1;
    if (dist(j, over(e, t)) <= dist(j, over(t, e))) eventTop += 1;
  }
  return total ? eventTop / total : 1;
}

// What takes a press over an event wedge: the "+N" marks and the boxes of
// the in-wedge icons.
async function coversOf(scene, fixture, inv) {
  const masks = [wedgeIconMask(scene, fixture)];
  for (const m of inv.marks) masks.push(await scene.renderOne(m, "tree"));
  return union(masks, scene.grid.pixels.length);
}

// Pressing a wedge or mark leaves its summaries visible as unclipped text;
// pressing a sun marker (`sun_icons`, verdicts in *s*) leaves its name and
// time visible together in one text.
async function pressChecks(tag, fixture, width, v, s) {
  const sun = fixture.expect.sun;
  const targets = [
    ...fixture.expect.events
      .filter((e) => !e.overflow)
      .map((e) => ({ kind: "wedge", summaries: [e.summary], check: "wedges" })),
    ...fixture.expect.stretches.map((s) => ({ kind: "mark", summaries: s, check: "overflow_marks" })),
    ...(sun
      ? ["rise", "set"].map((sunKind) => ({
          kind: "sun",
          sunKind,
          summaries: [SUN_ICONS[sunKind].label],
          check: "sun_icons",
        }))
      : []),
  ];
  for (const target of targets) {
    const verdicts = target.kind === "sun" ? s : v;
    const mounted = await mount(tag, fixture, width);
    let scene = null;
    try {
      if (!mounted.dial) {
        verdicts.check(target.check, false, "inconclusive: no dial on remount");
        continue;
      }
      scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
      const inv = inventory(mounted.root);
      let el;
      if (target.kind === "wedge") {
        el = (inv.wedges.find((w) => w.summary === target.summaries[0].trim()) || {}).el;
      } else if (target.kind === "sun") {
        el = inv.sun.find((m) => m.getAttribute("data-kind") === target.sunKind);
      } else {
        el = inv.marks.find((m) => target.summaries.every((s) => (tooltipOf(m) || "").includes(s)));
      }
      if (!el) {
        verdicts.check(target.check, false, `press: no ${target.kind} for ${target.summaries.join(", ")}`);
        continue;
      }
      const mask = await (target.kind === "wedge" ? scene.render(wedgeMarks({ el, markers: [...el.querySelectorAll(".continues")] })) : scene.renderOne(el, "tree"));
      // `wedges` asks for the summary on a press within the part of the
      // wedge that no "+N" mark or in-wedge icon covers (a press on a mark
      // lists the mark's events instead, one on an icon its trip), so a
      // wedge's press point keeps clear of both, as pressLabels' does.
      const exclude = target.kind === "wedge" ? await coversOf(scene, fixture, inv) : null;
      const [i] = scene.samples(mask, exclude, 1);
      if (i === undefined) {
        verdicts.check(target.check, false, `press: ${target.summaries[0]} paints nothing${exclude ? ' that no "+N" mark or in-wedge icon covers' : ""}`);
        continue;
      }
      const { x, y } = scene.screenPoint(i);
      const top = mounted.root.elementsFromPoint(x, y)[0];
      for (const type of ["pointerdown", "pointerup", "click"]) {
        const Ctor = type === "click" ? MouseEvent : PointerEvent;
        top.dispatchEvent(
          new Ctor(type, { bubbles: true, composed: true, clientX: x, clientY: y })
        );
      }
      if (mounted.el.updateComplete) await mounted.el.updateComplete;
      await tick();
      const texts = visibleText(mounted.root);
      if (target.kind === "sun") {
        const label = target.summaries[0];
        s.check(
          "sun_icons",
          texts.some((t) => namesTime(t, label, sun[target.sunKind])),
          `press on the ${target.sunKind} marker shows no "${label}" with its time (visible: ${JSON.stringify(texts.slice(0, 8))})`
        );
        continue;
      }
      // A blank summary has nothing to show.
      for (const s of target.summaries.filter((x) => x.trim() !== "")) {
        v.check(
          target.check,
          texts.some((t) => t.includes(titleOf(s))),
          `press on ${target.kind} ${target.summaries[0]} leaves ${JSON.stringify(s)} hidden`
        );
      }
    } finally {
      if (scene) scene.cleanup();
      mounted.remove();
    }
  }
}

// ---------------------------------------------------------------------------
// The labels
// ---------------------------------------------------------------------------

// The pure parts below are exported for the node unit test
// (tests/test_sectograph_fixture_render.py); coordinates are dial pixels,
// y down, angles clockwise from the top.

export function graphemes(text) {
  const seg = new Intl.Segmenter("en", { granularity: "grapheme" });
  return [...seg.segment(String(text))].map((s) => s.segment);
}

// What a shown string is, measured against the summary: the whole summary, a
// prefix of `chars` characters plus "…" (a trailing space before the "…" not
// counted), or neither.
export function shownForm(summary, text) {
  const t = String(text).replace(/\s+/g, " ").trim();
  const whole = String(summary).replace(/\s+/g, " ").trim();
  if (t === whole) return { kind: "whole", chars: graphemes(whole).length };
  if (!t.endsWith(ELLIPSIS)) return { kind: "other", chars: 0 };
  const base = t.slice(0, -ELLIPSIS.length).trimEnd();
  const g = graphemes(base);
  const w = graphemes(whole);
  const isPrefix = g.length < w.length && g.every((c, i) => c === w[i]);
  if (!isPrefix || g.length === 0) return { kind: "other", chars: 0 };
  return { kind: "truncated", chars: g.length };
}

// The prefix of `chars` characters plus "…", the trailing space dropped.
export function prefixText(summary, chars) {
  return graphemes(summary).slice(0, chars).join("").trimEnd() + ELLIPSIS;
}

// The string a box `boxWidth` wide shows of `text` under text-overflow:
// ellipsis: the longest prefix whose width plus "…" fits, then "…".
export function ellipsisShown(text, boxWidth, widthOf) {
  if (widthOf(text) <= boxWidth + 0.5) return text;
  const g = graphemes(text);
  let best = "";
  for (let k = 1; k < g.length; k++) {
    const head = g.slice(0, k).join("");
    if (widthOf(head + ELLIPSIS) <= boxWidth + 0.01) best = head;
    else break;
  }
  return best + ELLIPSIS;
}

// The axis `dir` (a unit vector) of a label whose glyphs' midpoint is
// `mid`, about the dial center `c`: its angle (from the axis, on the side
// of the center the midpoint lies), how far the axis is from the line to
// the center (degrees) and whether the text runs outward.
export function axisVerdict(dir, mid, c) {
  const [dx, dy] = dir;
  const rx = mid[0] - c[0];
  const ry = mid[1] - c[1];
  const r = Math.hypot(rx, ry);
  const along = r > 0 ? (dx * rx + dy * ry) / r : 0;
  const deviation = (Math.acos(Math.min(1, Math.abs(along))) * 180) / Math.PI;
  // The radial direction the axis lies along, pointing at the midpoint.
  const sx = along >= 0 ? dx : -dx;
  const sy = along >= 0 ? dy : -dy;
  const angle = ((Math.atan2(sx, -sy) * 180) / Math.PI + 360) % 360;
  return { angle, deviation, outward: along > 0 };
}

// Whether a radial label at `angle` running outward (or not) reads the
// right way: center to rim below 180, rim to center from 180 (bottom to top
// at exactly 180).
export function readsAsRequired(angle, outward) {
  const a = ((angle % 360) + 360) % 360;
  const from180 = a >= 180 - SIDE_TOLERANCE_DEG && a < 360 - SIDE_TOLERANCE_DEG;
  const nearTop = a >= 360 - SIDE_TOLERANCE_DEG;
  if (nearTop) return outward;
  return from180 ? !outward : outward;
}

function polarPoint(c, r, deg) {
  const a = (deg * Math.PI) / 180;
  return [c[0] + r * Math.sin(a), c[1] - r * Math.cos(a)];
}

function steps(from, to, step) {
  const n = Math.max(1, Math.ceil((to - from) / step));
  return Array.from({ length: n + 1 }, (_, k) => from + ((to - from) * k) / n);
}

// Whether a rectangle `length` by `thick`, its midpoint at radius `rm` on
// the radial line at `phi`, lies in `area` (x, y) => bool and between
// radii `ring` [inner, outer]. Corners first, then the edges, then the
// inside, every FIT_SAMPLE_PX.
export function rectFits(area, c, ring, rm, phi, length, thick) {
  if (length < 0 || thick <= 0) return false;
  const a = (phi * Math.PI) / 180;
  const u = [Math.sin(a), -Math.cos(a)];
  const n = [Math.cos(a), Math.sin(a)];
  const at = (s, t) => [c[0] + s * u[0] + t * n[0], c[1] + s * u[1] + t * n[1]];
  const s0 = rm - length / 2;
  const s1 = rm + length / 2;
  const h = thick / 2;
  const ok = (s, t) => {
    const [x, y] = at(s, t);
    const r = Math.hypot(x - c[0], y - c[1]);
    if (r < ring[0] - 1e-6 || r > ring[1] + 1e-6) return false;
    return area(x, y);
  };
  for (const [s, t] of [[s0, -h], [s0, h], [s1, -h], [s1, h]]) {
    if (!ok(s, t)) return false;
  }
  const ss = steps(s0, s1, FIT_SAMPLE_PX);
  const ts = steps(-h, h, FIT_SAMPLE_PX);
  for (const s of ss) if (!ok(s, -h) || !ok(s, h)) return false;
  for (const t of ts) if (!ok(s0, t) || !ok(s1, t)) return false;
  for (const s of ss) for (const t of ts) if (!ok(s, t)) return false;
  return true;
}

// The first angle in [a0, a1] (scanned from the middle outward every
// `step` degrees) at which rectFits holds, or null.
export function fitAngle(area, c, ring, rm, a0, a1, length, thick, step = FIT_STEP_DEG) {
  const mid = (a0 + a1) / 2;
  const half = (a1 - a0) / 2;
  for (let k = 0; k * step <= half + 1e-9; k++) {
    for (const phi of k === 0 ? [mid] : [mid - k * step, mid + k * step]) {
      if (rectFits(area, c, ring, rm, phi, length, thick)) return phi;
    }
  }
  return null;
}

// Surely / at all, for one width (see the header).
export function fitOf(area, c, ring, a0, a1, width, line) {
  const rm = (ring[0] + ring[1]) / 2;
  const sure = fitAngle(
    area, c, ring, rm, a0, a1,
    width + 2 * FIT_MARGIN_PX, line + 2 * FIT_THICK_MARGIN_PX
  );
  if (sure !== null) return { sure: true, any: true, at: sure };
  const any = fitAngle(
    area, c, ring, rm, a0, a1,
    Math.max(0, width - 2 * FIT_MARGIN_PX), Math.max(0.01, line - 2 * FIT_THICK_MARGIN_PX)
  );
  return { sure: false, any: any !== null, at: any };
}

// The verdict on one wedge's shown text, from the fit of its whole summary and
// of its first 3 characters plus "…": "whole", "truncated", "hidden", or
// "open" (inside the margin).
export function labelRegime(whole, three) {
  if (whole.sure) return "whole";
  if (three && three.sure) return "truncated";
  if (!whole.any && !(three && three.any)) return "hidden";
  return "open";
}

// ---- Arc labels and the choice --------------------------------------------

// A summary's title: runs of whitespace collapsed to one space, trimmed.
export function titleOf(summary) {
  return String(summary).replace(/\s+/g, " ").trim();
}

// A shown string's count: the number of the title's graphemes in it,
// leaving out "…" and a trailing space (0 for neither the whole title nor
// a prefix of it plus "…").
export function shownCount(summary, text) {
  const f = shownForm(summary, text);
  return f.kind === "other" ? 0 : f.chars;
}

// The shown count of the best text in one orientation, read with `fits` (a
// string => { sure, any }): { sure, any }. The whole title when it fits, else
// the longest prefix of at least 3 graphemes (a trailing space not counted)
// whose text plus "…" fits, else 0. A longer prefix is never narrower, so the
// longest is found by bisection.
export function bestCounts(summary, fits) {
  const title = titleOf(summary);
  const g = graphemes(title);
  if (g.length === 0) return { sure: 0, any: 0 };
  const memo = new Map();
  const fit = (text) => {
    if (!memo.has(text)) memo.set(text, fits(text));
    return memo.get(text);
  };
  const whole = fit(title);
  const countOf = (k) => graphemes(g.slice(0, k).join("").trimEnd()).length;
  const best = (key) => {
    if (whole[key]) return g.length;
    let [ok, fail] = [LABEL_MIN_PREFIX - 1, g.length];
    while (fail - ok > 1) {
      const k = (ok + fail) >> 1;
      if (fit(prefixText(title, k))[key]) ok = k;
      else fail = k;
    }
    if (ok < LABEL_MIN_PREFIX) return 0;
    const n = countOf(ok);
    return n >= LABEL_MIN_PREFIX ? n : 0;
  };
  return { sure: best("sure"), any: best("any") };
}

// The choice from each orientation's best counts: "arc" when the arc surely
// shows more than the radial can, "radial" when the arc can show no more than
// the radial surely does (a tie is radial), "hidden" when neither can show
// anything, else "open".
export function chooseOrientation(radial, arc) {
  if (radial.any === 0 && arc.any === 0) return "hidden";
  if (arc.sure > radial.any) return "arc";
  if (radial.sure > 0 && arc.any <= radial.sure) return "radial";
  return "open";
}

// The regime of one orientation's best counts for a title of `n`
// graphemes: "whole", "truncated", "hidden" or "open".
export function countRegime(counts, n) {
  if (n > 0 && counts.sure === n) return "whole";
  if (counts.sure >= LABEL_MIN_PREFIX && counts.any < n) return "truncated";
  if (counts.any === 0) return "hidden";
  return "open";
}

function angleAbout(c, [x, y]) {
  return ((Math.atan2(x - c[0], -(y - c[1])) * 180) / Math.PI + 360) % 360;
}

// The runs of angles (each [from, to], degrees, within [a0, a1]) over which a
// band `thick` thick about the ring's middle radius lies in `area` (x, y) =>
// bool and in `ring` [inner, outer], sampled every FIT_SAMPLE_PX along its
// outer edge and across it.
export function arcRuns(area, c, ring, a0, a1, thick, radius = null) {
  const rm = radius === null ? (ring[0] + ring[1]) / 2 : radius;
  const ri = rm - thick / 2;
  const ro = rm + thick / 2;
  if (!(thick > 0) || ri < ring[0] - 1e-6 || ro > ring[1] + 1e-6) return [];
  const stepDeg = (FIT_SAMPLE_PX / ro) * (180 / Math.PI);
  const angles = steps(a0, a1, stepDeg);
  const radii = steps(ri, ro, FIT_SAMPLE_PX);
  const runs = [];
  let start = null;
  let prev = null;
  for (const phi of angles) {
    const free = radii.every((r) => {
      const [x, y] = polarPoint(c, r, phi);
      return area(x, y);
    });
    if (free && start === null) start = phi;
    if (!free && start !== null) {
      runs.push([start, prev]);
      start = null;
    }
    prev = phi;
  }
  if (start !== null) runs.push([start, prev]);
  return runs;
}

// Whether an arc line `width` long (laid-out width) fits in a wedge (see
// the header, "arc fit"): a function of the width giving { sure, any, at },
// `at` the middle of a run it fits in.
export function arcFitter(area, c, ring, a0, a1, line) {
  const rm = (ring[0] + ring[1]) / 2;
  const sureRuns = arcRuns(area, c, ring, a0, a1, line + 2 * FIT_THICK_MARGIN_PX);
  const anyRuns = arcRuns(area, c, ring, a0, a1, Math.max(0.01, line - 2 * FIT_THICK_MARGIN_PX));
  const degrees = (w, r) => (w / r) * (180 / Math.PI);
  const holds = (runs, need) => {
    if (need > ARC_MAX_DEG + 1e-9) return null;
    const run = runs.find(([from, to]) => to - from >= need - 1e-9);
    return run ? (run[0] + run[1]) / 2 : null;
  };
  return (width) => {
    const sure = holds(sureRuns, degrees(width + 2 * FIT_MARGIN_PX, rm - line / 2));
    if (sure !== null) return { sure: true, any: true, at: sure };
    const any = holds(anyRuns, degrees(Math.max(0, width - 2 * FIT_MARGIN_PX), rm + line / 2));
    return { sure: false, any: any !== null, at: any };
  };
}

export function arcFitOf(area, c, ring, a0, a1, width, line) {
  return arcFitter(area, c, ring, a0, a1, line)(width);
}

// Whether the band from angle `from` to `to` (the way the text runs:
// `clockwise`), `thick` thick about radius `r`, lies in `area` and in
// `ring`, sampled every FIT_SAMPLE_PX; and its span (degrees).
export function arcBandFits(area, c, ring, from, to, clockwise, r, thick) {
  const span = clockwise ? (((to - from) % 360) + 360) % 360 : (((from - to) % 360) + 360) % 360;
  const a0 = clockwise ? from : from - span;
  const ri = r - thick / 2;
  const ro = r + thick / 2;
  let inside = ri >= ring[0] - 1e-6 && ro <= ring[1] + 1e-6;
  if (inside) {
    const stepDeg = (FIT_SAMPLE_PX / ro) * (180 / Math.PI);
    for (const phi of steps(a0, a0 + span, stepDeg)) {
      for (const rr of steps(ri, ro, FIT_SAMPLE_PX)) {
        const [x, y] = polarPoint(c, rr, phi);
        if (!area(x, y)) {
          inside = false;
          break;
        }
      }
      if (!inside) break;
    }
  }
  return { fits: inside && span <= ARC_MAX_DEG + 1e-9, span };
}

// The orientation of a glyph ({ center, start, end }) about the dial
// center `c`: "radial" when its direction of travel lies within 45 degrees
// of the radius through its center, "arc" otherwise; null when it has no
// direction.
export function glyphOrientation(glyph, c) {
  const ax = glyph.end[0] - glyph.start[0];
  const ay = glyph.end[1] - glyph.start[1];
  const rx = glyph.center[0] - c[0];
  const ry = glyph.center[1] - c[1];
  const a = Math.hypot(ax, ay);
  const r = Math.hypot(rx, ry);
  if (!(a > 0) || !(r > 0)) return null;
  return Math.abs((ax * rx + ay * ry) / (a * r)) >= RADIAL_SHARE ? "radial" : "arc";
}

// An arc line read from its glyphs (in reading order, each { center,
// start, end }) about the dial center `c`: its circle's radius and how far
// the farthest glyph center lies from it (spread); whether every glyph's
// tops point away from the center (topsOut: true, false toward it, null
// mixed) and whether every glyph runs clockwise (clockwise: true, false
// counter-clockwise, null mixed); its angle and its span (degrees).
export function arcReading(glyphs, c) {
  const radii = glyphs.map((g) => Math.hypot(g.center[0] - c[0], g.center[1] - c[1]));
  const lo = Math.min(...radii);
  const hi = Math.max(...radii);
  let out = true;
  let inward = true;
  let cw = true;
  let ccw = true;
  for (const g of glyphs) {
    const ax = g.end[0] - g.start[0];
    const ay = g.end[1] - g.start[1];
    const rx = g.center[0] - c[0];
    const ry = g.center[1] - c[1];
    // Tops point to the left of the direction of travel (y down).
    const up = ay * rx - ax * ry;
    if (!(up > 0)) out = false;
    if (!(up < 0)) inward = false;
    // The clockwise tangent at the glyph is (-ry, rx).
    const turn = -ax * ry + ay * rx;
    if (!(turn > 0)) cw = false;
    if (!(turn < 0)) ccw = false;
  }
  const first = angleAbout(c, glyphs[0].start);
  const last = angleAbout(c, glyphs[glyphs.length - 1].end);
  let span = null;
  let angle = null;
  if (cw) {
    span = (((last - first) % 360) + 360) % 360;
    angle = (first + span / 2) % 360;
  } else if (ccw) {
    span = (((first - last) % 360) + 360) % 360;
    angle = (((first - span / 2) % 360) + 360) % 360;
  }
  return {
    radius: (lo + hi) / 2,
    spread: (hi - lo) / 2,
    topsOut: out ? true : inward ? false : null,
    clockwise: cw ? true : ccw ? false : null,
    angle,
    span,
    from: first,
    to: last,
  };
}

// Whether an arc label at `angle` reads the right way: from 270 to below 90
// (through 0), tops away from the center and clockwise; from 90 to below 270,
// tops toward the center and counter-clockwise.
export function arcReadsAsRequired(angle, topsOut, clockwise) {
  if (angle === null || angle === undefined) return false;
  const a = ((angle % 360) + 360) % 360;
  const lower = a >= 90 - ARC_SIDE_TOLERANCE_DEG && a < 270 - ARC_SIDE_TOLERANCE_DEG;
  return lower ? topsOut === false && clockwise === false : topsOut === true && clockwise === true;
}

// ---- Labels of more than one line ---------

// The lines of a shown label (see the header, "lines"): `items` are its glyphs
// in reading order ({ ch, center, start, end }) with a { space: true } marker
// for each whitespace character between them. A glyph starts a new line when
// its key (an arc label: its center's distance from the dial center `c`; a
// radial label: its center's offset across the first glyph's direction) lies
// more than half the line box `line` from the mean key of the line so far.
// Each line: its glyphs, its text (its glyphs' characters, a single space
// where whitespace separates them) and its mean key.
export function groupLines(items, c, orientation, line) {
  const first = items.find((g) => !g.space);
  if (!first) return [];
  const dx = first.end[0] - first.start[0];
  const dy = first.end[1] - first.start[1];
  const len = Math.hypot(dx, dy) || 1;
  const d = [dx / len, dy / len];
  const keyOf = (g) =>
    orientation === "arc"
      ? Math.hypot(g.center[0] - c[0], g.center[1] - c[1])
      : -(g.center[0] - c[0]) * d[1] + (g.center[1] - c[1]) * d[0];
  const lines = [];
  let current = null;
  let space = false;
  for (const g of items) {
    if (g.space) {
      space = current !== null;
      continue;
    }
    const key = keyOf(g);
    if (current === null || Math.abs(key - current.key) > line / 2) {
      current = { glyphs: [], text: "", key, keys: [] };
      lines.push(current);
      space = false;
    }
    current.text += (space && current.text ? " " : "") + (g.ch || "");
    space = false;
    current.glyphs.push(g);
    current.keys.push(key);
    current.key = current.keys.reduce((a, b) => a + b, 0) / current.keys.length;
  }
  return lines.map(({ glyphs, text, key }) => ({ glyphs, text, key }));
}

// Whether `words` can be broken, in order, into exactly `caps.length`
// non-empty lines, line k (words joined by single spaces, measured with
// `widthOf`) no wider than caps[k].
export function fitsInLines(words, widthOf, caps) {
  const n = caps.length;
  const count = words.length;
  if (n === 0 || count < n) return false;
  let can = new Array(count + 1).fill(false);
  can[0] = true;
  for (let k = 0; k < n; k++) {
    const next = new Array(count + 1).fill(false);
    for (let i = 0; i < count; i++) {
      if (!can[i]) continue;
      for (let j = i + 1; j <= count; j++) {
        if (widthOf(words.slice(i, j).join(" ")) <= caps[k]) next[j] = true;
        else break;
      }
    }
    can = next;
  }
  return can[count];
}

// The offsets, across the radius at angle `phi` (along n = (cos phi, sin
// phi)), of the middles of `n` radial lines `pitch` apart about it, in
// reading order: the first on the side the glyph tops point to (-n below
// 180 degrees, where the text runs center to rim; +n from 180 on).
export function radialSlotOffsets(n, phi, pitch) {
  const a = ((phi % 360) + 360) % 360;
  const sign = a < 180 ? 1 : -1;
  return Array.from({ length: n }, (_, k) => sign * (k - (n - 1) / 2) * pitch);
}

// The radii of `n` concentric arc lines `pitch` apart about the ring's
// middle radius `rm`, in reading order: outermost first where the glyph
// tops point away from the center (`topsOut`), innermost first otherwise.
export function arcSlotRadii(n, rm, pitch, topsOut) {
  const sign = topsOut ? 1 : -1;
  return Array.from({ length: n }, (_, k) => rm + sign * ((n - 1) / 2 - k) * pitch);
}

// Whether two lines' visible text overlaps by more than
// LINE_OVERLAP_TOLERANCE_PX. Arc lines ({ r, lo, span }: the circle's radius,
// and the clockwise start and span in degrees of its text) overlap when their
// bands, `line` thick, share radii and their angle ranges share angles; radial
// lines ({ s0, s1, t0, t1 }: along and across the label's axis) when both
// ranges share more than the tolerance.
export function linesOverlap(a, b, line) {
  const tol = LINE_OVERLAP_TOLERANCE_PX;
  if ("r" in a) {
    if (Math.abs(a.r - b.r) >= line - tol) return false;
    const d = ((((b.lo - a.lo) % 360) + 540) % 360) - 180;
    return d < a.span - 1e-9 && -d < b.span - 1e-9;
  }
  const share = (x0, x1, y0, y1) => Math.min(x1, y1) - Math.max(x0, y0);
  return share(a.s0, a.s1, b.s0, b.s1) > tol && share(a.t0, a.t1, b.t0, b.t1) > tol;
}

// A memoized lookup of `area` (x, y) => bool on a grid of AREA_CELL_PX.
function memoArea(area) {
  const seen = new Map();
  return (x, y) => {
    const ix = Math.round(x / AREA_CELL_PX);
    const iy = Math.round(y / AREA_CELL_PX);
    const key = ix * 1048576 + iy;
    let hit = seen.get(key);
    if (hit === undefined) {
      hit = area(ix * AREA_CELL_PX, iy * AREA_CELL_PX);
      seen.set(key, hit);
    }
    return hit;
  };
}

// The multi-line fit of radial lines (see the header, "multi-line fit"): a
// function of a text and, optionally, the one line count to try, giving {
// sure, any }, true when the text breaks at its spaces into 2 to
// MULTI_MAX_LINES lines that each fit their slot at some angle in [a0, a1]
// (scanned every MULTI_STEP_DEG).
export function radialMultiFitter(area, c, ring, a0, a1, line, widthOf) {
  const rm = (ring[0] + ring[1]) / 2;
  const look = memoArea(area);
  const inside = (x, y) => {
    const r = Math.hypot(x - c[0], y - c[1]);
    return r >= ring[0] - 1e-6 && r <= ring[1] + 1e-6 && look(x, y);
  };
  const maxHalf = (ring[1] - ring[0]) / 2 + 1;
  // Half the longest rectangle about radius rm along the radius at `phi`,
  // across it from t0 to t1, lying inside; -1 when none does.
  const halfRoom = (phi, t0, t1) => {
    const a = (phi * Math.PI) / 180;
    const u = [Math.sin(a), -Math.cos(a)];
    const n = [Math.cos(a), Math.sin(a)];
    const ts = steps(t0, t1, FIT_SAMPLE_PX);
    const strip = (s) =>
      ts.every((t) => inside(c[0] + s * u[0] + t * n[0], c[1] + s * u[1] + t * n[1]));
    if (!strip(rm)) return -1;
    let h = 0;
    while (h + FIT_SAMPLE_PX <= maxHalf && strip(rm - h - FIT_SAMPLE_PX) && strip(rm + h + FIT_SAMPLE_PX)) {
      h += FIT_SAMPLE_PX;
    }
    // Refine the last step by bisection.
    let [ok, fail] = [h, h + FIT_SAMPLE_PX];
    for (let k = 0; k < 5; k++) {
      const mid = (ok + fail) / 2;
      if (mid <= maxHalf && strip(rm - mid) && strip(rm + mid)) ok = mid;
      else fail = mid;
    }
    return ok;
  };
  const cache = new Map();
  const capacities = (n, kind) => {
    const key = `${kind}:${n}`;
    if (cache.has(key)) return cache.get(key);
    const thick = kind === "sure" ? line + 2 * MULTI_THICK_MARGIN_PX : Math.max(0.01, line - 2 * MULTI_THICK_MARGIN_PX);
    const seen = new Set();
    const out = [];
    for (const phi of steps(a0, a1, MULTI_STEP_DEG)) {
      const offsets = radialSlotOffsets(n, phi, thick);
      const halves = offsets.map((t) => halfRoom(phi, t - thick / 2, t + thick / 2));
      if (halves.some((h) => h < 0)) continue;
      // A line off the radius reaches further from the center at its far
      // corners than along it, so centering its distances on the middle radius
      // moves it inward by `shift`; a sure room gives that up at both ends.
      const shift = (t, h) => {
        const ts = [t - thick / 2, t + thick / 2].map(Math.abs);
        const outer = Math.max(...ts);
        const inner = t - thick / 2 <= 0 && t + thick / 2 >= 0 ? 0 : Math.min(...ts);
        return (Math.hypot(rm + h, outer) - (rm + h) + Math.hypot(rm - h, inner) - (rm - h)) / 2;
      };
      const caps = halves.map((h, k) =>
        kind === "sure" ? 2 * (h - shift(offsets[k], h)) - 2 * MULTI_MARGIN_PX : 2 * h + 2 * MULTI_MARGIN_PX
      );
      const sig = caps.map((x) => x.toFixed(1)).join(",");
      if (!seen.has(sig)) {
        seen.add(sig);
        out.push(caps);
      }
    }
    cache.set(key, out);
    return out;
  };
  return multiFit(capacities, widthOf);
}

// The arrangements of `n` arc lines worth trying, as capacities in reading
// order: the outermost circle `sep` outside the ring's middle radius `rm` and
// the innermost `sep` inside it, each line between them `thick` inside the
// line before plus a shift, MULTI_SPREAD_STEP_PX / 2 at a time (the card's
// ARC_LATTICE_PX), that never shrinks from line to line (so no two lines
// overlap); `capAt(r)` is a line's capacity on the circle of radius r, null
// where its band has no room. For every such arrangement one with at least as
// much capacity on every line is kept: a line further in only when it holds
// more than at every shift between it and the line before's, and a start of an
// arrangement only when no other with its last line no further in holds as
// much on every line.
export function arcArrangementCaps(n, rm, sep, thick, capAt, topsOut) {
  const step = MULTI_SPREAD_STEP_PX / 2;
  const top = rm + sep;
  const steps = Math.round((2 * sep - (n - 1) * thick) / step);
  const radius = (j, i) => top - j * thick - i * step;
  const [outer, inner] = [capAt(top), capAt(rm - sep)];
  if (outer === null || inner === null) return [];
  const holds = (b, a) => b.every((x, k) => x >= a[k]);
  const keep = (items, asGood) =>
    items.filter((a, k) => !items.some((b, m) => m !== k && asGood(b, a) && (m < k || !asGood(a, b))));
  let starts = [{ shift: 0, caps: [outer] }];
  for (let j = 1; j < n - 1; j++) {
    const next = [];
    for (const { shift, caps } of starts) {
      let most = -Infinity;
      for (let i = shift; i <= steps; i++) {
        const cap = capAt(radius(j, i));
        if (cap !== null && cap > most) {
          most = cap;
          next.push({ shift: i, caps: [...caps, cap] });
        }
      }
    }
    starts = keep(next, (b, a) => b.shift <= a.shift && holds(b.caps, a.caps));
  }
  return keep(
    starts.map(({ caps }) => [...caps, inner]),
    holds
  ).map((caps) => (topsOut ? caps : [...caps].reverse()));
}

// The multi-line fit of arc lines (see the header, "multi-line fit"): as
// radialMultiFitter, each line on its own circle (arcArrangementCaps, tops
// away from the center when `topsOut`: the outermost and innermost circles
// about the ring's middle radius a line box apart or further,
// MULTI_SPREAD_STEP_PX at a time, and the circles between them anywhere a line
// box or more apart), along the longest run of angles in [a0, a1] where its
// band lies in the area and the ring, at most ARC_MAX_DEG.
export function arcMultiFitter(area, c, ring, a0, a1, line, widthOf, topsOut) {
  const rm = (ring[0] + ring[1]) / 2;
  const look = memoArea(area);
  // The longest run (degrees, at most ARC_MAX_DEG) of a band `thick` thick
  // about the circle of radius `r`, found once.
  const spans = new Map();
  const spanAt = (r, thick) => {
    const key = `${r} ${thick}`;
    if (!spans.has(key)) {
      const runs = arcRuns(look, c, ring, a0, a1, thick, r);
      spans.set(key, Math.min(ARC_MAX_DEG, Math.max(0, ...runs.map(([from, to]) => to - from))));
    }
    return spans.get(key);
  };
  const cache = new Map();
  const capacities = (n, kind) => {
    const key = `${kind}:${n}`;
    if (cache.has(key)) return cache.get(key);
    const thick = kind === "sure" ? line + 2 * MULTI_THICK_MARGIN_PX : Math.max(0.01, line - 2 * MULTI_THICK_MARGIN_PX);
    const capAt = (r) => {
      const deg = spanAt(r, thick);
      if (!(deg > 0)) return null;
      const rad = (deg * Math.PI) / 180;
      return kind === "sure" ? rad * (r - line / 2) - 2 * MULTI_MARGIN_PX : rad * (r + line / 2) + 2 * MULTI_MARGIN_PX;
    };
    const seen = new Set();
    const out = [];
    // The outermost and innermost lines a line box apart, then
    // MULTI_SPREAD_STEP_PX further apart at a time while their bands stay
    // in the ring.
    const half = (ring[1] - ring[0]) / 2;
    for (let k = 0; ; k++) {
      const sep = ((n - 1) * thick) / 2 + (k * MULTI_SPREAD_STEP_PX) / 2;
      if (sep + thick / 2 > half + 1e-6) break;
      for (const caps of arcArrangementCaps(n, rm, sep, thick, capAt, topsOut)) {
        const sig = caps.join(",");
        if (!seen.has(sig)) {
          seen.add(sig);
          out.push(caps);
        }
      }
    }
    cache.set(key, out);
    return out;
  };
  return multiFit(capacities, widthOf);
}

function multiFit(capacities, widthOf) {
  return (text, only = null) => {
    const words = String(text).split(" ").filter((w) => w !== "");
    const result = { sure: false, any: false };
    for (const kind of ["sure", "any"]) {
      for (let n = 2; n <= Math.min(MULTI_MAX_LINES, words.length); n++) {
        if (only !== null && n !== only) continue;
        if (capacities(n, kind).some((caps) => fitsInLines(words, widthOf, caps))) {
          result[kind] = true;
          break;
        }
      }
    }
    if (result.sure) result.any = true;
    return result;
  };
}

// ---- Reading the page -----------------------------------------------------

// The elements under a label element that carry their own text.
function textCarriers(labelEl) {
  return [labelEl, ...labelEl.querySelectorAll("*")].filter((el) => {
    if (!displayed(el)) return false;
    const tag = el.tagName.toLowerCase();
    if (tag === "title" || tag === "style") return false;
    return [...el.childNodes].some(
      (n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim() !== ""
    );
  });
}

// The direction (screen, unit vector) the text of `el` runs.
function runDirection(el) {
  const html = [];
  let node = el;
  while (node && !(node instanceof SVGGraphicsElement)) {
    html.push(node);
    node = node.parentElement;
  }
  if (!node) return null;
  const ctm = node.getScreenCTM();
  if (!ctm) return null;
  let m = new DOMMatrix([ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f]);
  for (const h of html.reverse()) {
    const t = getComputedStyle(h).transform;
    if (t && t !== "none") m = m.multiply(new DOMMatrix(t));
  }
  const cs = getComputedStyle(el);
  let v = [1, 0];
  if (["vertical-rl", "vertical-lr", "sideways-rl"].includes(cs.writingMode)) v = [0, 1];
  else if (cs.writingMode === "sideways-lr") v = [0, -1];
  if (cs.direction === "rtl") v = [-v[0], -v[1]];
  const dx = m.a * v[0] + m.c * v[1];
  const dy = m.b * v[0] + m.d * v[1];
  const len = Math.hypot(dx, dy);
  return len > 0 ? [dx / len, dy / len] : null;
}

const FONT_PROPS = [
  "font-family",
  "font-size",
  "font-weight",
  "font-style",
  "font-stretch",
  "font-variant",
  "font-kerning",
  "font-feature-settings",
  "letter-spacing",
  "word-spacing",
  "text-transform",
];

// The label font (a text carrier's computed font and line box), kept for
// fixtures whose labels are all hidden.
let labelFont = null;

function fontOf(el) {
  const cs = getComputedStyle(el);
  const line = parseFloat(cs.lineHeight);
  return {
    css: FONT_PROPS.map((p) => `${p}: ${cs.getPropertyValue(p)};`).join(" "),
    line: Number.isFinite(line) && line > 0 ? line : LABEL_LINE_PX,
  };
}

// Widths of strings in the label font (laid out as the page lays text
// out), and how far a string's first painted pixel lies past its start
// when drawn by the same rasterizer as the isolated renders (`leadOf`).
// The rasterizer draws "…" from a fallback font wider than the page's, so
// the visible text is placed from its first glyph's ink and its width as
// the page lays it out, never from the ink of its last glyph.
function widthMeter(font) {
  const span = document.createElement("span");
  span.setAttribute(
    "style",
    `position: absolute; left: -10000px; top: 0; white-space: pre; ${font.css}`
  );
  document.body.appendChild(span);
  const cache = new Map();
  const widthOf = (text) => {
    if (!cache.has(text)) {
      span.textContent = text;
      cache.set(text, span.getBoundingClientRect().width);
    }
    return cache.get(text);
  };
  const leads = new Map();
  const leadOf = async (text) => {
    if (!leads.has(text)) {
      const size = Math.ceil(widthOf(text) + 40);
      const box = document.createElement("div");
      box.setAttribute("style", `width: ${size}px; height: ${size}px; position: relative;`);
      const t = document.createElement("span");
      t.setAttribute(
        "style",
        `position: absolute; left: 10px; top: 10px; white-space: pre; color: white; ${font.css}`
      );
      t.textContent = text;
      box.append(t);
      const data = await rasterizeMarkup(new XMLSerializer().serializeToString(box), size);
      let peak = 0;
      for (let p = 3; p < data.length; p += 4) peak = Math.max(peak, data[p]);
      let first = Infinity;
      for (let p = 0; p < data.length / 4; p++) {
        if (data[p * 4 + 3] > Math.max(ALPHA_FLOOR, peak / 2)) first = Math.min(first, p % size);
      }
      leads.set(text, Number.isFinite(first) ? first + 0.5 - 10 : 0);
    }
    return leads.get(text);
  };
  return { widthOf, leadOf, remove: () => span.remove() };
}

// SVG geometry painting a wedge: its shapes other than labels and
// continuation markers, and other than paths that only carry text (inside
// <defs>, or the target of a <textPath>).
function paintedGeometry(wedgeEl) {
  const labels = new Set(labelElements(wedgeEl));
  const root = wedgeEl.getRootNode();
  const tracks = new Set();
  for (const tp of root.querySelectorAll ? root.querySelectorAll("textPath") : []) {
    const ref = tp.getAttribute("href") || tp.getAttribute("xlink:href") || "";
    if (ref.startsWith("#")) {
      const target = root.getElementById ? root.getElementById(ref.slice(1)) : root.querySelector(`[id="${CSS.escape(ref.slice(1))}"]`);
      if (target) tracks.add(target);
    }
  }
  return [wedgeEl, ...wedgeEl.querySelectorAll("*")].filter((el) => {
    if (!(el instanceof SVGGeometryElement) || tracks.has(el)) return false;
    for (let n = el; n && n !== wedgeEl.parentElement; n = n.parentElement) {
      if (labels.has(n) || (n.classList && n.classList.contains("continues"))) return false;
      if (n.tagName && n.tagName.toLowerCase() === "defs") return false;
    }
    return true;
  });
}

function insideAny(shapes, x, y) {
  for (const { el, inv } of shapes) {
    const p = new DOMPoint(x, y).matrixTransform(inv);
    if (el.isPointInFill(new DOMPoint(p.x, p.y))) return true;
  }
  return false;
}

function shapesOf(els) {
  return els
    .map((el) => {
      const m = el.getScreenCTM();
      return m ? { el, inv: m.inverse() } : null;
    })
    .filter(Boolean);
}

// The radii [min, max] of the outlines of `els` about screen point `c`.
function outlineRadii(els, c) {
  let lo = Infinity;
  let hi = -Infinity;
  for (const el of els) {
    const m = el.getScreenCTM();
    if (!m || !el.getTotalLength) continue;
    const total = el.getTotalLength();
    const n = Math.max(8, Math.ceil(total / 0.25));
    for (let k = 0; k <= n; k++) {
      const p = el.getPointAtLength((total * k) / n);
      const q = new DOMPoint(p.x, p.y).matrixTransform(m);
      const r = Math.hypot(q.x - c[0], q.y - c[1]);
      lo = Math.min(lo, r);
      hi = Math.max(hi, r);
    }
  }
  return [lo, hi];
}

// The glyphs of a shown label's elements (see the header, "glyphs"), in
// document order.
function labelGlyphs(labelEls) {
  const out = [];
  for (const labelEl of labelEls) {
    const nodes = [labelEl, ...labelEl.querySelectorAll("*")];
    for (const node of nodes) {
      if (!displayed(node)) continue;
      const tag = node.tagName.toLowerCase();
      if (tag === "title" || tag === "style") continue;
      if (node instanceof SVGElement) {
        // The root <text> of SVG text (not a <tspan> or <textPath> in it).
        if (node instanceof SVGTextElement) svgGlyphs(node, out);
        continue;
      }
      for (const child of node.childNodes) {
        if (child.nodeType === Node.TEXT_NODE && child.textContent.trim() !== "") {
          htmlGlyphs(child, node, out);
        }
      }
    }
  }
  return out;
}

function svgGlyphs(text, out) {
  const m = text.getScreenCTM();
  if (!m) return;
  const at = (x, y) => {
    const q = new DOMPoint(x, y).matrixTransform(m);
    return [q.x, q.y];
  };
  const chars = text.getNumberOfChars();
  const raw = text.textContent;
  // The addressable characters, as the text's own string or with its
  // whitespace collapsed (and trimmed) the way SVG lays it out.
  const source = [raw, raw.replace(/\s+/g, " "), raw.replace(/\s+/g, " ").trim()].find(
    (t) => t.length === chars
  );
  const glyphAt = (i, ch) => {
    let s;
    let e;
    let box;
    try {
      s = text.getStartPositionOfChar(i);
      e = text.getEndPositionOfChar(i);
      box = text.getExtentOfChar(i);
    } catch {
      return null;
    }
    if (Math.hypot(e.x - s.x, e.y - s.y) < 0.01) return null;
    const corners = [
      at(box.x, box.y),
      at(box.x + box.width, box.y),
      at(box.x, box.y + box.height),
      at(box.x + box.width, box.y + box.height),
    ];
    return {
      ch,
      exact: true,
      center: [0, 1].map((k) => corners.reduce((acc, p) => acc + p[k], 0) / 4),
      start: at(s.x, s.y),
      end: at(e.x, e.y),
    };
  };
  if (source !== undefined) {
    // One glyph per grapheme, read at its first UTF-16 unit; whitespace as a
    // space marker.
    const seg = new Intl.Segmenter("en", { granularity: "grapheme" });
    for (const { index, segment } of seg.segment(source)) {
      if (segment.trim() === "") {
        out.push({ space: true });
        continue;
      }
      const g = glyphAt(index, segment);
      if (g) out.push(g);
    }
    return;
  }
  let previous = null;
  for (let i = 0; i < chars; i++) {
    const g = glyphAt(i, null);
    if (!g) continue;
    const key = `${g.start} ${g.end}`;
    if (key === previous) continue;
    previous = key;
    out.push(g);
  }
}

function htmlGlyphs(node, el, out) {
  const dir = runDirection(el);
  if (!dir) return;
  const seg = new Intl.Segmenter("en", { granularity: "grapheme" });
  for (const { index, segment } of seg.segment(node.textContent)) {
    if (segment.trim() === "") {
      out.push({ space: true });
      continue;
    }
    const range = document.createRange();
    range.setStart(node, index);
    range.setEnd(node, index + segment.length);
    const rect = range.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) continue;
    const center = [rect.left + rect.width / 2, rect.top + rect.height / 2];
    out.push({
      ch: segment,
      center,
      start: [center[0] - dir[0] / 2, center[1] - dir[1] / 2],
      end: [center[0] + dir[0] / 2, center[1] + dir[1] / 2],
    });
  }
}

// The string a shown label shows: per label element, its HTML carriers'
// own text (a box clipped with text-overflow: ellipsis showing the longest
// prefix that fits plus "…"), or its SVG text whole; joined by spaces.
function shownLabelText(labelEls, meter) {
  const parts = [];
  for (const el of labelEls) {
    const carriers = textCarriers(el);
    const html = carriers.filter((c) => !(c instanceof SVGElement));
    if (html.length === 0) {
      const own = shownText(el);
      if (own) parts.push(own);
      continue;
    }
    for (const c of html) {
      const own = [...c.childNodes]
        .filter((n) => n.nodeType === Node.TEXT_NODE)
        .map((n) => n.textContent)
        .join("")
        .replace(/\s+/g, " ")
        .trim();
      const cs = getComputedStyle(c);
      const clips = cs.overflowX !== "visible" && c.clientWidth > 0 && c.scrollWidth > c.clientWidth + 1;
      if (!clips) parts.push(own);
      else if (cs.textOverflow !== "ellipsis") parts.push(`${own} [clipped]`);
      else parts.push(meter ? ellipsisShown(own, c.clientWidth, meter.widthOf) : own);
    }
  }
  return parts.filter(Boolean).join(" ");
}

// Whether an HTML text carrier clips its text (its box narrower than its
// content, with overflow hidden).
function clipsText(el) {
  if (el instanceof SVGElement) return false;
  const cs = getComputedStyle(el);
  return cs.overflowX !== "visible" && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
}

function tops(a) {
  return `tops ${a.topsOut === null ? "mixed" : a.topsOut ? "out" : "in"}, ${a.clockwise === null ? "mixed" : a.clockwise ? "clockwise" : "counter-clockwise"}`;
}

// Whether the rectangle s0..s1 along unit axis `d` and t0..t1 across it
// (along `nv`), both about the dial center `c`, lies in `area` and in
// `ring`, sampled every FIT_SAMPLE_PX.
function rectInArea(area, c, ring, d, nv, s0, s1, t0, t1) {
  if (!(s1 > s0) || !(t1 > t0)) return false;
  for (const s of steps(s0, s1, FIT_SAMPLE_PX)) {
    for (const t of steps(t0, t1, FIT_SAMPLE_PX)) {
      const x = c[0] + s * d[0] + t * nv[0];
      const y = c[1] + s * d[1] + t * nv[1];
      const r = Math.hypot(x - c[0], y - c[1]);
      if (r < ring[0] - 1e-6 || r > ring[1] + 1e-6 || !area(x, y)) return false;
    }
  }
  return true;
}

// The checks of a shown label of more than one line (see the header, "lines");
// its shown text, form and counts are judged by the caller.
function checkLines({ l, name, lines, orientation, text, form, cScreen, ring, rm, area, font, meter, fitters, outcome }) {
  const line = font ? font.line : LABEL_LINE_PX;
  const n = lines.length;
  const texts = lines.map((x) => x.text);
  // Every break falls at a space in the title, so the lines joined by single
  // spaces are the title or a prefix of it plus "…".
  l.check(
    "lines",
    form.kind !== "other" && texts.slice(0, -1).every((t) => !t.includes(ELLIPSIS)),
    `label of ${name}: lines ${JSON.stringify(texts)} do not break at the title's spaces`
  );
  // No more lines than its shown text needs.
  const fit = fitters[orientation];
  if (fit && form.kind !== "other") {
    let fewer = fit.one(text).sure ? 1 : 0;
    for (let m = 2; m < n && !fewer; m++) if (fit.many(text, m).sure) fewer = m;
    l.check("lines", fewer === 0, `label of ${name} takes ${n} lines although ${JSON.stringify(text)} fits ${orientation} on ${fewer}`);
  }

  if (orientation === "arc") {
    const readings = lines.map((x) => arcReading(x.glyphs, cScreen));
    if (readings.some((a) => a.clockwise === null)) {
      l.check("shown_text", false, `arc label of ${name}: a line's glyphs run both ways`);
      return;
    }
    // Each line's clockwise start and span, and the block's angle: the
    // middle of the angles all its lines cover.
    const spans = readings.map((a) => ({ lo: a.clockwise ? a.from : a.to, span: a.span }));
    const lo0 = spans[0].lo;
    const rel = spans.map((s) => ((((s.lo - lo0) % 360) + 540) % 360) - 180);
    const from = Math.min(...rel);
    const to = Math.max(...rel.map((d, i) => d + spans[i].span));
    const angle = (((lo0 + (from + to) / 2) % 360) + 360) % 360;
    outcome.angle = Number(angle.toFixed(2));
    for (const [i, a] of readings.entries()) {
      const which = `line ${i + 1} of the arc label of ${name}`;
      l.check("arc_reading", a.spread <= ARC_RADIUS_TOLERANCE_PX, `${which}: glyph centers ${(2 * a.spread).toFixed(2)} px apart in radius (circle ${a.radius.toFixed(2)})`);
      l.check("arc_reading", arcReadsAsRequired(angle, a.topsOut, a.clockwise), `${which} (label at ${angle.toFixed(2)} deg): ${tops(a)}`);
      const band = arcBandFits(
        area, cScreen, ring, a.from, a.to, a.clockwise, a.radius,
        Math.max(0.01, line - 2 * FIT_THICK_MARGIN_PX)
      );
      l.check("shown_text", band.fits, `${which}: its visible text (${band.span.toFixed(2)} deg at radius ${a.radius.toFixed(2)}) does not fit its wedge`);
    }
    const bands = readings.map((a, i) => ({ r: a.radius, lo: spans[i].lo, span: spans[i].span }));
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        l.check("lines", !linesOverlap(bands[i], bands[j], line), `arc label of ${name}: lines ${i + 1} and ${j + 1} overlap (radii ${bands[i].r.toFixed(2)} and ${bands[j].r.toFixed(2)}, line box ${line})`);
      }
    }
    const out = readings[0].topsOut;
    const radii = readings.map((a) => a.radius);
    const ordered = radii.every((r, i) => i === 0 || (out ? radii[i - 1] > r : radii[i - 1] < r));
    l.check("lines", out !== null && ordered, `arc label of ${name}: lines at radii ${JSON.stringify(radii.map((r) => Number(r.toFixed(2))))} do not run from the tops' side (${out ? "outermost" : "innermost"} first)`);
    const lo = Math.min(...radii) - line / 2;
    const hi = Math.max(...radii) + line / 2;
    outcome.center_offset = Number(((lo + hi) / 2 - rm).toFixed(2));
    l.check("centered", Math.abs((lo + hi) / 2 - rm) <= CENTER_TOLERANCE_PX, `arc label of ${name}: its lines cover ${lo.toFixed(2)}-${hi.toFixed(2)} px from the center, midpoint ${((lo + hi) / 2).toFixed(2)}, ring middle ${rm.toFixed(2)}`);
    return;
  }

  // Radial lines, read in the frame of the first glyph's direction `d`
  // (along) and `nv` (across, so the glyph tops point to -nv).
  if (!meter) {
    l.check("centered", false, `inconclusive: label of ${name}: no label font to measure its lines`);
    return;
  }
  const g0 = lines[0].glyphs[0];
  const len = Math.hypot(g0.end[0] - g0.start[0], g0.end[1] - g0.start[1]);
  const d = [(g0.end[0] - g0.start[0]) / len, (g0.end[1] - g0.start[1]) / len];
  const nv = [-d[1], d[0]];
  const S = (p) => (p[0] - cScreen[0]) * d[0] + (p[1] - cScreen[1]) * d[1];
  const T = (p) => (p[0] - cScreen[0]) * nv[0] + (p[1] - cScreen[1]) * nv[1];
  // Each line's visible text: from its first glyph's start (an SVG glyph's
  // own start; an HTML glyph's box center less half its width) along its
  // laid-out width, its line box about its glyphs' mean offset.
  const rects = lines.map((x) => {
    const g = x.glyphs[0];
    const s0 = g.exact ? S(g.start) : S(g.center) - meter.widthOf(g.ch || "") / 2;
    const tc = x.glyphs.reduce((acc, h) => acc + T(h.center), 0) / x.glyphs.length;
    return { s0, s1: s0 + meter.widthOf(x.text), t0: tc - line / 2, t1: tc + line / 2 };
  });
  const sMid = (Math.min(...rects.map((r) => r.s0)) + Math.max(...rects.map((r) => r.s1))) / 2;
  const tMid = (Math.min(...rects.map((r) => r.t0)) + Math.max(...rects.map((r) => r.t1))) / 2;
  const block = [cScreen[0] + sMid * d[0] + tMid * nv[0], cScreen[1] + sMid * d[1] + tMid * nv[1]];
  for (const [i, x] of lines.entries()) {
    const g = x.glyphs[0];
    const gl = Math.hypot(g.end[0] - g.start[0], g.end[1] - g.start[1]);
    const dir = [(g.end[0] - g.start[0]) / gl, (g.end[1] - g.start[1]) / gl];
    const a = axisVerdict(dir, block, cScreen);
    if (i === 0) outcome.angle = Number(a.angle.toFixed(2));
    const which = `line ${i + 1} of the radial label of ${name}`;
    l.check("radial_reading", a.deviation <= AXIS_TOLERANCE_DEG, `${which} runs ${a.deviation.toFixed(2)} deg off the radius through the label's angle (${a.angle.toFixed(2)} deg)`);
    l.check("radial_reading", readsAsRequired(a.angle, a.outward), `${which} at ${a.angle.toFixed(2)} deg reads ${a.outward ? "center to rim" : "rim to center"}`);
    const r = rects[i];
    l.check(
      "shown_text",
      rectInArea(area, cScreen, ring, d, nv, r.s0 + FIT_MARGIN_PX, r.s1 - FIT_MARGIN_PX, r.t0 + FIT_THICK_MARGIN_PX, r.t1 - FIT_THICK_MARGIN_PX),
      `${which}: its visible text ${JSON.stringify(x.text)} does not fit its wedge`
    );
  }
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      l.check("lines", !linesOverlap(rects[i], rects[j], line), `radial label of ${name}: lines ${i + 1} and ${j + 1} overlap`);
    }
  }
  const offsets = rects.map((r) => (r.t0 + r.t1) / 2);
  l.check(
    "lines",
    offsets.every((t, i) => i === 0 || offsets[i - 1] < t),
    `radial label of ${name}: lines at offsets ${JSON.stringify(offsets.map((t) => Number(t.toFixed(2))))} do not run from the tops' side`
  );
  // The range of distances the lines' visible text covers.
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const near = Math.min(...rects.map((r) => Math.hypot(clamp(0, r.s0, r.s1), clamp(0, r.t0, r.t1))));
  const far = Math.max(...rects.flatMap((r) => [[r.s0, r.t0], [r.s0, r.t1], [r.s1, r.t0], [r.s1, r.t1]].map(([s, t]) => Math.hypot(s, t))));
  outcome.center_offset = Number(((near + far) / 2 - rm).toFixed(2));
  l.check("centered", Math.abs((near + far) / 2 - rm) <= CENTER_TOLERANCE_PX, `radial label of ${name}: its lines cover ${near.toFixed(2)}-${far.toFixed(2)} px from the center, midpoint ${((near + far) / 2).toFixed(2)}, ring middle ${rm.toFixed(2)}`);
}

async function measureLabels(scene, fixture, l, measured, outcomes) {
  const { shown, marks } = measured;
  const rect = scene.mounted.dial.getBoundingClientRect();
  const cScreen = [rect.left + scene.size / 2, rect.top + scene.size / 2];
  const cDial = [scene.size / 2, scene.size / 2];
  const expectLabels = fixture.expect.labels || {};
  const expectOrientations = fixture.expect.orientations || {};
  const length = scene.grid.pixels.length;
  const onTop = union([...marks.map((m) => m.mask), wedgeIconMask(scene, fixture)], length);
  measured.hiddenLabels = [];

  // Rings, from the outlines of their wedges and bars.
  const ringRadii = new Map();
  for (const w of shown) {
    const ring = w.event.ring;
    if (ring === null || ring === undefined) continue;
    if (!ringRadii.has(ring)) ringRadii.set(ring, []);
    ringRadii.get(ring).push(...paintedGeometry(w.el));
  }
  for (const [ring, els] of ringRadii) ringRadii.set(ring, outlineRadii(els, cScreen));

  const exclusionEls = [
    ...marks.flatMap((m) => [m.el, ...m.el.querySelectorAll("*")]).filter((e) => e instanceof SVGGeometryElement),
    ...shown.filter((w) => w.event.zero_duration).flatMap((w) => paintedGeometry(w.el)),
  ];

  // The label font, from this card's first shown label, else an earlier
  // card's.
  for (const w of shown) {
    const carriers = labelElements(w.el).flatMap(textCarriers);
    if (carriers.length) {
      labelFont = fontOf(carriers[0]);
      break;
    }
  }
  // A shown label is measured in its own font, which follows its wedge's
  // state (an in-progress label is bold); a hidden one in the first
  // label's.
  const meters = new Map();
  const meterOf = (font) => {
    if (!meters.has(font.css)) meters.set(font.css, widthMeter(font));
    return meters.get(font.css);
  };
  try {
    for (const w of shown) {
      if (w.event.zero_duration) continue;
      // The raw summary is the tooltip; the trimmed one names the wedge.
      const summary = w.event.summary;
      const name = JSON.stringify(summary);
      const title = titleOf(summary);
      const n = graphemes(title).length;
      const els = labelElements(w.el);
      const carriers = els.flatMap(textCarriers);
      const isShown = carriers.length > 0;
      const font = isShown ? fontOf(carriers[0]) : labelFont;
      const meter = font ? meterOf(font) : null;
      const ring = ringRadii.get(w.event.ring);
      if (!ring || !Number.isFinite(ring[0])) {
        l.check("shown_text", false, `inconclusive: no ring outline for ${name}`);
        continue;
      }
      const rm = (ring[0] + ring[1]) / 2;
      const painted = shapesOf(paintedGeometry(w.el));
      if (painted.length === 0) {
        l.check("shown_text", false, `inconclusive: ${name} paints no SVG geometry`);
        continue;
      }
      const exclusions = shapesOf([
        ...exclusionEls,
        ...w.markers.flatMap((m) => [m, ...m.querySelectorAll("*")]).filter((e) => e instanceof SVGGeometryElement),
      ]);
      // Fit is judged in screen pixels.
      const area = (x, y) =>
        insideAny(painted, x, y) &&
        !insideAny(exclusions, x, y) &&
        !inWedgeIcon(scene.size, fixture, [x - cScreen[0], y - cScreen[1]]);
      const [a0, a1] = w.span;
      const scan = [a0 - 0.5, (a1 > a0 ? a1 : a0) + 0.5];

      let radial = null;
      let arc = null;
      let choice = null;
      let regime = null;
      let radialFit = null;
      // Per orientation: the fit of one line, the fit of 2 or more lines
      // (optionally exactly `only` of them), and either.
      const fitters = {};
      let bestLines = null;
      if (meter) {
        radialFit = (text) => fitOf(area, cScreen, ring, scan[0], scan[1], meter.widthOf(text), font.line);
        const arcWidth = arcFitter(area, cScreen, ring, scan[0], scan[1], font.line);
        const mid = (((a0 + (a1 > a0 ? a1 : a0)) / 2) % 360 + 360) % 360;
        const topsOut = mid < 90 || mid >= 270;
        const either = (one, many) => (text) => {
          const a = one(text);
          if (a.sure) return a;
          const b = many(text);
          return { sure: b.sure, any: a.any || b.any };
        };
        fitters.radial = {
          one: radialFit,
          many: radialMultiFitter(area, cScreen, ring, scan[0], scan[1], font.line, meter.widthOf),
        };
        fitters.arc = {
          one: (text) => arcWidth(meter.widthOf(text)),
          many: arcMultiFitter(area, cScreen, ring, scan[0], scan[1], font.line, meter.widthOf, topsOut),
        };
        for (const f of Object.values(fitters)) f.either = either(f.one, f.many);
        radial = bestCounts(summary, fitters.radial.either);
        arc = bestCounts(summary, fitters.arc.either);
        choice = chooseOrientation(radial, arc);
        regime =
          choice === "arc" || choice === "radial"
            ? countRegime(choice === "arc" ? arc : radial, n)
            : choice;
        // Whether the chosen orientation's best text (read with sure fits)
        // needs more than one line: "one", "wrapped" or "open".
        if (choice === "arc" || choice === "radial") {
          const counts = choice === "arc" ? arc : radial;
          if (counts.sure > 0) {
            const best = counts.sure === n ? titleOf(summary) : prefixText(titleOf(summary), counts.sure);
            const single = fitters[choice].one(best);
            bestLines = single.sure ? "one" : single.any ? "open" : "wrapped";
          }
        }
      } else if (n === 0) {
        radial = { sure: 0, any: 0 };
        arc = { sure: 0, any: 0 };
        choice = "hidden";
        regime = "hidden";
      }
      const outcome = {
        summary,
        ring: w.event.ring,
        choice,
        regime,
        radial,
        arc,
        shown: isShown,
        orientation: null,
        text: null,
        angle: null,
        center_offset: null,
        best_lines: bestLines,
        lines: null,
      };
      outcomes.push(outcome);
      const wantLines = (fixture.expect.lines || {})[summary];
      if (wantLines && bestLines !== wantLines) {
        l.check("lines", false, `inconclusive: ${name} is built to need ${wantLines === "one" ? "one line" : "more than one line"} but measures ${bestLines}`);
      }
      const want = expectLabels[summary];
      if (want && regime !== want) {
        l.check(
          want === "hidden" ? "no_label" : "shown_text",
          false,
          `inconclusive: ${name} is built to be ${want} but measures ${regime} (${choice})`
        );
      }
      const wantOrientation = expectOrientations[summary];
      if (wantOrientation && choice !== wantOrientation) {
        l.check("shown_text", false, `inconclusive: ${name} is built to be ${wantOrientation} but measures ${choice}`);
      }

      if (!isShown) {
        if (choice === null) {
          l.check("shown_text", false, `inconclusive: no label font for ${name} (no label shown yet)`);
        } else {
          const best = Math.max(radial.sure, arc.sure);
          l.check("shown_text", best === 0, `${name} hides its label although its best text shows ${best} characters (radial ${radial.sure}, arc ${arc.sure})`);
          if (choice === "hidden") l.check("no_label", true, "");
        }
        // Hovering over the wedge where no "+N" mark or in-wedge icon
        // covers it.
        for (const i of scene.samples(w.mask, onTop, HOVER_SAMPLES)) {
          const { x, y } = scene.screenPoint(i);
          const top = scene.mounted.root.elementsFromPoint(x, y)[0];
          const tip = top ? tooltipAt(top) : null;
          l.check("no_label", tip === summary, `hover on label-less ${name} at ${x},${y} shows ${JSON.stringify(tip)}`);
        }
        measured.hiddenLabels.push(summary);
        continue;
      }

      // A shown label.
      if (n === 0) {
        l.check("no_label", false, `a label is shown for the empty title ${name}`);
        continue;
      }
      if (w.label.count === 0) {
        l.check("shown_text", false, `label of ${name} is shown but paints nothing`);
        continue;
      }
      const items = labelGlyphs(els);
      const glyphs = items.filter((g) => !g.space);
      const orientation = glyphs.length ? glyphOrientation(glyphs[0], cScreen) : null;
      outcome.orientation = orientation;
      if (orientation === null) {
        l.check("shown_text", false, `inconclusive: label of ${name}: no glyph to read its orientation from`);
        continue;
      }
      // A label of more than one line is read line by line (groupLines); its
      // shown text is its lines joined by single spaces.
      const lines = groupLines(items, cScreen, orientation, font ? font.line : LABEL_LINE_PX);
      outcome.lines = lines.map((x) => x.text);
      const multi = lines.length >= 2;
      if (multi && carriers.some(clipsText)) {
        l.check("lines", false, `inconclusive: label of ${name}: a line of ${JSON.stringify(outcome.lines)} is clipped by CSS, so its visible text is not its DOM text`);
        continue;
      }
      const text = multi ? lines.map((x) => x.text).join(" ") : shownLabelText(els, meter);
      outcome.text = text;
      const form = shownForm(summary, text);
      const k = form.kind === "other" ? 0 : form.chars;

      // What is shown, and which way.
      if (choice === "hidden") {
        l.check("no_label", false, `label of ${name} is shown as ${JSON.stringify(text)} although neither orientation's best text fits`);
      }
      if (form.kind === "other" || (form.kind === "truncated" && form.chars < LABEL_MIN_PREFIX)) {
        l.check("shown_text", false, `label of ${name} shows ${JSON.stringify(text)}, not the title or 3+ characters plus …`);
      }
      if (choice === "arc" || choice === "radial") {
        l.check(
          "shown_text",
          orientation === choice,
          `label of ${name} is ${orientation} although its ${choice} best text shows more (radial ${radial.sure}-${radial.any}, arc ${arc.sure}-${arc.any} characters)`
        );
      }
      if (radial && arc) {
        const own = orientation === "arc" ? arc : radial;
        l.check(
          "shown_text",
          k >= own.sure && k <= own.any,
          `label of ${name} shows ${JSON.stringify(text)} (${k} characters) although its best ${orientation} text shows ${own.sure}-${own.any}`
        );
      }

      if (multi) {
        checkLines({ l, name, lines, orientation, text, form, cScreen, ring, rm, area, font, meter, fitters, outcome });
        continue;
      }

      if (orientation === "arc") {
        // On its circle, upright; its visible text fits; its circle on the
        // ring's middle radius.
        const a = arcReading(glyphs, cScreen);
        outcome.angle = a.angle === null ? null : Number(a.angle.toFixed(2));
        outcome.center_offset = Number((a.radius - rm).toFixed(2));
        l.check("arc_reading", a.spread <= ARC_RADIUS_TOLERANCE_PX, `arc label of ${name}: glyph centers ${(2 * a.spread).toFixed(2)} px apart in radius (circle ${a.radius.toFixed(2)})`);
        l.check(
          "arc_reading",
          arcReadsAsRequired(a.angle, a.topsOut, a.clockwise),
          `arc label of ${name} at ${a.angle === null ? "?" : a.angle.toFixed(2)} deg: tops ${a.topsOut === null ? "mixed" : a.topsOut ? "out" : "in"}, ${a.clockwise === null ? "mixed" : a.clockwise ? "clockwise" : "counter-clockwise"}`
        );
        if (a.clockwise === null) {
          l.check("shown_text", false, `arc label of ${name}: its glyphs run both ways`);
        } else {
          const band = arcBandFits(
            area, cScreen, ring, a.from, a.to, a.clockwise, a.radius,
            Math.max(0.01, font.line - 2 * FIT_THICK_MARGIN_PX)
          );
          l.check("shown_text", band.fits, `arc label of ${name}: its visible text (${band.span.toFixed(2)} deg at radius ${a.radius.toFixed(2)}) does not fit its wedge`);
        }
        l.check("centered", Math.abs(a.radius - rm) <= CENTER_TOLERANCE_PX, `arc label of ${name}: circle ${a.radius.toFixed(2)} px from the center, ring middle ${rm.toFixed(2)} (ring ${ring[0].toFixed(2)}-${ring[1].toFixed(2)})`);
        continue;
      }

      // A radial label: its text fits.
      if (radialFit && form.kind !== "other") {
        l.check("shown_text", radialFit(text).any, `label of ${name} shows ${JSON.stringify(text)}, which does not fit centered`);
      }
      // The axis, per text carrier.
      const data = w.label.data;
      let peak = 0;
      for (let p = 3; p < data.length; p += 4) peak = Math.max(peak, data[p]);
      const threshold = Math.max(ALPHA_FLOOR, peak / 2);
      const ink = [];
      for (let p = 0; p < data.length / 4; p++) {
        if (data[p * 4 + 3] > threshold) {
          ink.push([(p % scene.size) + 0.5, Math.floor(p / scene.size) + 0.5]);
        }
      }
      const dirs = carriers.map(runDirection);
      if (ink.length === 0 || dirs.some((d) => d === null)) {
        l.check("radial_reading", false, `inconclusive: label of ${name}: no ink or no transform to read`);
        continue;
      }
      const d = dirs[0];
      let smin = Infinity;
      let smax = -Infinity;
      let tmin = Infinity;
      let tmax = -Infinity;
      for (const [x, y] of ink) {
        const s = (x - cDial[0]) * d[0] + (y - cDial[1]) * d[1];
        const t = -(x - cDial[0]) * d[1] + (y - cDial[1]) * d[0];
        smin = Math.min(smin, s);
        smax = Math.max(smax, s);
        tmin = Math.min(tmin, t);
        tmax = Math.max(tmax, t);
      }
      const sm = (smin + smax) / 2;
      const tm = (tmin + tmax) / 2;
      const mid = [cDial[0] + sm * d[0] - tm * d[1], cDial[1] + sm * d[1] + tm * d[0]];
      for (const [i, dir] of dirs.entries()) {
        const a = axisVerdict(dir, mid, cDial);
        if (i === 0) outcome.angle = Number(a.angle.toFixed(2));
        l.check("radial_reading", a.deviation <= AXIS_TOLERANCE_DEG, `label of ${name} runs ${a.deviation.toFixed(2)} deg off the radius (at ${a.angle.toFixed(2)} deg)`);
        l.check("radial_reading", readsAsRequired(a.angle, a.outward), `label of ${name} at ${a.angle.toFixed(2)} deg reads ${a.outward ? "center to rim" : "rim to center"}`);
      }

      // The visible text's midpoint along the axis: from its start (the first
      // painted glyph, less that glyph's lead in the rasterizer) half its
      // laid-out width along the reading direction.
      if (!meter || form.kind === "other") {
        l.check("centered", false, `inconclusive: label of ${name}: no width for ${JSON.stringify(text)}`);
        continue;
      }
      const textMid = Math.abs(smin - (await meter.leadOf(text)) + meter.widthOf(text) / 2);
      const offset = textMid - rm;
      outcome.center_offset = Number(offset.toFixed(2));
      l.check("centered", Math.abs(offset) <= CENTER_TOLERANCE_PX, `label of ${name}: visible text midpoint ${textMid.toFixed(2)} px from the center, ring middle ${rm.toFixed(2)} (ring ${ring[0].toFixed(2)}-${ring[1].toFixed(2)})`);
    }
  } finally {
    for (const m of meters.values()) m.remove();
  }
}

// Pressing a label-less wedge where no "+N" mark covers it leaves its full
// summary visible (a blank title has nothing to show).
async function pressLabels(tag, fixture, width, l, hidden) {
  for (const summary of hidden) {
    const title = titleOf(summary);
    if (title === "") continue;
    const mounted = await mount(tag, fixture, width);
    let scene = null;
    try {
      if (!mounted.dial) {
        l.check("no_label", false, "inconclusive: no dial on remount");
        continue;
      }
      scene = new Scene(mounted, Math.round(mounted.dial.getBoundingClientRect().width));
      const inv = inventory(mounted.root);
      const el = (inv.wedges.find((w) => w.summary === summary.trim()) || {}).el;
      if (!el) {
        l.check("no_label", false, `press: no wedge for ${JSON.stringify(summary)}`);
        continue;
      }
      const mask = await scene.render(wedgeMarks({ el, markers: [...el.querySelectorAll(".continues")] }));
      const [i] = scene.samples(mask, await coversOf(scene, fixture, inv), 1);
      if (i === undefined) {
        l.check("no_label", false, `press: ${JSON.stringify(summary)} paints nothing that no "+N" mark or in-wedge icon covers`);
        continue;
      }
      const { x, y } = scene.screenPoint(i);
      const top = mounted.root.elementsFromPoint(x, y)[0];
      for (const type of ["pointerdown", "pointerup", "click"]) {
        const Ctor = type === "click" ? MouseEvent : PointerEvent;
        top.dispatchEvent(new Ctor(type, { bubbles: true, composed: true, clientX: x, clientY: y }));
      }
      if (mounted.el.updateComplete) await mounted.el.updateComplete;
      await tick();
      const texts = visibleText(mounted.root);
      l.check("no_label", texts.some((t) => t.includes(title)), `press on label-less ${JSON.stringify(summary)} leaves it hidden`);
    } finally {
      if (scene) scene.cleanup();
      mounted.remove();
    }
  }
}
