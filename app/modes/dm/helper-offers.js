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
 * A work whose answer is a form, or is several drafts, has also
 *
 *   read     (text, ask, facts) -> [{ text, title?, about? }], a draft for each, or why it cannot be used.
 *            With `many` each is kept or thrown away by itself, and there is no other one of a single line
 *   says     (draft, S) -> what Keep would do as things are now, or null when it cannot any more
 *   kinds    { id: [its button] }: one press for each, with a few words typed beside them if the DM likes.
 *            The facts have the `kind`. The app has a list of its own for each of them (generators.js, small())
 *
 * A work with `own` is done by the app itself, with no model: `own(facts)` -> { text, about, from } or { refusal }.
 * It has no job and no rung.
 *
 * `book` is on a work that reads the DM's book. Until the switch for books is on (Settings, Helpers)
 * it is a work for 'here', whatever its rung.
 *
 * `record` is on one that reads the record of the evenings beside the book: it needs the switch for recaps too.
 *
 * With `scene` the page of the open scene may go along, so nothing out of it is taken to show how the book is
 * written (voice.js). `manner` (facts) -> more for that, as voiceFor() in core/book-voice.js takes it.
 *
 * A long work asks several questions about a whole chapter or book, in the server (lots.js). It has
 * instead of `build`
 *
 *   work     (facts) -> what core/book-works.js or core/campaign-works.js makes of it, also later, or null or
 *            { refusal } when there is nothing to ask
 *
 * `facts` are what helper.js says of this moment. In them `here` is true when a model on
 * this computer answers. Only then may a build() take anything off a page or a person.
 */

import { TABS, DRAFT_MOST, bare, draftAsk, draftsOf, keepLine, numbersOf, openGaps, wordsOf } from '../../core/screen.js';
import { changePart, isShownPage, newPage, partsOf, recapsIn } from '../../core/pages.js';
import { changeCampaign, writePerson } from '../../core/campaign.js';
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
import { booksOut, recapsOut } from './screen-model.js';
import { layDrafts } from './screen-campaign.js';
import { CRIES, SMALL, changeable, changedAsk, changesFrom, foeAsk, foeNext, foePicked, isFree, nextUp, smallAsk, smallWrong, waysAsk, waysFrom } from '../../core/play-works.js';
import { QUICK_FOES } from '../../core/fight.js';
import { CONDITIONS } from '../../core/rules2024.js';
import { CLASSES, classOf } from '../../ui/classes.js';
import { CUT_RECORD, askedAbout, eveningsOf, keepChange, leftOpen, nightNow, openNow, recordOf, says, toSheet } from './after.js';
import { MOST_FATES, checkWork, fatesAsk, fatesFrom, fatesWanted, layFates, wordWanted } from '../../core/campaign-works.js';
import { endOf } from '../../core/life.js';
import { readWorld } from '../../core/ties.js';
import { cueNow, keepCue } from './social.js';
import { textsHere } from './voice.js';
import { statOf } from './fightdesk.js';
import { questsOf } from './quests.js';
import { noteFor, state as fight } from './runner.js';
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

/* ---- the moment in play ---- */

const inFight = (f) => Boolean(f.turn) && ['combat', 'main'].includes(f.tab);
const playing = (f) => Boolean(f.session || f.run);
const onRoad = (f) => playing(f) && !inFight(f) && (f.tab === 'out' || (f.tab === 'main' && !f.cue));
/** What the person on the stage says next, when a model here can say it: how they feel stays on this computer. */
const talksNow = (f) => Boolean(f.cue) && f.can('social_cue');

/* ---- what a foe does next: one work for the free rules, one for the DM's own ---- */

