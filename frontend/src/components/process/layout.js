/**
 * Places a process on a map: a lane per role, stages left to right, arrows around the cards.
 * Pure geometry, no React. The graph is the answer of GET /api/admin/processes/{name}.
 *
 * The map is a grid. Columns are steps of the process. A lane has one slot, or more when several
 * stages of a role share a column. Cards stand only in the cells, so arrows run only between them:
 * down the gutters (gutter c is left of column c) and along the channels (channel s is above slot s).
 * Each arrow gets a track of its own there, and a gutter or channel is as wide as its tracks need.
 */

export const CARD_WIDTH = 184;
export const CARD_HEIGHT = 84;

const TRACK = 8;
const GUTTER_PAD = 16;
const ARROW_ROOM = 18;
const CHANNEL_PAD = 12;
// From the last card of a lane to the line under it.
const LANE_END = 10;
// Where arrows touch a card, from its middle: they come in above it and leave at it or below,
// so an arrow that arrives never lies on one that leaves.
const PORT_IN = -18;
const PORT_NO = 18;
const CORNER = 5;

const KIND_LABELS = { yes: 'Так', no: 'Ні' };

export function transitionLabel(transition) {
  return transition.label ?? KIND_LABELS[transition.kind] ?? null;
}

export function layoutProcess({ stages, transitions }) {
  const backward = findBackward(stages, transitions);
  const columnOf = assignColumns(stages, transitions, backward);
  const columnCount = Math.max(...columnOf.values()) + 1;
  const { lanes, slotOf, slotCount } = assignSlots(stages, columnOf);

  const taken = new Set(stages.map(s => `${columnOf.get(s.key)}:${slotOf.get(s.key)}`));
  const routes = transitions.map(t => route(t, columnOf, slotOf, taken));
  const gutterTracks = allocateTracks(routes, 'vertical', columnCount + 1);
  const channelTracks = allocateTracks(routes, 'horizontal', slotCount + 1);

  const { gutterX, columnX, width } = measureColumns(columnCount, gutterTracks, labelRoom(routes, columnCount));
  const { channelY, slotY, height } = measureSlots(slotCount, channelTracks);
  const trackX = ({ line, track }) => gutterX[line] + (track + 0.5) * TRACK;
  const trackY = ({ line, track }) => channelY[line] + (track + 0.5) * TRACK;

  // A lane takes the channel above its first slot; the last one also the channel at the bottom.
  const laneTop = lanes.map((lane, i) => (i === 0 ? 0 : channelY[lane.firstSlot] - CHANNEL_PAD + LANE_END));

  return {
    width,
    height,
    lanes: lanes.map(({ role }, i) => ({ role, y: laneTop[i], height: (laneTop[i + 1] ?? height) - laneTop[i] })),
    cards: stages.map(stage => ({
      stage,
      x: columnX[columnOf.get(stage.key)],
      y: slotY[slotOf.get(stage.key)],
    })),
    arrows: routes.map(r => {
      const points = toPoints(r, { columnX, slotY, trackX, trackY });
      return {
        transition: r.transition,
        backward: backward.has(r.transition),
        label: transitionLabel(r.transition),
        points,
        path: roundedPath(points),
      };
    }),
  };
}

/** Transitions that return to a stage the process has already been through. */
function findBackward(stages, transitions) {
  const outgoing = groupBy(transitions, t => t.source);
  const backward = new Set();
  const state = new Map(); // key -> 'open' while its followers are being walked, then 'done'
  for (const root of stages) {
    if (state.has(root.key)) continue;
    const stack = [{ key: root.key, next: 0 }];
    state.set(root.key, 'open');
    while (stack.length) {
      const top = stack[stack.length - 1];
      const transition = (outgoing.get(top.key) ?? [])[top.next];
      top.next += 1;
      if (!transition) {
        state.set(top.key, 'done');
        stack.pop();
      } else if (state.get(transition.target) === 'open') {
        backward.add(transition);
      } else if (!state.has(transition.target)) {
        state.set(transition.target, 'open');
        stack.push({ key: transition.target, next: 0 });
      }
    }
  }
  return backward;
}

/** A stage stands to the right of everything that leads to it, returns aside. */
function assignColumns(stages, transitions, backward) {
  const forward = transitions.filter(t => !backward.has(t));
  const outgoing = groupBy(forward, t => t.source);
  const waiting = new Map(stages.map(s => [s.key, 0]));
  for (const t of forward) waiting.set(t.target, waiting.get(t.target) + 1);

  const columnOf = new Map(stages.map(s => [s.key, 0]));
  const ready = stages.filter(s => waiting.get(s.key) === 0).map(s => s.key);
  while (ready.length) {
    const key = ready.shift();
    for (const { target } of outgoing.get(key) ?? []) {
      columnOf.set(target, Math.max(columnOf.get(target), columnOf.get(key) + 1));
      waiting.set(target, waiting.get(target) - 1);
      if (waiting.get(target) === 0) ready.push(target);
    }
  }
  return columnOf;
}

/** Lanes in the order the roles first appear; stages of one cell go under each other. */
function assignSlots(stages, columnOf) {
  const lanes = [];
  const slotOf = new Map();
  let slotCount = 0;
  for (const [role, members] of groupBy(stages, s => s.role)) {
    const used = new Map(); // column -> cards already in this lane
    for (const { key } of members) {
      const column = columnOf.get(key);
      const row = used.get(column) ?? 0;
      slotOf.set(key, slotCount + row);
      used.set(column, row + 1);
    }
    lanes.push({ role, firstSlot: slotCount });
    slotCount += Math.max(...used.values());
  }
  return { lanes, slotOf, slotCount };
}

