/**
 * The hour of the world, beside its day.
 *
 *   campaign.time   minutes since midnight, 0 to 1439. Not there: nobody has
 *                   moved the hour yet, and the campaign stands at morning
 *
 * The DM's screens write it (core/passing.js). Players are sent it as they are
 * sent the day, and their screens say it in words. This file is on every first
 * screen, so it holds no more than both seats need.
 */

export const MORNING = 8 * 60;
export const DAY = 24 * 60;

/** The minute of the day, or null while nobody has moved it. */
export const hourOf = (campaign) => {
  const m = campaign?.time;
  return Number.isInteger(m) && m >= 0 && m < DAY ? m : null;
};

/** "16:30". */
export const clockWords = (minute) => `${String(Math.floor(minute / 60)).padStart(2, '0')}:${String(minute % 60).padStart(2, '0')}`;

const PARTS = [[0, 'Night'], [5, 'Dawn'], [7, 'Morning'], [11, 'Midday'], [13, 'Afternoon'], [16, 'Late afternoon'], [18, 'Evening'], [21, 'Night']];
/** "Late afternoon". */
export const partOfDay = (minute) => PARTS.findLast(([from]) => minute >= from * 60)[1];

/** What stands after the name of a day: ", late afternoon". Nothing in a campaign whose hour was never moved. */
export const hourWords = (campaign) => (hourOf(campaign) === null ? '' : `, ${partOfDay(hourOf(campaign)).toLowerCase()}`);

/**
 * How far a campaign has come, in days, with the part of one that has gone by
 * since its morning. Without an hour it is the day alone. What lasts so many
 * minutes goes by this. The twin of world_day() in tools/giving.py.
 */
export const worldDay = (campaign) => (Number(campaign?.day) || 1) + ((hourOf(campaign) ?? MORNING) - MORNING) / DAY;