const foe = (id, job, free, more) => ({
  id, job, rung: 'quick', form: 'foe', where: () => 'combat', ...more,
  when: (f) => (inFight(f) && f.foe && f.foe.free === free ? 10 : 0),
  words: (f) => ({ title: `What ${f.foe?.c.name || 'this foe'} does next`, leaves: `${free ? 'the foe\'s free rules' : 'the foe\'s stat block'}, who is hurt, no names`, from: 'its stat block and the fight as it stands' }),
  build: (f) => {
    if (!f.foe || (f.about && (f.about.fight !== fight.fightId || f.foe.c.id !== f.about.id))) return { refusal: 'The fight has gone on since.' };
    const ask = foeAsk(f.foe.c, f.foe.stat, { combatants: f.fighters, round: fight.round, known: CONDITIONS,
      classOf: (c) => CLASSES[classOf(f.all.find((h) => h.id === c.characterId))]?.name || '' });
    return ask ? { ...ask, about: { id: f.foe.c.id, fight: fight.fightId } } : { refusal: 'This foe has no action in its stat block to pick from.' };
  },
  read: (text, ask) => { const got = foePicked(text, ask); return got ? [{ text: `${got.act.name}${got.act.bonus ? ' (bonus action)' : ''}: ${got.why}` }] : 'It named no action this foe has, so it was thrown away.'; },
  put: async (draft) => {
    const said = await noteFor(draft.about.fight, draft.about.id, `Do next: ${draft.text}`);
    if (said === null) return '';      // it says itself that the fight could not be read, and the draft stays
    if (!said) throw new Error('That fight or that foe is gone.');
    return said === 'now' ? 'It stands with the notes of this turn' : 'It stands at the top of the fight when their turn comes';
  },
});

/* ---- three ways on: the DM's words alone, or the book's scene beside them ---- */

const ways = (id, job, out, more) => ({
  id, job, rung: 'steady', form: 'ways', many: true, scene: true, ...more,
  when: (f) => (booksOut() !== out || !playing(f) || inFight(f) ? 0 : f.tab === 'out' ? 6 : f.tab === 'main' ? 5 : f.tab === 'talk' ? 2 : 0),
  words: (f) => ({ title: 'Three ways on', leaves: out ? 'what you type and this scene of your book' : 'what you type', from: (out || f.here) && f.scene ? `your words and ${nameOf(f.scene)}` : 'your words' }),
  needs: () => 'What did they do that nobody planned?',
  build: (f) => waysAsk(f.typed, { page: out || f.here ? f.scene : null, level: f.S.level }),
  read: (text, ask, f) => { const all = waysFrom(text); return all.length ? all.map((t, i) => ({ title: `Way ${i + 1} of ${all.length}`, text: t, about: { did: f.typed } })) : 'It gave no way on that could be used.'; },
  put: async (draft, S) => {
    const page = S.pages.find((p) => p.id === draft.scene);
    if (!page) return toScene({ ...draft, made: { ...draft.made, words: draft.about.did } }, S);
    const tab = draft.tab === 'talk' ? 'talk' : 'out';
    await S.write(page, (now) => keepLine(now, { id: draft.id, tab, kind: 'if', when: draft.about.did, text: draft.text, by: 'ai' }));
    return `Kept with ${nameOf(page)}, on ${TABS[tab]}`;
  },
});

/* ---- an idea for the scene ---- */

