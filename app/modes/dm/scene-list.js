/**
 * The way through the evening: the scene and its fight as one switch at the top
 * of every tab, what comes when the fight is over, and the list of all scenes,
 * where the DM says which short ones go together (core/screen.js, joinShort).
 */

import { el } from '../../core/store.js';
import { chapterOf, linesOf, opensOn, sceneOf, setJoins } from '../../core/screen.js';
import { askSheet } from '../../ui/kit.js';
import { doneScene } from '../../ui/life-row.js';
import { state as fight } from './runner.js';
import { fightHands, foesWaiting } from './screen-main.js';
import { btn, fine } from './screen-parts.js';

const KIND = { fight: 'a fight', road: 'on the road', talk: 'a talk' };
/** The tab a scene is played on when its fight is not. */
const quiet = (page) => { const at = opensOn(page); return ['combat', 'main'].includes(at) ? 'out' : at; };
const over = (S) => Boolean(S.scene) && !fight.combatants.length && doneScene(null) === S.scene.id;

/** "The scene" and "The fight": where they stand, and one press to go there. */
export function sceneSwitch(S) {
  if (!S.scene) return null;
  const wait = foesWaiting(S).reduce((n, f) => n + f.n, 0);
  const foes = fight.combatants.some((c) => c.side !== 'ally');
  const says = fight.started ? `round ${fight.round}` : foes ? 'ready to begin' : over(S) ? 'over' : wait ? `${wait} ${wait === 1 ? 'foe waits' : 'foes wait'}` : 'none here';
  const tab = S.tab;
  const side = (on, words, more, run, keep, title) => el('button', { type: 'button', 'aria-pressed': String(on), 'data-keep': keep, title, onClick: run }, el('strong', {}, words), more ? el('small', {}, ` ${more}`) : null);
  return el('div', { class: 'scr-switch', role: 'group', 'aria-label': 'The scene and its fight' },
    side(['out', 'talk'].includes(tab), 'Scene', '', () => S.go(quiet(S.scene)), 'scr:to:scene', 'What is said, asked and found in this scene'),
    side(tab === 'combat', 'Fight', says, () => (!fight.started && !foes && wait && !over(S) ? fightHands(S).foes() : S.go('combat')), 'scr:to:fight',
      wait && !foes && !fight.started ? 'Bring the foes of this scene in' : 'The fight'));
}

/** On Combat, when the fight of the scene is over: back to it, or on to the next. */
export function afterFight(S) {
  if (!S.run || S.tab !== 'combat' || !over(S)) return null;
  const next = S.scenes[S.scenes.indexOf(S.scene) + 1];
  return el('section', { class: 'panel rivets scr-after', 'aria-label': 'After the fight' }, el('p', {}, el('strong', {}, 'The fight is over. '), 'Where does it go?'),
    el('div', { class: 'btnrow' }, btn(`Back to ${S.scene.name || 'the scene'}`, () => S.go(quiet(S.scene)), { kind: 'small', keep: 'scr:after:back' }),
      next ? btn(`On to ${next.name || 'the next scene'}`, () => S.pickScene(next.id), { keep: 'scr:after:next' }) : null));
}

/** Every scene by its chapter, the short ones under the one they are in. */
export function openScenes(S) {
  return askSheet('All the scenes', (close) => {
    const host = el('div', { class: 'scene-list' });
    const paint = () => {
      const now = S.fresh();
      const join = (id, joins) => async () => { const page = now.pages.find((p) => p.id === id); if (await S.act(() => S.write(page, (x) => setJoins(x, joins)))) paint(); };
      const tops = [...new Set(now.scenes.map((p) => chapterOf(now.scenes, p.id)))];
      const row = (p) => {
        const kept = linesOf(now.pages.find((x) => x.id === p.id)).length;
        const above = p !== now.scenes[0];
        return el('li', { 'data-scene': p.id }, el('div', { class: 'scene-row' }, el('button', { type: 'button', class: 'book-link grow', 'aria-current': p.id === now.scene?.id ? 'true' : null, 'data-keep': `scenes:go:${p.id}`, onClick: () => { close(true); S.pickScene(p.id); } }, p.name || 'No name'),
          KIND[sceneOf(p).kind] ? el('span', { class: 'chip' }, KIND[sceneOf(p).kind]) : null,
          above ? btn('Put in with the one above', join(p.id, true), { name: `Put ${p.name || 'No name'} in with the scene above it`, keep: `scenes:in:${p.id}`, off: kept > 0 || Boolean(p.joined) }) : null),
        p.joined ? el('ul', {}, p.joined.map((x) => el('li', { class: 'scene-row' }, el('span', { class: 'grow muted' }, x.name || 'No name'), btn('A scene of its own', join(x.id, false), { name: `Make ${x.name || 'No name'} a scene of its own`, keep: `scenes:out:${x.id}` })))) : null);
      };
      host.replaceChildren(fine('A short heading with nothing in it to play is put in with the scene above it. You can say otherwise here. The pages of the book stay as they are.'),
        ...tops.flatMap((top) => { const inside = now.scenes.filter((p) => chapterOf(now.scenes, p.id) === top); return [el('h4', {}, top?.name || 'No name'), el('ul', {}, inside.map(row))]; }));
    };
    paint();
    return [host];
  }, 'Close');
}

/** Said once of an adventure: what was put together. */
export function joinedNotice(S) {
  const n = S.scenes.reduce((sum, p) => sum + (p.joined?.length || 0), 0);
  if (!n || !S.root || S.campaign?.screen?.joinsSeen === S.root.id || !['main', 'out'].includes(S.tab)) return null;
  const seen = () => S.save((c) => { c.screen = { ...(c.screen || {}), joinsSeen: S.root.id }; });
  return el('section', { class: 'panel rivets scr-held', 'aria-label': 'Short scenes' }, el('p', {}, el('strong', {}, `${n} short heading${n === 1 ? '' : 's'} `), `of ${S.root.name || 'the adventure'} ${n === 1 ? 'is' : 'are'} put in with the scene above, so there are ${S.scenes.length} scenes to go through.`),
    el('div', { class: 'btnrow' }, btn('Look at the list', () => { seen(); openScenes(S); }, { kind: 'small', keep: 'scr:joins:look' }), btn('Fine', () => seen(), { keep: 'scr:joins:fine' })));
}
