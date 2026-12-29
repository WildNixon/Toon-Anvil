/**
 * What the helper can be asked to do: one row for each work.
 *
 *   id       its name here, which a draft remembers
 *   job      the row of the catalogue (app/data/connector-capabilities.json). It says
 *            whether the words may leave this computer, and the server holds it to that
 *   rung     the rung it is for. Only 'here' and 'quick' are offered while a session runs
 *   when     (facts) -> how well it fits now, 0 for not at all. The three best are offered
 *   words    (facts) -> { title, leaves, from }: the offer, what leaves this computer when a
 *            service does it (after "Sends only"), and what the answer is made of
 *   needs    (facts) -> what the DM has to type for it first, or ''
 *   build    (facts) -> { system, prompt, maxTokens, temperature?, known?, about? }, or
 *            { refusal }. `known` is the text whose DCs, hit points and prices a draft may
 *            repeat: null is none of them. `about` goes with the draft, for put()
 *   wrong    (text) -> why an answer cannot be used, or ''
 *            In the facts `about` is that of the draft another one is asked for, else null:
 *            the other one is about the same thing, or is refused
 *   put      (draft, S) -> what Keep does: the words to say when it is kept. It throws
 *            what went wrong, and gives '' for "not now"
 *
 * The answer waits as a draft on the tab that `where` (facts) says, else on the one it was asked on.
 * A work whose drafts are the page's own, like the lines of a gap, has instead of `put`
 *
 *   lay      (text, made, ask, facts) -> how many of it could be used
 *
 * `book` is on a work that reads the DM's book. Until the switch for books is on (Settings, Helpers)
 * it is a work for 'here', whatever its rung.
 *
 * A long work asks several questions about a whole chapter or book, in the server (lots.js). It has
 * instead of `build`
 *
 *   work     (facts) -> what core/book-works.js makes of it, or null when there is nothing to ask
 *
 * `facts` are what helper.js says of this moment. In them `here` is true when a model on
 * this computer answers. Only then may a build() take anything off a page or a person.
 */

import { TABS, DRAFT_MOST, bare, draftAsk, draftsOf, keepLine, numbersOf, openGaps, wordsOf } from '../../core/screen.js';
import { changePart, isShownPage, newPage, partsOf, recapsIn } from '../../core/pages.js';
import { writePerson } from '../../core/campaign.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { THINGS } from '../../core/scene-things.js';
import { LONGEST, smoothAsk } from '../../core/recap.js';
import { lettersIn } from '../../core/providers.js';
import { cueTooLong } from '../../core/social.js';
import { chapterWork, holesWork, openIn as openAll, settledIn } from '../../core/book-works.js';
import { fitAsk, fitWords, fitWrong } from '../../core/fit.js';
import { ideaAsk, layIdea } from './screen-things.js';
import { fitHere, setFit } from './screen-main.js';
import { booksOut } from './screen-model.js';
import { layDrafts } from './screen-campaign.js';
import { cueNow, keepCue } from './social.js';
import * as gen from './generators.js';
import { dmTables } from './shared.js';

const nameOf = (page) => page?.name || 'the scene';
const PLAIN = 'Answer in plain words, in at most four short sentences, with no headings and no lists. ';
const NO_NUMBERS = 'Name no Difficulty Class, no hit points and no price: the game master has those already.';

/** Kept with the scene it was asked at, among the DM's own lines, or with no scene as a page of the DM's own. */
async function toScene(draft, S) {
  const page = S.pages.find((p) => p.id === draft.scene);
  if (!page) {
    const { record } = await db.add('pages', { ...newPage({ campaignId: S.campaign?.id || null, name: (draft.made.words || 'From the helper').slice(0, 80), text: draft.text }), id: `pg-${draft.id}` });
    S.put(record);
    return 'It is a page of yours in the World book now, hidden from players';
  }
  const tab = ['combat', 'out', 'talk'].includes(draft.tab) ? draft.tab : 'out';
  await S.write(page, (now) => keepLine(now, { id: draft.id, tab, kind: 'own', when: '', text: draft.text, by: 'ai' }));
  return `Kept with ${nameOf(page)}, on ${TABS[tab]}`;
}

/* ---- a rule ---- */

/** The rule the words are about, as the free rules have it: the longest name that stands in them. */
export function ruleIn(typed, glossary) {
  const words = ` ${String(typed || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()} `;
  const plain = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const fits = glossary.filter((g) => words.includes(` ${plain(g.name)} `));
  if (fits.length) return fits.sort((a, b) => b.name.length - a.name.length)[0];
  const near = glossary.filter((g) => words.trim().length > 3 && plain(g.name).includes(words.trim()));
  return near.length === 1 ? near[0] : null;
}
/** A condition that somebody in the fight has. The turn it is comes first. */
const onThem = (f) => [f.turn, ...f.fighters].filter(Boolean).flatMap((c) => c.conditions || []).map((c) => String(c)).map((c) => ruleIn(c, f.S.ctx.glossary)).find(Boolean) || null;

