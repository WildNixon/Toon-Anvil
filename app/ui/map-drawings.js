/**
 * What stands on a living map (living-map.js), drawn from above and a little from
 * the front: a few shapes each, in a box of 64 around 0,0. They are this file's own
 * text and nothing that anybody wrote, so they may go in as markup.
 */

const shade = '<ellipse cx="2" cy="20" rx="26" ry="9" fill="#000" opacity=".25"/>';
const box = (x, y, w, h, fill, more = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" ${more}/>`;
const line = (d, stroke, width = 2, more = '') => `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" ${more}/>`;
const shape = (d, fill, stroke = 'none', width = 1.5) => `<path d="${d}" fill="${fill}" stroke="${stroke}" stroke-width="${width}" stroke-linejoin="round"/>`;
const disc = (x, y, r, fill, more = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" ${more}/>`;
const flame = (x, y, s = 1) => `<g transform="translate(${x} ${y}) scale(${s})"><g class="lm-flame">${shape('M0,-22C8,-12 13,-5 9,4C7,10 -7,10 -9,4C-12,-4 -5,-8 0,-22Z', '#f08a24')}${shape('M0,-11C5,-5 6,0 4,4C2,7 -3,7 -4,4C-6,0 -2,-4 0,-11Z', '#ffe08a')}</g></g>`;
const crown = (x, y, r, a, b) => disc(x, y, r, a) + disc(x - r * 0.28, y - r * 0.3, r * 0.62, b);

export const DRAWINGS = {
  tree: `${shade}${box(-4, 4, 8, 18, '#5d4630')}${crown(-9, -4, 15, '#3f6b3a', '#578a4b')}${crown(10, -2, 14, '#3a6336', '#4f8045')}${crown(0, -16, 16, '#4a7a42', '#6a9f58')}`,
  pine: `${shade}${box(-3, 12, 6, 10, '#5d4630')}${shape('M0,-34L15,-8L9,-8L20,12L-20,12L-9,-8L-15,-8Z', '#35564a', '#25423a')}${shape('M0,-34L7,-21L-7,-21Z', '#e8eff2')}`,
  palm: `${shade}${line('M2,20C6,4 2,-8 -2,-16', '#8a6a42', 5)}${[-70, -25, 20, 65, 110, 155].map((a) => `<g transform="translate(-2 -16) rotate(${a})">${shape('M0,0C10,-9 22,-7 28,2C18,0 9,3 0,0Z', '#4f8a4a')}</g>`).join('')}`,
  bush: `${crown(-7, 2, 10, '#48713c', '#5f8d4e')}${crown(7, 3, 9, '#40683a', '#588548')}`,
  tuft: line('M-6,6L-10,-5M0,6L0,-8M6,6L11,-5', '#6f8f4a', 2.4),
  reeds: line('M-10,10L-12,-14M-3,10L-4,-20M4,10L6,-16M11,10L14,-10', '#6c7d45', 2.4) + disc(-4, -20, 2.6, '#6b4a2c') + disc(6, -16, 2.6, '#6b4a2c'),
  cactus: `${shade}${line('M0,18L0,-20M0,4L-13,2L-13,-10M0,-2L12,-4L12,-15', '#4d7f4b', 8)}`,
  dune: line('M-26,6C-12,-8 4,-8 26,6M-14,12C-4,4 8,4 18,12', '#b98f4f', 2, 'opacity=".55"'),
  drift: shape('M-26,6C-14,-8 12,-10 26,6C12,12 -12,12 -26,6Z', '#f6fafc', '#c5d5df'),
  rock: `${shade}${shape('M-18,12L-14,-6L-2,-14L13,-8L19,10L6,16Z', '#8f8b84', '#5d5a55')}${shape('M-14,-6L-2,-14L13,-8L1,-1Z', '#b3aea5')}`,
  boulder: `${shade}${shape('M-26,16L-22,-10L-4,-24L18,-14L27,10L10,20Z', '#857f78', '#57524c')}${shape('M-22,-10L-4,-24L18,-14L2,-3Z', '#aaa399')}`,
  stalagmite: `${shade}${shape('M-16,14L-7,-22L1,14Z', '#7b7188', '#4d4659')}${shape('M0,16L9,-10L17,15Z', '#948aa1', '#4d4659')}`,
  embers: disc(-9, 3, 5, '#e0602a', 'class="lm-glimmer"') + disc(5, -4, 4, '#f3a03c', 'class="lm-glimmer"') + disc(11, 7, 3, '#c5431f', 'class="lm-glimmer"'),
  rubble: shape('M-20,10L-15,-1L-6,-4L-2,8Z', '#98938a', '#5f5b55') + shape('M0,12L4,-6L15,-4L19,9Z', '#aba59b', '#5f5b55') + shape('M-8,-7L-1,-13L5,-8L0,-3Z', '#87827a', '#5f5b55'),
  pillar: `${shade}${disc(0, 4, 18, '#6d6a66')}${disc(0, 0, 16, '#b7b1a6', 'stroke="#57534d" stroke-width="2"')}${disc(0, 0, 9, '#cfc9bd')}`,
  fire: `${disc(0, 8, 19, '#4a3c34')}${line('M-14,12L14,4M-14,4L14,12', '#6d4a2c', 6)}${flame(0, 2, 1.25)}`,
  torch: `${line('M0,20L0,0', '#6d4a2c', 5)}${flame(0, 0, 0.95)}`,
  candles: `${box(-12, 0, 6, 14, '#efe6cf')}${box(-2, -6, 6, 20, '#f6efdc')}${box(8, 2, 6, 12, '#efe6cf')}${flame(-9, -2, 0.4)}${flame(1, -8, 0.4)}${flame(11, 0, 0.4)}`,
  altar: `${shade}${box(-28, -10, 56, 26, '#7f7a74', 'rx="2" stroke="#4d4944" stroke-width="2"')}${box(-30, -15, 60, 15, '#b9b3a8', 'rx="2" stroke="#4d4944" stroke-width="2"')}${box(-9, -15, 18, 31, '#8d2f3c')}${disc(0, -8, 4, '#e3bd55')}`,
  statue: `${shade}${box(-15, 8, 30, 12, '#8d8880', 'stroke="#55514b" stroke-width="2"')}${shape('M-10,8L-8,-10C-8,-16 8,-16 8,-10L10,8Z', '#b4aea4', '#55514b', 2)}${disc(0, -20, 8, '#c5bfb5', 'stroke="#55514b" stroke-width="2"')}${line('M8,-8L16,-22', '#a49e94', 4)}`,
  throne: `${shade}${box(-16, -26, 32, 44, '#8a6230', 'rx="4" stroke="#4e3718" stroke-width="2"')}${box(-10, -18, 20, 22, '#9b2f3c', 'rx="2"')}${box(-18, 2, 36, 14, '#a5783c', 'stroke="#4e3718" stroke-width="2"')}${disc(0, -27, 4, '#f0cf6a')}`,
  brazier: `${shade}${line('M-10,18L-4,2M10,18L4,2M0,20L0,4', '#4a4642', 3.5)}${shape('M-15,-4L15,-4L9,7L-9,7Z', '#5f5a54', '#2f2b28')}${flame(0, -6, 0.95)}`,
  chair: `<g transform="translate(-13 5) rotate(-18)">${box(-8, -8, 16, 16, '#9a6b3a', 'rx="2" stroke="#4f331a" stroke-width="2"')}${box(-9, -13, 18, 6, '#7d5430', 'rx="2"')}</g><g transform="translate(13 -3) rotate(24)">${box(-8, -8, 16, 16, '#9a6b3a', 'rx="2" stroke="#4f331a" stroke-width="2"')}${box(-9, -13, 18, 6, '#7d5430', 'rx="2"')}</g>`,
  bench: `${shade}${box(-27, -5, 54, 14, '#99693a', 'rx="3" stroke="#4f331a" stroke-width="2"')}${line('M-24,2L24,2', '#7a5029', 1.4)}`,
  rug: `${box(-30, -19, 60, 38, '#8c2f33', 'rx="3" stroke="#e0c27a" stroke-width="3"')}${box(-22, -11, 44, 22, 'none', 'stroke="#e0c27a" stroke-width="1.6"')}${shape('M0,-8L11,0L0,8L-11,0Z', '#c9a04b')}`,
  cabinet: `${shade}${box(-20, -22, 40, 42, '#7d5430', 'rx="2" stroke="#3b2610" stroke-width="2"')}${line('M0,-20L0,18', '#3b2610', 2)}${disc(-5, 0, 2.2, '#e3bd55')}${disc(5, 0, 2.2, '#e3bd55')}`,
  piano: `${shade}${shape('M-26,-16L26,-16L26,4C12,4 12,18 -4,18L-26,18Z', '#2c2320', '#120d0b', 2)}${box(-26, -16, 52, 9, '#f1ead8', 'stroke="#120d0b"')}${line('M-18,-16v6M-10,-16v6M-2,-16v6M6,-16v6M14,-16v6', '#120d0b', 2.4)}`,
  door: `${box(-16, -25, 32, 46, '#5d584f', 'rx="3"')}${shape('M-12,20L-12,-12C-12,-22 12,-22 12,-12L12,20Z', '#8a5a30', '#3b2610', 2)}${line('M-4,-19L-4,19M4,-19L4,19', '#5c3d1e', 1.4)}${disc(8, 2, 2.4, '#e3bd55')}`,
  table: `${shade}${box(-26, -14, 52, 28, '#a0713f', 'rx="4" stroke="#5c3d1e" stroke-width="2"')}${line('M-24,-4L24,-4M-24,5L24,5', '#845a30', 1.4)}${disc(-12, -5, 5, '#e6dcc2')}${disc(9, 3, 4, '#c9a04b')}`,
  bar: `${shade}${box(-30, -8, 60, 18, '#7d5430', 'rx="3" stroke="#4a301a" stroke-width="2"')}${box(-30, -12, 60, 9, '#b0814c', 'rx="3" stroke="#4a301a" stroke-width="2"')}${[-20, -6, 10, 21].map((x) => disc(x, -8, 3, '#e6dcc2')).join('')}`,
  bed: `${shade}${box(-15, -24, 30, 46, '#7d5430', 'rx="3" stroke="#4a301a" stroke-width="2"')}${box(-12, -8, 24, 27, '#5f7ea3', 'rx="2"')}${box(-10, -21, 20, 11, '#f1ead8', 'rx="3"')}`,
  shelf: `${shade}${box(-28, -16, 56, 30, '#6f4b2a', 'stroke="#41290f" stroke-width="2"')}${[-24, -17, -11, -3, 4, 11, 18].map((x, i) => box(x, -12 + (i % 2), 5, 10, ['#a33d3d', '#3d6ea3', '#4b8a52', '#c29a3a'][i % 4])).join('')}${[-22, -14, -6, 3, 9, 17].map((x, i) => box(x, 2, 5, 10, ['#7a4b93', '#c29a3a', '#a33d3d', '#3d6ea3'][i % 4])).join('')}`,
  chest: `${shade}${box(-18, -4, 36, 20, '#8a5a2b', 'rx="2" stroke="#4a2f14" stroke-width="2"')}${shape('M-18,-4C-18,-20 18,-20 18,-4Z', '#a87038', '#4a2f14', 2)}${box(-4, -8, 8, 10, '#e3bd55', 'stroke="#7d5f1c" stroke-width="1.5"')}`,
  barrel: `${shade}${shape('M-13,-14C-17,0 -17,8 -13,18L13,18C17,8 17,0 13,-14Z', '#96683a', '#53371a', 2)}<ellipse cx="0" cy="-14" rx="13" ry="5" fill="#b98a55" stroke="#53371a" stroke-width="2"/>${line('M-15,-3L15,-3M-15,9L15,9', '#5b5955', 2.6)}`,
  crate: `${shade}${box(-17, -14, 34, 32, '#b0834c', 'stroke="#64441f" stroke-width="2.4"')}${line('M-17,-14L17,18M17,-14L-17,18', '#8a6233', 3)}`,
  well: `${shade}${disc(0, 2, 22, '#87827a', 'stroke="#4f4b46" stroke-width="2"')}${disc(0, 2, 14, '#22323f')}${line('M-22,2L-22,-22L22,-22L22,2', '#6d4a2c', 4)}${shape('M-28,-20L0,-36L28,-20Z', '#9b5a3a', '#5b321d', 2)}`,
  fountain: `${shade}${disc(0, 2, 29, '#a8a298', 'stroke="#5c5851" stroke-width="2"')}${disc(0, 2, 23, '#4c93bd')}${disc(0, 2, 15, 'none', 'class="lm-ripple" stroke="#cfe9f5" stroke-width="2"')}${disc(0, 0, 8, '#c5bfb5', 'stroke="#5c5851" stroke-width="2"')}`,
  pool: `<ellipse cx="0" cy="0" rx="31" ry="20" fill="#2f6f93" stroke="#c9d8c2" stroke-width="2" stroke-opacity=".5"/><ellipse cx="-3" cy="-2" rx="22" ry="13" fill="#4a93b8"/><ellipse class="lm-ripple" cx="0" cy="0" rx="13" ry="8" fill="none" stroke="#d3ecf5" stroke-width="1.6"/>`,
  bridge: `${box(-32, -15, 64, 30, '#a5825a', 'stroke="#57401f" stroke-width="2"')}${line('M-24,-15L-24,15M-14,-15L-14,15M-4,-15L-4,15M6,-15L6,15M16,-15L16,15M26,-15L26,15', '#7c5d38', 1.8)}${line('M-33,-16L33,-16M-33,16L33,16', '#57401f', 4)}`,
  waterfall: `${shape('M-30,-20L30,-20L24,-8L-24,-8Z', '#77706a', '#3b3733', 2)}${shape('M-20,-16L20,-16L16,14L-16,14Z', '#4a93b8')}<g class="lm-ripple">${line('M-12,-14L-10,12M-3,-14L-3,13M6,-14L5,12M14,-14L12,11', '#d3ecf5', 2.4)}</g><ellipse cx="0" cy="16" rx="25" ry="8" fill="#e6f4fa" opacity=".8"/>`,
  ledge: `${shape('M-31,-14L-12,-18L14,-13L31,-16L29,6L10,9L-9,5L-29,8Z', '#9b948a', '#57524c', 2)}${shape('M-29,8L-9,5L10,9L29,6L28,14L9,18L-9,13L-28,16Z', '#57524c')}${line('M-22,-7L-8,-9M4,-5L18,-7', '#beb7ab', 1.6)}`,
  fungus: `${shade}${shape('M-5,20L-7,-6L7,-6L6,20Z', '#e2dbc8', '#857b66')}${shape('M-28,-4C-24,-32 24,-32 28,-4C14,2 -14,2 -28,-4Z', '#5d7fb0', '#2c4467', 2)}<g class="lm-glimmer">${disc(-13, -14, 4, '#bfe3f2')}${disc(2, -20, 3.4, '#bfe3f2')}${disc(14, -11, 4, '#bfe3f2')}</g>${box(14, 8, 5, 12, '#e2dbc8')}${shape('M7,9C9,-1 24,-1 26,9Z', '#6f92c2', '#2c4467')}`,
  stairs: `${box(-22, -18, 44, 38, '#55514c', 'stroke="#35322e" stroke-width="2"')}${[0, 1, 2, 3, 4].map((i) => box(-20, -16 + i * 7, 40, 5.4, ['#d6d0c4', '#bab4a8', '#9d978c', '#807a70', '#635e56'][i])).join('')}`,
  ladder: line('M-9,-24L-9,22M9,-24L9,22M-9,-16L9,-16M-9,-6L9,-6M-9,4L9,4M-9,14L9,14', '#8a6233', 4),
  pit: `<ellipse cx="0" cy="0" rx="29" ry="21" fill="#4c443c"/><ellipse cx="1" cy="3" rx="25" ry="16" fill="#0d0b0c"/>`,
  web: line('M-26,-22L26,20M26,-22L-26,20M0,-28L0,26M-30,0L30,0', '#e4e7ec', 1.3, 'opacity=".8"') + line('M-12,-10L0,-13L12,-10L14,0L12,9L0,12L-12,9L-14,0ZM-22,-18L0,-24L22,-18L26,0L22,16L0,22L-22,16L-26,0Z', '#e4e7ec', 1.3, 'opacity=".8"'),
  bones: disc(-6, -5, 8, '#e9e3d2', 'stroke="#8d8570" stroke-width="1.5"') + disc(-9, -5, 2, '#3a3530') + disc(-3, -5, 2, '#3a3530') + line('M-2,12L18,2M0,2L17,13', '#e9e3d2', 4.5),
  cage: `${shade}${box(-20, -22, 40, 42, '#2a2c31', 'fill-opacity=".45" stroke="#6d727b" stroke-width="3"')}${line('M-12,-22L-12,20M-4,-22L-4,20M4,-22L4,20M12,-22L12,20', '#8b919b', 2.6)}`,
  coffin: `${shade}${shape('M-9,-26L9,-26L16,-10L10,24L-10,24L-16,-10Z', '#7b5a3a', '#41290f', 2)}${line('M0,-18L0,6M-7,-10L7,-10', '#cdb079', 2.6)}`,
  grave: `${shade}${shape('M-12,16L-12,-10C-12,-24 12,-24 12,-10L12,16Z', '#9a968f', '#55524c', 2)}${line('M0,-14L0,2M-5,-8L5,-8', '#6b6862', 2.4)}`,
  cart: `${shade}${box(-26, -14, 46, 24, '#a0713f', 'rx="2" stroke="#5c3d1e" stroke-width="2"')}${line('M20,-2L32,-2', '#5c3d1e', 4)}${disc(-15, 12, 8, '#6d4a2c', 'stroke="#33210f" stroke-width="2.4"')}${disc(10, 12, 8, '#6d4a2c', 'stroke="#33210f" stroke-width="2.4"')}`,
  tent: `${shade}${shape('M-28,18L0,-26L28,18Z', '#c9a875', '#6d5129', 2)}${shape('M-8,18L0,-10L8,18Z', '#4e3a22')}${shape('M-28,18L0,-26L-12,18Z', '#b4905c')}`,
  boat: `${shape('M-30,-4C-16,-16 16,-16 31,0C16,16 -16,16 -30,4Z', '#8a5f35', '#47300f', 2)}${shape('M-22,-2C-12,-9 12,-9 21,0C12,9 -12,9 -22,2Z', '#b98a55')}${line('M-8,-9L-8,9M7,-9L7,9', '#6d4a2c', 4)}`,
  house: `${shade}${box(-24, -4, 48, 24, '#d9c7a1', 'stroke="#5b4630" stroke-width="2"')}${shape('M-30,-2L-16,-26L16,-26L30,-2Z', '#9c4f36', '#5b2c1c', 2)}${box(-5, 5, 10, 15, '#5b3d22')}${box(10, 3, 9, 8, '#f4d987', 'stroke="#5b4630" stroke-width="1.4"')}${box(12, -34, 7, 12, '#7d6a5c')}`,
  tower: `${shade}${box(-14, -18, 28, 38, '#a9a399', 'stroke="#4f4b46" stroke-width="2"')}${shape('M-18,-18L-18,-29L-11,-29L-11,-24L-4,-24L-4,-29L4,-29L4,-24L11,-24L11,-29L18,-29L18,-18Z', '#c0bab0', '#4f4b46', 2)}${box(-4, 6, 8, 14, '#4b3a28')}${box(-3, -10, 6, 9, '#f4d987')}`,
  cauldron: `${shade}${shape('M-18,-6C-20,16 20,16 18,-6Z', '#33363c', '#17191d', 2)}<ellipse cx="0" cy="-7" rx="18" ry="6" fill="#5fae58" stroke="#17191d" stroke-width="2"/>${disc(-5, -8, 2.6, '#c5ef9a', 'class="lm-glimmer"')}${disc(6, -6, 2, '#c5ef9a', 'class="lm-glimmer"')}`,
  anvil: `${shade}${shape('M-24,-12L20,-12L20,-4L8,0L8,8L14,16L-14,16L-8,8L-8,0C-16,0 -24,-6 -24,-12Z', '#565b64', '#25282d', 2)}`,
  crystal: `${shade}<g class="lm-glimmer">${shape('M-12,16L-17,-4L-10,-16L-3,-3L-2,16Z', '#7fc8e8', '#35708f')}${shape('M-3,16L-3,-12L5,-28L13,-10L10,16Z', '#a9e2f5', '#35708f')}</g>`,
  mushrooms: `${box(-9, 0, 6, 12, '#e9dfc6')}${shape('M-18,1C-16,-13 4,-13 6,1Z', '#b5473d', '#6a231c')}${box(7, 5, 5, 9, '#e9dfc6')}${shape('M0,6C2,-4 17,-4 19,6Z', '#c9624f', '#6a231c')}${disc(-8, -5, 2, '#fff')}${disc(-1, -3, 1.6, '#fff')}`,
  rune: `<g class="lm-glimmer">${disc(0, 0, 28, 'none', 'stroke="#b08cf0" stroke-width="2.4"')}${disc(0, 0, 20, 'none', 'stroke="#b08cf0" stroke-width="1.4" stroke-dasharray="4 5"')}${line('M0,-20L17,10L-17,10ZM0,20L-17,-10L17,-10Z', '#cfb6ff', 1.8)}</g>`,
  portal: `<g class="lm-turn">${disc(0, 0, 26, '#3a1e6b')}${line('M0,-24C18,-20 20,4 4,8C-8,10 -10,-4 0,-4', '#c79bff', 4)}${line('M0,24C-18,20 -20,-4 -4,-8', '#8f5ce0', 4)}</g>${disc(0, 0, 27, 'none', 'stroke="#e0c8ff" stroke-width="3"')}`,
  mirror: `<ellipse cx="0" cy="-2" rx="15" ry="22" fill="#b6d6e3" stroke="#a37c34" stroke-width="5"/>${line('M-5,-10L4,-17M-6,-2L7,-12', '#fff', 2)}`,
  lever: `${box(-11, 2, 22, 12, '#6d727b', 'rx="2" stroke="#33363c" stroke-width="2"')}${line('M0,4L10,-18', '#a37c34', 5)}${disc(10, -18, 5, '#b5473d')}`,
  banner: `${line('M-15,-22L15,-22', '#a37c34', 4)}${shape('M-12,-22L12,-22L12,14L0,6L-12,14Z', '#8d2f3c', '#56171f')}${disc(0, -8, 5, '#e3bd55')}`,
  horse: `${shade}${shape('M-22,8C-24,-10 -6,-10 6,-8L12,-22L22,-24L26,-14L18,-10C18,4 14,10 12,18L7,18L6,8L-10,8L-12,18L-17,18Z', '#8a6142', '#482e19', 2)}`,
  exit: shape('M-24,-8L4,-8L4,-20L28,0L4,20L4,8L-24,8Z', '#f4d987', '#6d5129', 2.4),
  trap: `${shape('M0,-24L24,18L-24,18Z', '#b5332a', '#5b120d', 2.6)}${line('M0,-9L0,5', '#fff', 5)}${disc(0, 12, 2.9, '#fff')}`,
  item: `<g class="lm-glimmer">${shape('M0,-24L6,-7L24,-6L10,5L15,22L0,12L-15,22L-10,5L-24,-6L-6,-7Z', '#f6cf57', '#7d5f1c', 2)}</g>`,
  check: disc(0, 0, 19, '#2b4a6f', 'stroke="#fff" stroke-width="2.4"') + shape('M0,-12L11,-5L11,6L0,12L-11,6L-11,-5Z', 'none', '#fff', 2.4),
  sound: disc(0, 0, 19, '#3d6b54', 'stroke="#fff" stroke-width="2.4"') + line('M-6,7L-6,-9L8,-11L8,4', '#fff', 2.6) + disc(-9, 7, 4, '#fff') + disc(5, 4, 4, '#fff'),
  party: `${shade}${line('M-10,20L-10,-28', '#5b3d22', 4)}${shape('M-10,-28C2,-34 10,-22 24,-28L24,-8C10,-2 2,-14 -10,-8Z', '#c5382c', '#6a150e', 2)}${disc(6, -18, 5, '#f6e2a0')}`,
  town: `${box(-22, -4, 16, 16, '#e6d6b2', 'stroke="#4b3a28" stroke-width="1.8"')}${shape('M-25,-4L-14,-16L-3,-4Z', '#a8523a', '#4b2012')}${box(2, -8, 18, 20, '#efe2c2', 'stroke="#4b3a28" stroke-width="1.8"')}${shape('M-1,-8L11,-23L23,-8Z', '#bb5f43', '#4b2012')}`,
  port: `${line('M0,-20L0,16M-9,-10L9,-10M-16,4C-14,18 14,18 16,4', '#12324b', 5)}${line('M0,-20L0,16M-9,-10L9,-10M-16,4C-14,18 14,18 16,4', '#f3ead3', 2.4)}${disc(0, -20, 4, '#f3ead3', 'stroke="#12324b" stroke-width="2"')}`,
  cave: shape('M-26,14C-26,-26 26,-26 26,14Z', '#77706a', '#3b3733', 2) + shape('M-13,14C-13,-9 13,-9 13,14Z', '#171416'),
  temple: shape('M-24,-8L0,-24L24,-8Z', '#e9e2cf', '#57503f', 2) + [-18, -6, 6, 15].map((x) => box(x, -7, 5, 17, '#dcd4bf', 'stroke="#57503f" stroke-width="1.2"')).join('') + box(-25, 10, 50, 5, '#c9c1ab', 'stroke="#57503f" stroke-width="1.4"'),
  ruin: box(-22, -12, 8, 26, '#aaa39a', 'stroke="#4f4b46" stroke-width="1.8"') + shape('M-6,14L-6,-20L0,-14L4,-22L4,14Z', '#bdb6ab', '#4f4b46', 1.8) + box(13, 0, 8, 14, '#9a938a', 'stroke="#4f4b46" stroke-width="1.8"'),
  camp: shape('M-20,14L0,-18L20,14Z', '#d3b27e', '#5b4322', 2) + shape('M-6,14L0,-3L6,14Z', '#3e2c17'),
  wood: crown(-10, 0, 12, '#3f6b3a', '#5a8f4e') + crown(9, 2, 12, '#3a6336', '#528448') + crown(0, -11, 12, '#4a7a42', '#6fa65d'),
};

/** What stands on the lands of a world, by the land: [drawing, how large]. */
export const RELIEF = {
  forest: ['wood'], mountain: ['peak', 'peak', 'hill'], swamp: ['reeds', 'pool'], coast: ['palm', 'hill'], underdark: ['stalagmite', 'peak'], urban: ['house', 'tower'], desert: ['dune', 'dune', 'cactus'],
  arctic: ['pine', 'peak'], grave: ['grave', 'ruin'], planar: ['crystal', 'rune'], plains: ['tuft', 'hill', 'bush'],
};
DRAWINGS.peak = `${shape('M-28,18L-4,-26L28,18Z', '#8b8177', '#4b443d', 2)}${shape('M-4,-26L6,-9L-1,-12L-7,-6L-12,-11Z', '#fbfbf7')}${shape('M-4,-26L28,18L6,18Z', '#000')}`.replace('fill="#000"', 'fill="#000" opacity=".16"');
DRAWINGS.hill = shape('M-28,12C-18,-12 2,-14 10,2C16,-6 24,-2 29,12Z', '#8aa55f', '#5b6f3c', 1.6);
