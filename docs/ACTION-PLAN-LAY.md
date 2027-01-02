# Action plan: sizes and places out of the book

A living map takes its room sizes and the places of its things from the book, where the book gives them. What is kept of
that for a scene is its **lay**. The code is `app/core/lay.js`. What is drawn of it is read by `layOf()` in
`app/core/living-map.js`, and nothing else of it ever reaches a map.

## The rules it holds to

1. Patterns read sizes. No model is asked for one, and a number in an answer is not read.
2. A model may say where things stand and how rooms join. It picks from lists and points at a sentence. Always by a press, terms first.
3. The DM signs off. What was found waits. Nothing on a map moves before a row is kept.
4. It is saved with the scene, in feet, without a word of the book. The same lay gives the same map.
5. Squares and the ruler are for rooms whose size somebody gave. A guess never gets them.
6. Players get the result and not how it came about: `playersSee()`, and `castboard.py` names each field again.

## Steps

| Step | What | State |
| --- | --- | --- |
| LAY-01 | The scale is real: `FOOT` is 8 points, a square is 40, and a Medium piece in a sized room is drawn smaller (`TRUE_PIECE`) | Built |
| LAY-02 | `sizeIn()`, `placesIn()`, `joinIn()`, and the count for a campaign | Built |
| LAY-03 | The tab "Sizes and places" in the map room | Built |
| LAY-04 | A model is asked about the rest: the job `dm_scene_lay` | Built. Not tried with a real model yet |
| LAY-05 | Ways between rooms: the next room on the side the book says | Built |
| LAY-06 | A whole chapter or campaign in one press: a row in "Art, voices and sounds" | Built |
| LAY-07 | Squares and a ruler | Built |
| LAY-08 | The fight's starting gap from the map | Not needed on the squares, where each side stands where the map has it. For the four places it is not built |
| LAY-09 | The list shows itself when a campaign is begun from a book | Built |
| LAY-10 | Fights set up ahead: who is surprised | Built. Front or back is not asked: on the squares it is where the map has them |
| LAY-11 | A setup and a role for each foe | Waits for the setups and roles of ACTION-PLAN-ARENA.md |

## Where it differs from what was asked for

- The fight itself moved onto the squares (ACTION-PLAN-ARENA.md, "the real board"), so a sized room is the board: 60 by 40 feet is 12 by 8 squares,
  with the walls around it. A place larger than 40 squares is drawn to fit, as one whose size nobody knows.
- The maps and the fights share one row in the list, because they share one question.

## Open

- How often real books state a size, and how well a small model points at the right sentence. Both need books that are not in this repository.
- Several rooms in one scene that the page does not number count as one place, and the first size that is said is the one offered.
