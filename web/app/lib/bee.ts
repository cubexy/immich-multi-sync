// right, down, towards the viewer
type Vector = [number, number, number];

const WIDTH = 318;
const HEIGHT = 144;
const REST = 154;
export const SIZE = 0.88;
const PATH = 178;
const LENGTH = 118;
const THICKNESS = 82;
const stripes = [-74, -38, -4, 32, 64];
const openWings = [
  [-0.5, 78, 44],
  [0.12, 74, 38]
];
const foldedWings = [
  [-5, 92, 40],
  [-2.6, 84, 34]
];

const { PI, abs, acos, asin, atan2, cos, hypot, max, min, sin, sqrt } = Math;
const degrees = (angle: number) => (angle * 180) / PI;
const radians = (angle: number) => (angle * PI) / 180;
const round = (value: number) => Math.round(value * 10) / 10;
const add = (...vectors: Vector[]) =>
  vectors.reduce<Vector>(([a, b, c], [x, y, z]) => [a + x, b + y, c + z], [0, 0, 0]);
const times = ([x, y, z]: Vector, factor: number): Vector => [x * factor, y * factor, z * factor];
const cross = ([a, b, c]: Vector, [x, y, z]: Vector): Vector => [b * z - c * y, c * x - a * z, a * y - b * x];

const tilt = asin(HEIGHT / WIDTH);
const right: Vector = [1, 0, 0];
const near: Vector = [0, sin(tilt), cos(tilt)];
const up: Vector = [0, -cos(tilt), sin(tilt)];

// from 0 to 1, pauses at rest
export const bee = (lap: number) => pose(degrees(radians(REST) - 2 * PI * lap + sin(2 * PI * lap)));

export type Pose = ReturnType<typeof pose>;

// 90 looks to the right, 180 at the viewer
export function pose(degree: number, folded = false) {
  const angle = radians(degree);
  const ahead = add(times(right, sin(angle)), times(near, -cos(angle)));
  const side = cross(ahead, up);
  const depth = ahead[2];
  const flat = hypot(ahead[0], ahead[1]);
  const scale = SIZE * (1 + 0.16 * sin(angle));
  return {
    folded,
    behind: sin(angle) < 0,
    transform: `translate(${round(WIDTH * cos(angle))} ${round(PATH * sin(angle))}) scale(${scale.toFixed(3)})`,
    body: {
      rx: round(hypot(LENGTH * flat, THICKNESS * depth)),
      ry: THICKNESS,
      transform: `rotate(${round(degrees(atan2(ahead[1], ahead[0])))})`
    },
    stripes: stripes.map((position) => cut(position, flat, depth)),
    wings: (folded ? foldedWings : openWings).map(([lean, length, width]) =>
      [-1, 1].map((left) => wing(ahead, side, left, lean, length, width))
    ),
    eyes: [1, -1].map((left) => eye(ahead, side, left))
  };
}

// all of the body ahead of a cut
function cut(position: number, flat: number, depth: number) {
  const radius = THICKNESS * sqrt(1 - (position / LENGTH) ** 2);
  const edge = -(position * THICKNESS ** 2 * depth) / (LENGTH ** 2 * radius * max(flat, 1e-6));
  const middle = position * flat;
  const width = max(radius * abs(depth), 0.1);
  const all = "M-300-300H300V300H-300Z";

  if (edge >= 1) return depth > 0 ? all : "";
  if (edge <= -1) {
    const half = `A${round(width)} ${round(radius)} 0 1 0 `;
    const disc = `M${round(middle - width)} 0${half}${round(middle + width)} 0${half}${round(middle - width)} 0Z`;
    return depth > 0 ? disc : all + disc;
  }
  const end = acos(edge);
  const x = round(middle - radius * edge * depth);
  const y = round(radius * sin(end));
  const arc = `A${round(width)} ${round(radius)} 0 ${end > PI / 2 ? 1 : 0} ${depth > 0 ? 0 : 1} ${x} ${y}`;
  return `M300-300H${x}V${-y}${arc}V300H300Z`;
}

function wing(ahead: Vector, side: Vector, left: number, lean: number, length: number, width: number) {
  const spread = radians(28) * left;
  const direction = add(times(up, cos(spread)), times(side, sin(spread)), times(ahead, lean));
  const long = times(direction, length / hypot(...direction));
  const wide = times(ahead, width);
  const thick = times(cross(long, wide), 24 / (length * width));
  const [x, y] = add(times(up, THICKNESS * 0.72), times(ahead, 6 + 40 * max(lean, -0.5)), long);

  // outline of an ellipsoid
  const sum = (a: number, b: number) => [long, wide, thick].reduce((sum, axis) => sum + axis[a] * axis[b], 0);
  const mean = (sum(0, 0) + sum(1, 1)) / 2;
  const difference = hypot((sum(0, 0) - sum(1, 1)) / 2, sum(0, 1));
  const turn = atan2(2 * sum(0, 1), sum(0, 0) - sum(1, 1)) / 2;
  return {
    rx: round(sqrt(mean + difference)),
    ry: round(sqrt(mean - difference)),
    transform: `translate(${round(x)} ${round(y)}) rotate(${round(degrees(turn))})`
  };
}

function eye(ahead: Vector, side: Vector, left: number) {
  const outwards = add(times(side, 0.86 * left), times(up, 0.5));
  const [cx, cy] = add(times(ahead, 0.72 * LENGTH), times(outwards, THICKNESS * 0.69));
  const normal = add(times(ahead, 0.72 / LENGTH), times(outwards, 0.69 / THICKNESS));
  const facing = normal[2] / hypot(...normal);
  return { cx: round(cx), cy: round(cy), r: round(13 * min(1, max(0, 3 * facing - 0.4))) };
}
