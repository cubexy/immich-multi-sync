// landscapes that stand in for album covers

function random(seed: number) {
  let state = seed * 2654435761;
  return () => {
    state = (state ^ (state << 13)) >>> 0;
    state = (state ^ (state >>> 17)) >>> 0;
    state = (state ^ (state << 5)) >>> 0;
    return state / 4294967296;
  };
}

const skies = [
  ["#5b9fd8", "#cfe6f3"],
  ["#2f3f73", "#f2a172"],
  ["#7fb4d9", "#f7e3c4"],
  ["#1d2b53", "#7a5c8e"],
  ["#e8895a", "#fbd9a0"],
  ["#93a9b8", "#dfe6e8"]
];
const lands = [
  ["#8fa9b8", "#5d7f86", "#33584d", "#1c3a2c"],
  ["#8a6d8f", "#5a4a73", "#37325a", "#1b1b38"],
  ["#c7b299", "#9c8f63", "#64763f", "#36502a"],
  ["#6f7fa8", "#475685", "#2b3860", "#151d3a"],
  ["#c98d6c", "#93584d", "#5b3540", "#2f1d2c"],
  ["#aab9bf", "#7e949c", "#4f6b70", "#2c4145"]
];

function ridge(next: () => number, base: number, height: number, steps: number) {
  let path = `M0 400V${base}`;
  for (let step = 0; step <= steps; step++) path += `L${(step * 400) / steps} ${(base - next() * height).toFixed(0)}`;
  return `${path}V400Z`;
}

const hills = (next: () => number, base: number, height: number) => {
  const [a, b, c] = [next(), next(), next()].map((value) => (base - value * height).toFixed(0));
  return `M0 400V${a}C90 ${b} 150 ${c} 220 ${a}S340 ${c} 400 ${b}V400Z`;
};

const layers: Record<string, (next: () => number, land: string[]) => string> = {
  mountains: (next, land) =>
    `<path d="${ridge(next, 230, 130, 9)}" fill="${land[0]}"/><path d="${ridge(next, 270, 90, 13)}" fill="${land[1]}"/>
     <path d="${hills(next, 320, 50)}" fill="${land[2]}"/><path d="${hills(next, 370, 40)}" fill="${land[3]}"/>`,
  sea: (next, land) =>
    `<path d="${hills(next, 235, 60)}" fill="${land[0]}"/><rect y="230" width="400" height="170" fill="#2f6f8f"/>
     ${Array.from({ length: 14 }, () => `<rect x="${next() * 340}" y="${240 + next() * 100}" width="${30 + next() * 90}" height="2" fill="#fff" opacity=".25"/>`).join("")}
     <path d="${hills(next, 370, 30)}" fill="#e2c79b"/>`,
  lake: (next, land) => {
    const far = ridge(next, 220, 120, 8);
    return `<path d="${far}" fill="${land[1]}"/><g transform="matrix(1 0 0 -.5 0 345)" opacity=".5"><path d="${far}" fill="${land[1]}"/></g>
     <rect y="230" width="400" height="170" fill="#4d86a5" opacity=".55"/><path d="${hills(next, 385, 40)}" fill="${land[3]}"/>`;
  },
  forest: (next, land) =>
    `<path d="${hills(next, 230, 70)}" fill="${land[0]}"/>${[250, 300, 360]
      .map((base, row) =>
        Array.from({ length: 16 }, (_, index) => {
          const [x, height] = [index * 27 + next() * 18 - 10, 60 + next() * 50 + row * 18];
          return `<path d="M${x} ${base + 50}l${14 + row * 4}-${height}l${14 + row * 4} ${height}Z" fill="${land[row + 1]}"/>`;
        }).join("")
      )
      .join("")}<rect y="380" width="400" height="20" fill="${land[3]}"/>`,
  city: (next, land) =>
    [0, 1, 2]
      .map((row) =>
        Array.from({ length: 10 }, (_, index) => {
          const [x, top] = [index * 42 + next() * 14 - 10, 170 + row * 55 + next() * 70];
          const lights = Array.from({ length: 6 }, () =>
            next() > 0.45
              ? `<rect x="${x + 6 + Math.floor(next() * 3) * 10}" y="${top + 10 + next() * 60}" width="4" height="6" fill="#ffd98a"/>`
              : ""
          ).join("");
          return `<rect x="${x}" y="${top}" width="${34 + next() * 10}" height="300" fill="${land[row + 1]}"/>${lights}`;
        }).join("")
      )
      .join("")
};

export function photo(seed: number) {
  const next = random(seed + 11);
  next();
  const palette = Math.floor(next() * skies.length);
  const kinds = Object.keys(layers);
  const kind = kinds[seed % kinds.length];
  const [x, y] = [60 + next() * 280, 60 + next() * 90];
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" width="400" height="400">
<defs><linearGradient id="s" x2="0" y2="1"><stop stop-color="${skies[palette][0]}"/><stop offset=".7" stop-color="${skies[palette][1]}"/></linearGradient>
<radialGradient id="g"><stop stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<linearGradient id="v" x2="0" y2="1"><stop offset=".5" stop-opacity="0"/><stop offset="1" stop-opacity=".35"/></linearGradient></defs>
<rect width="400" height="400" fill="url(#s)"/><circle cx="${x}" cy="${y}" r="110" fill="url(#g)"/><circle cx="${x}" cy="${y}" r="20" fill="#fff" opacity=".9"/>
${layers[kind](next, lands[palette])}<rect width="400" height="400" fill="url(#v)"/></svg>`;
}