/**
 * The gutters and the channel an arrow goes through. Spans are in grid units, the same for both
 * directions: 2i is gutter or channel i, 2i + 1 is the column or slot after it.
 */
function route(transition, columnOf, slotOf, taken) {
  const column = columnOf.get(transition.source);
  const slot = slotOf.get(transition.source);
  const targetColumn = columnOf.get(transition.target);
  const targetSlot = slotOf.get(transition.target);
  const result = { transition, column, slot, targetColumn, targetSlot, vertical: [], horizontal: [] };

  // Straight along its own slot, if no card is in the way before the target's column.
  let clear = targetColumn > column;
  for (let c = column + 1; clear && c < targetColumn; c += 1) clear = !taken.has(`${c}:${slot}`);
  if (clear) {
    if (slot !== targetSlot) result.vertical.push(segment(targetColumn, 2 * slot + 1, 2 * targetSlot + 1));
    return result;
  }

  // Otherwise through the channel next to the source, on the side of the target.
  const channel = targetSlot > slot ? slot + 1 : slot;
  result.vertical.push(segment(column + 1, 2 * slot + 1, 2 * channel));
  result.horizontal.push(segment(channel, 2 * (column + 1), 2 * targetColumn));
  result.vertical.push(segment(targetColumn, 2 * channel, 2 * targetSlot + 1));
  return result;
}

function segment(line, a, b) {
  return { line, from: Math.min(a, b), to: Math.max(a, b), track: 0 };
}

/** Give overlapping segments of one gutter or channel different tracks; returns how many each has. */
function allocateTracks(routes, direction, lineCount) {
  const counts = new Array(lineCount).fill(0);
  for (const [line, segments] of groupBy(routes.flatMap(r => r[direction]), s => s.line)) {
    const ends = []; // per track, where its last segment ends
    for (const s of [...segments].sort((a, b) => a.from - b.from || a.to - b.to)) {
      let track = ends.findIndex(end => end < s.from);
      if (track === -1) track = ends.length;
      ends[track] = s.to;
      s.track = track;
    }
    counts[line] = ends.length;
  }
  return counts;
}

/** A label stands where its arrow starts, so it needs room in that gutter ahead of the tracks. */
function labelRoom(routes, columnCount) {
  const room = new Array(columnCount + 1).fill(0);
  for (const { transition, column } of routes) {
    const label = transitionLabel(transition);
    if (label) room[column + 1] = Math.max(room[column + 1], label.length * 7 + 8);
  }
  return room;
}

function measureColumns(columnCount, gutterTracks, room) {
  const gutterX = [];
  const columnX = [];
  let x = 0;
  for (let c = 0; c <= columnCount; c += 1) {
    gutterX.push(x + GUTTER_PAD + room[c]);
    x = gutterX[c] + gutterTracks[c] * TRACK + ARROW_ROOM;
    if (c < columnCount) {
      columnX.push(x);
      x += CARD_WIDTH;
    }
  }
  return { gutterX, columnX, width: x };
}

function measureSlots(slotCount, channelTracks) {
  const channelY = [];
  const slotY = [];
  let y = 0;
  for (let s = 0; s <= slotCount; s += 1) {
    channelY.push(y + CHANNEL_PAD);
    y += CHANNEL_PAD * 2 + channelTracks[s] * TRACK;
    if (s < slotCount) {
      slotY.push(y);
      y += CARD_HEIGHT;
    }
  }
  return { channelY, slotY, height: y };
}

function toPoints(r, { columnX, slotY, trackX, trackY }) {
  const middle = CARD_HEIGHT / 2;
  const startX = columnX[r.column] + CARD_WIDTH;
  const startY = slotY[r.slot] + middle + (r.transition.kind === 'no' ? PORT_NO : 0);
  const endX = columnX[r.targetColumn];
  const endY = slotY[r.targetSlot] + middle + PORT_IN;

  if (!r.vertical.length) return [[startX, startY], [endX, startY]];
  if (!r.horizontal.length) {
    const x = trackX(r.vertical[0]);
    return [[startX, startY], [x, startY], [x, endY], [endX, endY]];
  }
  const [out, into] = r.vertical.map(trackX);
  const y = trackY(r.horizontal[0]);
  return [[startX, startY], [out, startY], [out, y], [into, y], [into, endY], [endX, endY]];
}

function roundedPath(points) {
  let path = `M${points[0]}`;
  for (let i = 1; i < points.length - 1; i += 1) {
    path += ` L${towards(points[i], points[i - 1])} Q${points[i]} ${towards(points[i], points[i + 1])}`;
  }
  return `${path} L${points[points.length - 1]}`;
}

/** The point a corner radius away from the first point on the way to the second (at most halfway). */
function towards([x, y], [tx, ty]) {
  const distance = Math.abs(tx - x) + Math.abs(ty - y);
  if (!distance) return [x, y];
  const share = Math.min(CORNER, distance / 2) / distance;
  return [x + (tx - x) * share, y + (ty - y) * share];
}

function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return groups;
}
