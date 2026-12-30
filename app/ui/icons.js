/** The pictures of the menu and the quick button. Decoration: a word stands with each. */

const LINES = {
  now: 'M13 3 5 14h6l-1 7 8-11h-6z',
  hero: 'M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8M4 21c0-5 4-7 8-7s8 2 8 7',
  pack: 'M6 9h12v11H6zM9 9V6a3 3 0 0 1 6 0v3M6 14h12',
  story: 'M5 4h10a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM9 9h5M9 13h5',
  party: 'M8 6a3 3 0 1 0 0 6 3 3 0 0 0 0-6M16.5 6.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5M2 20c0-4 3-6 6-6s6 2 6 6M15 14c4 0 6 2 6 5',
  combat: 'M19 3 9 13M19 3v5L11 15M19 3h-5L7 11M6 12l6 6M8 16l-4 4',
  claws: 'M4 3c3 5 4 11 3 18M10 2c3 6 4 13 2 20M16 3c3 5 4 11 2 18',
  main: 'M4 20V10M10 20V4M16 20v-8M21 20H3',
  out: 'M3 20 9 6l4 9 3-5 5 10z',
  talk: 'M4 5h16v11H11l-5 4v-4H4z',
  campaign: 'M4 5h7v15H4zM13 5h7v15h-7zM7 9h1M16 9h1',
  workshop: 'M14 6a4 4 0 0 0 5 5l-9 9-4-4 9-9zM5 15l4 4',
  settings: 'M12 9.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5M12 5.500a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13M12 5.500V3M12 21v-2.500M5.500 12H3M21 12h-2.500M7.400 7.400 5.600 5.600M18.400 18.400l-1.800-1.800M7.400 16.600l-1.800 1.800M18.400 5.600l-1.800 1.800',
  spell: 'm12 3 2 7 7 2-7 2-2 7-2-7-7-2 7-2z',
  die: 'm12 2 9 5v10l-9 5-9-5V7zM12 2 7 14h10zM3 17l4-3 5 8 5-8 4 3',
  heart: 'M12 20S4 15 4 9a4 4 0 0 1 8-1 4 4 0 0 1 8 1c0 6-8 11-8 11z',
  moon: 'M19 14A8 8 0 1 1 10 5a6.500 6.500 0 0 0 9 9z',
  shield: 'M12 3l8 3c0 7-3 12-8 15C7 18 4 13 4 6z',
  star: 'm12 3 2.700 6 6.300.700-4.700 4.300 1.300 6.500L12 17.200 6.400 20.500l1.300-6.500L3 9.700 9.300 9z',
  pen: 'M4 20l1-5L16 4l4 4L9 19zM13 7l4 4',
  medal: 'M8 3l4 7 4-7M12 10a5.500 5.500 0 1 0 0 11 5.500 5.500 0 0 0 0-11',
  scroll: 'M7 4h11v13a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-1h9v1a3 3 0 0 0 3 3M7 4a2 2 0 0 0-2 2v10M9 8h6M9 12h6',
  knot: 'M4 6c6 0 10 12 16 12M4 18c6 0 10-12 16-12',
  cards: 'M4 8h11v13H4zM8 8V4h12v13h-5',
};
const NS = 'http://www.w3.org/2000/svg';

export function icon(name, size = 24) {
  const svg = document.createElementNS(NS, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', width: size, height: size, fill: 'none', stroke: 'currentColor',
    'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) svg.setAttribute(k, v);
  const path = document.createElementNS(NS, 'path');
  path.setAttribute('d', LINES[name] || LINES.main);
  svg.append(path);
  return svg;
}