const idea = (kind, tab, title) => ({
  id: `idea-${kind}`, job: 'dm_scene_idea', rung: 'steady', scene: true,
  when: (f) => (!f.scene || f.run ? 0 : f.session ? 1.5 : f.tab === tab ? 7 : f.tab === 'campaign' ? 3 : f.tab === 'main' ? 2 : 0),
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

/** After an evening it is among the first, until it was asked. Later it is behind the others. */
const afterwards = (f, work, first) => (playing(f) || !f.after || !['main', 'campaign'].includes(f.tab) ? 0 : f.after.fresh && !f.after.done(work) ? first : 1.2);

/* ---- the field on Out of combat: the DM's words alone, or the scene beside them when a service may read the books ---- */

const tellOffer = (id, job, book) => {
  const reads = (f) => book || f.here;
  return {
    // What the DM tells the players, of the place or of a check that was made (tell.js). Asked from the tab, so it is no offer of the card.
    id, job, book, rung: 'quick', scene: true, when: () => 0,
    words: (f) => ({ title: 'A description for the players', leaves: book ? 'what it is of and this scene of your book' : 'what it is of', from: reads(f) && f.scene ? `what it is of and ${nameOf(f.scene)}` : 'what it is of' }),
    needs: () => 'What to describe, short',
    build: (f) => ({ maxTokens: 160, temperature: 0.8, known: `${f.typed}\n${numbersOf(reads(f) ? f.scene : null, f.S.level)}`, about: f.about || null,
      system: `You write what a Dungeon Master of a fantasy tabletop game tells the players. Speak to the characters as "you". Two or three short sentences, under 280 characters, with no headings and no lists. Only what they can see, hear, smell or find out: nothing they could not know, and nothing they decide or feel. ${NO_NUMBERS}${reads(f) && f.scene ? ' Do not contradict the scene.' : ''}`,
      prompt: reads(f) && f.scene ? `THE SCENE: ${nameOf(f.scene)}\n${wordsOf(f.scene)}\n\nDESCRIBE: ${f.typed}` : `DESCRIBE: ${f.typed}` }),
    put: async (draft, S) => {
      const page = S.pages.find((p) => p.id === draft.scene);
      if (!page) return toScene(draft, S);
      await S.write(page, (now) => keepLine(now, { id: draft.about?.line || draft.id, tab: 'out', kind: 'tell', when: draft.about?.when || draft.typed, text: draft.text, by: 'ai' }));
      return draft.about?.line ? `It stands with ${draft.about.when} now` : 'It stands under "Tell the players" now';
    },
  };
};

const askOffer = (id, job, book) => {
  const reads = (f) => book || f.here;
  return {
    // The box in the card. It is always there, so it is no offer of its own.
    id, job, book, rung: 'quick', scene: true, when: () => 0,
    words: (f) => ({ title: 'Your question', leaves: book ? 'what you type and this scene of your book' : 'what you type', from: reads(f) && f.scene ? `your question and ${nameOf(f.scene)}` : 'your question' }),
    needs: () => 'Ask anything, short',
    build: (f) => ({ maxTokens: 350, temperature: 0.8, known: `${f.typed}\n${numbersOf(reads(f) ? f.scene : null, f.S.level)}`,
      system: `You help a Dungeon Master of a fantasy tabletop game. ${PLAIN}${NO_NUMBERS}${reads(f) && f.scene ? ' Do not contradict the scene.' : ''}`,
      prompt: reads(f) && f.scene ? `THE SCENE: ${nameOf(f.scene)}\n${wordsOf(f.scene)}\n\nTHE QUESTION: ${f.typed}` : f.typed }),
    put: toScene,
  };
};

export const OFFERS = [
  {
    // The pages of a book, so only a model on this computer does it, until the DM lets books out.
    id: 'fill', job: 'dm_screen_draft', rung: 'steady', book: true, form: 'scene', scene: true,
    // While a session runs it is behind what the table waits for.
    when: (f) => (f.run || !f.open.length ? 0 : f.session ? 3 : 9),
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
    when: (f) => (!f.run && !f.turn && f.tab === 'combat' && f.scene && fitHere(f.S) ? 8.5 : 0),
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
    // Lines of that very person, out of all of the book.
    manner: (f) => ({ person: f.cue?.name || '', texts: textsHere(f.S) }),
    // With `npc` it is one offer: what the one on the stage says next, or else somebody new.
    when: (f) => (!talksNow(f) || inFight(f) ? 0 : f.tab === 'talk' ? 9 : f.tab === 'main' ? 7 : 0),
    words: (f) => ({ title: `What ${f.cue?.name || 'this person'} says next`, leaves: '', from: `how ${f.cue.name} feels and what they do now` }),
    build: (f) => (f.about && (f.cue?.at.key !== f.about.key || f.cue.at.move !== f.about.move) ? { refusal: 'The talk has gone on since.' } : f.cue ? { ...f.cue.ask, known: null, about: f.cue.at } : { refusal: 'The talk is over.' }),
    wrong: (text) => (cueTooLong(text) ? 'It wrote more than a line, so it was thrown away.' : ''),
    put: async (draft) => { if (!await keepCue(draft.about, draft.text)) throw new Error('The talk has gone on, so this has no place in it any more.'); return 'It stands in the talk now'; },
  },
  {
    id: 'rule', job: 'rule_words', rung: 'quick',
    when: (f) => (f.tab === 'combat' || inFight(f) ? (onThem(f) ? 8 : f.session ? 6 : 2) : f.tab === 'campaign' ? 1 : 4),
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
    when: (f) => (inFight(f) || (f.tab === 'talk' && talksNow(f)) ? 0 : onRoad(f) ? 5 : { talk: 6, out: 5, main: 3, campaign: 2 }[f.tab] || 1),
    words: (f) => ({ title: onRoad(f) ? 'Somebody they meet here' : 'Somebody new, with a voice', leaves: 'a rolled person', from: 'a person the app rolled' }),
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
  foe('foe', 'foe_turn', true),
  foe('foe-own', 'foe_turn_own', false, { book: true }),
  {
    id: 'cry', job: 'small_things', rung: 'quick', kinds: CRIES, where: () => 'combat',
    when: (f) => (inFight(f) ? 5.5 : f.tab === 'combat' ? 1 : 0),
    words: (f) => ({ title: 'A cry or a taunt', leaves: `the kind, your few words${f.foe?.free ? ' and the foe\'s kind' : ''}`, from: 'the kind and your few words' }),
    build: (f) => { const kind = f.kind || f.about?.kind; return { ...smallAsk(kind, { flavour: f.typed, by: f.foe?.free ? f.foe.stat.name : '' }), known: null, about: { kind } }; },
    wrong: smallWrong,
    put: toScene,
  },
  {
    id: 'small', job: 'small_things', rung: 'quick', kinds: SMALL,
    when: (f) => (inFight(f) || f.tab === 'combat' ? 0 : onRoad(f) ? 4.5 : f.tab === 'talk' ? 5 : f.tab === 'out' ? 2 : 1),
    words: () => ({ title: 'A name, a rumour or a shop sign', leaves: 'the kind and your few words', from: 'the kind and your few words' }),
    build: (f) => { const kind = f.kind || f.about?.kind; return { ...smallAsk(kind, { flavour: f.typed }), known: null, about: { kind } }; },
    wrong: smallWrong,
    put: toScene,
  },
  ways('ways', 'three_ways', false),
  ways('ways-book', 'three_ways_book', true, { book: true }),
  {
    // The record of the evening is the DM's own words: the switch for recaps counts for it, and it is read first.
    id: 'changed', job: 'what_changed', rung: 'here', form: 'changes', many: true, always: true, where: () => 'campaign',
    when: (f) => afterwards(f, 'changed', 9.5),
    words: (f) => ({ title: `What changed in session ${f.after?.n || ''}`.trim(), leaves: 'the record of the evening, and the names of your open clocks, quests and steps. You read it first', from: 'the record of the evening' }),
    build: async (f) => {
      const night = await nightNow(f.S.campaign);
      if (!night) return { refusal: 'There is no evening to read, or it is not over yet.' };
      const record = await recordOf(f.S, night);
      if (!record) return { refusal: 'Nothing was written down that evening, so there is nothing to read.' };
      const ids = changeable({ record, people: f.S.people, clocks: f.S.campaign?.clocks || [], quests: questsOf(f.S.campaign) });
      return ids.size ? { ...changedAsk(record, ids), ids, n: night.n, ...(record.startsWith(CUT_RECORD) ? { from: 'the record of the evening without its start, which was too long' } : {}) } : { refusal: 'None of your people, clocks or quests is in the record of that evening.' };
    },
    read: (text, ask, f) => {
      const all = changesFrom(text, ask.ids, ask.known);
      if (!all) return 'What it wrote could not be used.';
      askedAbout(f.S.campaign, 'changed', ask.n);
      return all.length ? all.map((x) => ({ title: x.name, text: x.text, about: x })) : 'It found nothing that changed.';
    },
    says: (draft, S) => says(draft.about, S),
    put: (draft, S) => keepChange(draft.about, S),
  },
  {
    // A first try for each of those who mattered, beside the DM's own fields on Wind down. Never in them.
    id: 'fates', job: 'campaign_fates', rung: 'here', form: 'fates', always: true, where: () => 'main',
    when: (f) => (!f.session && f.tab === 'main' && f.step === 'wind-down' && endOf(f.S.campaign).finishedAt && fatesWanted(f.S.campaign, f.S.people).length ? 9 : 0),
    words: (f) => { const n = fatesWanted(f.S.campaign, f.S.people, f.only).length; return { title: `What became of ${n === 1 ? 'one of them' : `${n} of them`}, a first try`, leaves: `the record of all evenings, and the names, ties and standings of up to ${MOST_FATES} people and factions. You read it first`, from: 'the record of the evenings, their ties and standings' }; },
    build: async (f) => {
      const who = fatesWanted(f.S.campaign, f.S.people, f.only);
      if (!who.length) return { refusal: 'Each of them has a line of yours, or a first try that waits.' };
      const evenings = await eveningsOf(f.S);
      if (!evenings.length) return { refusal: 'Nothing was written down of any evening, so there is nothing to go by.' };
      return fatesAsk(evenings, who, readWorld({ campaign: f.S.campaign, people: f.S.people, heroes: f.all }));
    },
    // It belongs to the campaign it was asked in, whatever is open by now.
    lay: async (text, made, ask, f) => {
      const found = fatesFrom(text, ask.ids, ask.known);
      if (!found.length) return 0;
      let laid = [];
      const saved = await changeCampaign(f.S.campaign, (c) => { laid = layFates(c, found, made); });
      if (f.S.now()?.id === saved.id) f.S.adopt(saved);
      return laid.length ? `fate:${laid[0].to.kind}/${laid[0].to.id}` : 0;
    },
  },
  {
    // Every evening held against the book, and at the end the last word. What it finds waits on Main (whole-check.js).
    id: 'check', job: 'campaign_check', rung: 'deepest', book: true, record: true, long: true,
    when: (f) => (playing(f) || !f.after || !['main', 'campaign'].includes(f.tab) ? 0 : f.step === 'wind-down' ? 8 : 1.1),
    words: (f) => ({ title: `Check the whole campaign${wordWanted(f.S.campaign) ? ', and try the last word' : ''}`, leaves: `${f.S.scenes.length ? 'every scene of the book, with ' : ''}the record of all evenings${f.S.scenes.length ? ' and' : ', with'} what is open in your books${endOf(f.S.campaign).fates?.length ? ' and your lines on what became of them' : ''}`, from: 'the evenings and the book' }),
    work: async (f) => checkWork({ campaign: f.S.campaign, scenes: f.S.scenes, evenings: await eveningsOf(f.S), open: (await openNow(f.S)).items }),
  },
  {
    id: 'next', where: () => 'campaign',
    when: (f) => afterwards(f, 'next', 9.2),
    words: () => ({ title: 'What to prepare next', leaves: '', from: 'what is open and what happened' }),
    own: async (f) => {
      const { S } = f;
      const night = await nightNow(S.campaign);
      const fit = S.scene && fitHere(S);
      const items = nextUp({ scene: S.scene, open: f.open.length, drafts: S.scene ? draftsOf(S.scene).length : 0, fight: fit ? fitWords(fit) : '',
        clocks: S.campaign?.clocks || [], quests: questsOf(S.campaign), today: S.campaign?.day || 1, ...(night ? leftOpen(S, night) : {}) });
      if (night) askedAbout(S.campaign, 'next', night.n);
      return items.length ? { text: items.map((x) => x.text).join('\n'), about: { items } } : { refusal: 'No scene comes next, and nothing that is open is close.' };
    },
    put: async (draft, S) => {
      const n = await toSheet(S.campaign, draft.about.items);
      return n === null ? '' : n ? `${n === 1 ? 'One line is' : `${n} lines are`} on the prep of the next session` : 'The prep of the next session has all of these already';
    },
  },
  idea('foe', 'combat', 'A monster for this scene'),
  idea('item', 'out', 'A magic item to find here'),
  idea('map', 'out', 'A map of this place'),
  tellOffer('tell', 'dm_ask', false),
  tellOffer('tell-book', 'dm_ask_book', true),
  askOffer('ask', 'dm_ask', false),
  askOffer('ask-book', 'dm_ask_book', true),
];

/** The rung of a work at this moment: a book stays here until the DM lets it out. */
export const rungOf = (o) => (o.own ? '' : (o.book && !booksOut()) || (o.record && !recapsOut()) ? 'here' : o.rung);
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

/** One small thing off the app's own lists. */
export async function smallOwn(kind, seed) {
  const tables = await dmTables();
  if (!tables) throw new Error('The app\'s lists could not be read. Load the page again.');
  return gen.small(tables, kind, seed);
}
/** The foe the helper can speak for: { c, stat, free }, or null. `free`: its stat block is word for word that of the free rules, or the app's own. */
export function foeNow(S) {
  const c = foeNext(fight);
  const stat = c && statOf(c, S.ctx.monsters);
  return stat ? { c, stat, free: isFree(stat, [...S.ctx.monsters, ...QUICK_FOES]) } : null;
}

/** The open gaps of a scene that have no draft yet. */
export const openIn = (S) => (S.scene ? S.gaps.filter((g) => !draftsOf(S.scene).some((d) => d.id === g.id)) : []);

/** The last recap that was written and is not shown to the players yet, or null. */
export function recapHere(S) {
  const page = recapsIn(S.pages)[0];
  const part = page && !isShownPage(page) ? partsOf(page)[0] : null;
  return part?.text.trim() ? { page, part: part.id, text: part.text, night: page.night } : null;
}