/* ---- an idea for the scene ---- */

const idea = (kind, tab, title) => ({
  id: `idea-${kind}`, job: 'dm_scene_idea', rung: 'steady',
  when: (f) => (!f.scene || f.run ? 0 : f.tab === tab ? 7 : f.tab === 'campaign' ? 3 : f.tab === 'main' ? 2 : 0),
  words: () => ({ title, leaves: kind === 'map' ? 'your words and the party\'s level' : 'your words, the level, book names', from: 'your few words' }),
  needs: (f) => (f.here ? '' : `What ${THINGS[kind]}? A few words`),
  build: (f) => ({ ...ideaAsk(f.S, kind, { here: f.here, typed: f.typed, seed: f.seed }), maxTokens: 700, temperature: 0.7, known: null }),
  lay: (text, made, ask, f) => layIdea(f.S, f.scene, kind, ask.book, text, made, { here: f.here, old: f.old }),
  where: () => tab,
});

/** The scenes of the chapter it is about, and its first page: the one the DM pressed, or the one played next. */
const chapterIn = (f) => f.scenes || f.S.chapter?.scenes || [];
const bookIn = (f) => f.scenes || f.S.scenes;
const topIn = (f) => (f.scenes ? { name: f.name } : f.S.chapter?.top);

export const OFFERS = [
  {
    // The pages of a book, so only a model on this computer does it, until the DM lets books out.
    id: 'fill', job: 'dm_screen_draft', rung: 'steady', book: true, form: 'scene',
    when: (f) => (!f.run && f.open.length ? 9 : 0),
    words: (f) => ({ title: f.open.length > DRAFT_MOST ? `Fill ${DRAFT_MOST} of the ${f.open.length} open things here` : `Fill the ${f.open.length === 1 ? 'open thing' : `${f.open.length} open things`} here`, leaves: 'this scene of your book', from: nameOf(f.scene) }),
    build: (f) => {
      const all = openGaps(f.scene);
      const gaps = (f.only ? all.filter((g) => g.id === f.only) : f.open).slice(0, DRAFT_MOST);
      if (!gaps.length) return { refusal: 'Nothing is open there any more.' };
      return { ...draftAsk(f.scene, gaps, { level: f.S.level, about: f.S.root?.name || f.S.campaign?.name || '', form: true }), maxTokens: 1000, temperature: 0.7, known: numbersOf(f.scene, f.S.level) };
    },
    lay: (text, made, ask, f) => layDrafts(f.S, f.scene, ask.gaps, text, made),
    where: (f) => (f.only ? f.tab : f.open[0]?.tab),
  },
  {
    id: 'chapter', job: 'dm_chapter_draft', rung: 'steady', book: true, long: true,
    when: (f) => { if (f.run || f.session) return 0; const n = openAll(chapterIn(f)).length; return n > f.open.length ? (f.tab === 'campaign' ? 6 : f.tab === 'main' ? 4 : 1) : 0; },
    words: (f) => { const n = openAll(chapterIn(f)).length; return { title: `Fill the ${n} open thing${n === 1 ? '' : 's'} in this chapter`, leaves: 'this chapter of your book', from: 'the chapter' }; },
    work: (f) => chapterWork(chapterIn(f), { level: f.S.level, name: topIn(f)?.name || 'the chapter', campaign: f.S.campaign?.id || '' }),
  },
  {
    id: 'holes', job: 'dm_book_holes', rung: 'deep', book: true, long: true,
    when: (f) => (f.run || f.session || f.S.scenes.length < 2 ? 0 : f.tab === 'campaign' ? 5 : f.tab === 'main' ? 1.5 : 0),
    words: (f) => ({ title: 'Read the whole book for holes', leaves: `every scene of the book${settledIn(bookIn(f)).length ? ', with the lines you kept in them, your own too,' : ''}`, from: 'the book' }),
    work: (f) => holesWork(bookIn(f), { name: f.name || f.S.root?.name || f.S.campaign?.name || 'the book', campaign: f.S.campaign?.id || '' }),
  },
  {
    // The app works out how many. The model only says why, in the scene.
    id: 'fit', job: 'dm_fit_fight', rung: 'steady', book: true, where: () => 'combat',
    when: (f) => (!f.run && f.tab === 'combat' && f.scene && fitHere(f.S) ? 8.5 : 0),
    words: () => ({ title: 'Fit this fight to the party', leaves: 'this scene of your book', from: 'the scene, and the app\'s own sums' }),
    build: (f) => {
      const fit = f.scene && fitHere(f.S);
      if (!fit) return { refusal: 'This fight fits the party already, or their number cannot make it fit.' };
      return { ...fitAsk(f.scene, wordsOf(f.scene), fit), maxTokens: 300, temperature: 0.7, known: null, before: fitWords(fit), about: { scene: f.scene.id, foes: fit.foes, counts: fit.counts } };
    },
    wrong: fitWrong,
    put: async (draft, S) => {
      const page = S.pages.find((p) => p.id === draft.about.scene);
      if (!page) throw new Error('That scene is gone.');
      const now = S.scene?.id === page.id ? fitHere(S) : null;
      if (!now || JSON.stringify(now.foes) !== JSON.stringify(draft.about.foes)) throw new Error('The fight or the party has changed since, so these numbers fit no more. Ask for another.');
      await setFit(S, page, draft.about.counts, { id: draft.id, tab: 'combat', kind: 'own', when: '', text: draft.text.split('\n').slice(1).join(' '), by: 'ai' });
      return 'The fight has the new numbers, and the line is on Combat';
    },
  },
  {
    id: 'recap', job: 'session_recap', rung: 'here', where: () => 'main',
    when: (f) => (!f.session && f.recap ? (f.tab === 'main' || f.step === 'wind-down' ? 10 : f.tab === 'campaign' ? 6 : 0) : 0),
    words: (f) => ({ title: `Smooth the recap of night ${f.recap.night}`, leaves: 'the recap. You read it first', from: `the recap of night ${f.recap.night}` }),
    // These are the DM's own words: read once more, before they go to a service.
    always: true,
    build: (f) => (!f.recap || (f.about && f.about.page !== f.recap.page.id) ? { refusal: 'There is no recap to smooth any more.' } : lettersIn(f.recap.text) > LONGEST ? { refusal: 'This recap is too long to smooth in one go. Make it shorter first.' } : { ...smoothAsk(f.recap.text), known: f.recap.text, about: { page: f.recap.page.id, part: f.recap.part, was: f.recap.text } }),
    put: async (draft, S) => {
      // As it is saved now: it can have been shown or changed since, also from another device.
      const page = await db.get('pages', draft.about.page);
      if (!page) throw new Error('That recap is gone. Copy the words if you want them.');
      const shown = isShownPage(page);
      const ask = [shown && 'The players can read this recap now, and would read these words at once.',
        partsOf(page).find((p) => p.id === draft.about.part)?.text !== draft.about.was && 'The recap was changed since this was written.'].filter(Boolean);
      if (ask.length && !window.confirm(`${ask.join(' ')} Put this in its place?`)) return '';
      S.put(await changePart(page, draft.about.part, { text: draft.text }));
      return shown ? 'It is in the recap now, and the players can read it.' : 'It is in the recap now. Only you can read it until you show it.';
    },
  },
  {
    // It has how a person feels and what was said, so it stays here.
    id: 'cue', job: 'social_cue', rung: 'here', where: () => 'talk',
    when: (f) => (f.cue ? (f.tab === 'talk' ? 9 : f.tab === 'main' ? 3 : 0) : 0),
    words: (f) => ({ title: `Say it another way: ${f.cue.name}`, leaves: '', from: `how ${f.cue.name} feels and what they do now` }),
    build: (f) => (f.about && (f.cue?.at.key !== f.about.key || f.cue.at.move !== f.about.move) ? { refusal: 'The talk has gone on since.' } : f.cue ? { ...f.cue.ask, known: null, about: f.cue.at } : { refusal: 'The talk is over.' }),
    wrong: (text) => (cueTooLong(text) ? 'It wrote more than a line, so it was thrown away.' : ''),
    put: async (draft) => { if (!await keepCue(draft.about, draft.text)) throw new Error('The talk has gone on, so this has no place in it any more.'); return 'It stands in the talk now'; },
  },
  {
    id: 'rule', job: 'rule_words', rung: 'quick',
    when: (f) => (f.tab === 'combat' ? (onThem(f) ? 8 : f.session ? 6 : 2) : f.tab === 'campaign' ? 1 : 4),
    words: (f) => { const on = !f.typed && onThem(f); return { title: on ? `What ${on.name} means` : 'A rule in plain words', leaves: 'the rule', from: 'the free rules' }; },
    needs: (f) => (f.about?.rule || onThem(f) ? '' : 'Which rule? For example: grappling'),
    build: (f) => {
      const rule = f.about?.rule ? f.S.ctx.glossary.find((g) => g.name === f.about.rule) : f.typed ? ruleIn(f.typed, f.S.ctx.glossary) : onThem(f);
      if (!rule) return { refusal: 'The free rules the app has know no rule by that name. Find looks through all of them.' };
      const text = bare(rule.text);
      return { from: `${rule.name}, in the free rules`, known: text, about: { rule: rule.name }, maxTokens: 220, temperature: 0.4,
        system: 'You say a rule of a tabletop game in plain words, for a game master in the middle of play. Use at most three short sentences. '
          + 'Say only what the text says. Add nothing, leave out no number that matters, and change none.', prompt: `THE RULE: ${rule.name}\n${text.slice(0, 6000)}` };
    },
    put: (draft, S) => toScene({ ...draft, text: `${draft.about.rule}: ${draft.text}` }, S),
  },
  {
    id: 'npc', job: 'npc_voice', rung: 'quick', where: () => 'talk',
    when: (f) => ({ talk: 6, out: 5, main: 3, campaign: 2 }[f.tab] || 1),
    words: () => ({ title: 'Somebody new, with a voice', leaves: 'a rolled person', from: 'a person the app rolled' }),
    build: async (f) => {
      const who = await rolled(f.seed);
      return { maxTokens: 220, known: null, about: { name: who.name, want: who.want },
        system: 'You write short, concrete NPC descriptions for a tabletop game master. No rules, no dice, no stat blocks.',
        prompt: `An NPC called ${who.name}. They are ${who.trait}. They want ${who.want}. Their secret: ${who.secret}. `
          + 'Write two short lines describing how they look and carry themselves, then one line of dialogue they might open with. Do not mention the secret outright.' };
    },
    put: async (draft, S) => {
      await writePerson({ name: draft.about.name, want: draft.about.want, note: draft.about.note || draft.text.replace(/\s+/g, ' ').trim() });
      live.wake('npcs');      // our own saves come over no wire: the open screen reads it again
      return `${draft.about.name} is in People now, hidden from the players`;
    },
  },
  idea('foe', 'combat', 'A monster for this scene'),
  idea('item', 'out', 'A magic item to find here'),
  idea('map', 'out', 'A map of this place'),
  {
    // The box in the card. It is always there, so it is no offer of its own.
    id: 'ask', job: 'dm_ask', rung: 'quick', when: () => 0,
    words: (f) => ({ title: 'Your question', leaves: 'what you type', from: f.here && f.scene ? `your question and ${nameOf(f.scene)}` : 'your question' }),
    needs: () => 'Ask anything, short',
    build: (f) => ({ maxTokens: 350, temperature: 0.8, known: `${f.typed}\n${numbersOf(f.here ? f.scene : null, f.S.level)}`,
      system: `You help a Dungeon Master of a fantasy tabletop game. ${PLAIN}${NO_NUMBERS}${f.here && f.scene ? ' Do not contradict the scene.' : ''}`,
      prompt: f.here && f.scene ? `THE SCENE: ${nameOf(f.scene)}\n${wordsOf(f.scene)}\n\nTHE QUESTION: ${f.typed}` : f.typed }),
    put: toScene,
  },
];
/** The rung of a work at this moment: a book stays here until the DM lets it out. */
export const rungOf = (o) => (o.book && !booksOut() ? 'here' : o.rung);
export const offerOf = (id) => OFFERS.find((o) => o.id === id) || null;

/** Those that fit this moment, the best first. */
export const offersFor = (facts) => OFFERS.map((o, i) => [o.when(facts), i, o]).filter(([n]) => n > 0).sort((a, b) => b[0] - a[0] || a[1] - b[1]).map(([, , o]) => o);

/** Fast enough for the middle of play. */
export const isFast = (rung) => ['here', 'quick'].includes(rung);

/** Somebody off the app's own lists. The same seed gives the same one. */
export async function rolled(seed) {
  const tables = await dmTables();
  if (!tables) throw new Error('The app\'s lists of people could not be read. Load the page again.');
  return gen.npc(tables, seed);
}

/** The open gaps of a scene that have no draft yet. */
export const openIn = (S) => (S.scene ? S.gaps.filter((g) => !draftsOf(S.scene).some((d) => d.id === g.id)) : []);

/** The last recap that was written and is not shown to the players yet, or null. */
export function recapHere(S) {
  const page = recapsIn(S.pages)[0];
  const part = page && !isShownPage(page) ? partsOf(page)[0] : null;
  return part?.text.trim() ? { page, part: part.id, text: part.text, night: page.night } : null;
}

