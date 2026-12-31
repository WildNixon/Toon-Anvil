// Written by "node tools/scales.mjs subclass --write". Do not change it by hand: tests/test_scales.py sees it.
// The one place for the bands of the balance. band: how far off a subclass is still level, a choice and not made by the script.
// deadband: nearer by no more than this is the dice. any, alike: the band between two classes, and between the closest two.
// probe: one campaign of each standard hero, and of rules that only homebrew has, on one of them. When the engine plays them otherwise, this file is stale.
export default {
  "scale": "subclass",
  "v": 1,
  "made": "node tools/scales.mjs subclass --write",
  "unit": "share",
  "of": 12,
  "campaigns": {
    "1": {
      "measure": 4,
      "band": 0.1,
      "deadband": 0.02,
      "alike": 0.45,
      "any": 0.45,
      "kept": "Bands from before this script. By its rule they would be 0.45 between any two classes and 0.45 between the closest.",
      "proof": {
        "dice": {
          "sets": 3,
          "inEach": 6,
          "outside": 0.002,
          "nineteenInTwenty": 0.066,
          "oneAnswer": 0.065
        },
        "found": {
          "of": 480,
          "notPlanted": {
            "ac": [
              "sorcerer",
              "monk",
              "barbarian",
              "wizard"
            ],
            "lessac": [
              "sorcerer",
              "monk",
              "barbarian",
              "wizard"
            ]
          },
          "biggest": 0.642,
          "middle": 0.477,
          "smallest": 0.217,
          "casterWeapons": 0.144,
          "casterWeaponsOf": 90,
          "withoutCasterWeapons": 0.756,
          "byKind": {
            "rider": 0.806,
            "hit": 0.444,
            "dmg": 0.556,
            "hp": 0.944,
            "ac": 0.875,
            "react": 1,
            "blow": 1,
            "resist": 1,
            "save": 0,
            "cond": 0,
            "lesshit": 0.472,
            "lessac": 0.458,
            "lessdmg": 0.444,
            "lesshp": 1
          },
          "counted": "Weapon gifts for the six casters are a row of their own and the bar is asked of the rest. That way of counting was chosen after the numbers had been seen: over everything the bar of 80% is missed. Armour is planted only where it changes the sheet, a rule from before the first run: sorcerer, monk, barbarian, wizard wear none, so 24 of 504 are left out."
        },
        "wrong": 0,
        "order": 0.794,
        "nothing": 0.006,
        "nothingOf": 360,
        "word": 0.081,
        "between": {
          "pairs": 66,
          "comparisons": 132,
          "dice": 18,
          "middle": 0.231,
          "fourInFive": 0.448,
          "furthest": 1.024,
          "furthestOf": [
            "sorcerer",
            "monk"
          ],
          "closest": {
            "comparisons": 12,
            "middle": 0.262,
            "fourInFive": 0.448,
            "furthest": 0.73,
            "byChance": 0.571
          }
        },
        "misses": [
          "the biggest faults found, over everything that was planted: 64.2%, and the bar is at least 80%",
          "the biggest faults found: 75.6%, and the bar is at least 80%",
          "sizes in the right order: 79.4%, and the bar is at least 85%"
        ]
      },
      "say": "Of 100 clear faults planted in standard subclasses it finds 64, and of 100 small ones 22. However large, it never finds: a bonus to saves, conditions. It misses more than half, even of the largest: a bonus to hit (44 of 100), a penalty to hit (47 of 100), a penalty to armour class (46 of 100), a penalty to damage (44 of 100). A gift to the weapons of a caster it hardly sees: 14 of 100. Without those it finds 76. Within 10 points no large difference was seen, which is not the same as none.",
      "probe": {
        "sorcerer": {
          "stDpr": 20.42,
          "fallRate": 0.35969
        },
        "monk": {
          "stDpr": 9.893,
          "fallRate": 0.59439
        },
        "fighter": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "barbarian": {
          "stDpr": 10.967,
          "fallRate": 0.41071
        },
        "rogue": {
          "stDpr": 20.041,
          "fallRate": 0.43878
        },
        "cleric": {
          "stDpr": 11.713,
          "fallRate": 0.38265
        },
        "druid": {
          "stDpr": 13.089,
          "fallRate": 0.37755
        },
        "paladin": {
          "stDpr": 13.173,
          "fallRate": 0.46429
        },
        "ranger": {
          "stDpr": 10.026,
          "fallRate": 0.43622
        },
        "bard": {
          "stDpr": 14.419,
          "fallRate": 0.47449
        },
        "warlock": {
          "stDpr": 16.6,
          "fallRate": 0.28316
        },
        "wizard": {
          "stDpr": 23.386,
          "fallRate": 0.55867
        },
        "fighter rider3": {
          "stDpr": 25.957,
          "fallRate": 0.28061
        },
        "fighter hit3": {
          "stDpr": 21.026,
          "fallRate": 0.28571
        },
        "fighter dmg3": {
          "stDpr": 26.075,
          "fallRate": 0.2449
        },
        "fighter hp3": {
          "stDpr": 16.26,
          "fallRate": 0.24745
        },
        "fighter ac3": {
          "stDpr": 16.305,
          "fallRate": 0.27551
        },
        "fighter react3": {
          "stDpr": 15.721,
          "fallRate": 0.19388
        },
        "fighter blow3": {
          "stDpr": 39.806,
          "fallRate": 0.33163
        },
        "fighter resist3": {
          "stDpr": 16.041,
          "fallRate": 0.22194
        },
        "fighter save3": {
          "stDpr": 16.337,
          "fallRate": 0.29082
        },
        "fighter cond3": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter lesshit3": {
          "stDpr": 12.145,
          "fallRate": 0.37245
        },
        "fighter lessac3": {
          "stDpr": 17.164,
          "fallRate": 0.43367
        },
        "fighter lessdmg3": {
          "stDpr": 10.051,
          "fallRate": 0.3852
        },
        "fighter lesshp3": {
          "stDpr": 16.946,
          "fallRate": 0.53571
        },
        "fighter sure": {
          "stDpr": 39.806,
          "fallRate": 0.33163
        },
        "fighter area": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter whole": {
          "stDpr": 59.223,
          "fallRate": 0.45918
        },
        "fighter paid": {
          "stDpr": 28.224,
          "fallRate": 0.33163
        },
        "fighter halve": {
          "stDpr": 15.894,
          "fallRate": 0.25765
        },
        "fighter shrug": {
          "stDpr": 15.894,
          "fallRate": 0.25765
        },
        "fighter back": {
          "stDpr": 18.158,
          "fallRate": 0.32143
        },
        "fighter steady": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter calm": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter ward": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter vow": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter cheer": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter order": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter instead": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter gift": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter mend": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter luck": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter foil": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "fighter spare": {
          "stDpr": 16.491,
          "fallRate": 0.33163
        },
        "bard arms": {
          "stDpr": 17.851,
          "fallRate": 0.47959
        },
        "bard mail": {
          "stDpr": 14.419,
          "fallRate": 0.47449
        },
        "monk fists": {
          "stDpr": 28.282,
          "fallRate": 0.48214
        },
        "cleric free": {
          "stDpr": 12.822,
          "fallRate": 0.35969
        },
        "cleric pool": {
          "stDpr": 12.822,
          "fallRate": 0.35969
        },
        "sorcerer cantrip": {
          "stDpr": 20.42,
          "fallRate": 0.35969
        }
      }
    },
    "written-1": {
      "measure": 3,
      "band": 0.05,
      "deadband": 0.005,
      "alike": 0.11,
      "any": 0.18,
      "proof": {
        "dice": {
          "sets": 3,
          "inEach": 12,
          "outside": 0.015,
          "nineteenInTwenty": 0.04,
          "oneAnswer": 0.019
        },
        "found": {
          "of": 480,
          "notPlanted": {
            "ac": [
              "sorcerer",
              "monk",
              "barbarian",
              "wizard"
            ],
            "lessac": [
              "sorcerer",
              "monk",
              "barbarian",
              "wizard"
            ]
          },
          "biggest": 0.715,
          "middle": 0.519,
          "smallest": 0.123,
          "casterWeapons": 0.033,
          "casterWeaponsOf": 90,
          "withoutCasterWeapons": 0.872,
          "byKind": {
            "rider": 0.583,
            "hit": 0.389,
            "dmg": 0.472,
            "hp": 1,
            "ac": 1,
            "react": 1,
            "blow": 0.917,
            "resist": 1,
            "save": 0.056,
            "cond": 0.944,
            "lesshit": 0.417,
            "lessac": 1,
            "lessdmg": 0.417,
            "lesshp": 1
          },
          "counted": "Weapon gifts for the six casters are a row of their own and the bar is asked of the rest. That way of counting was chosen after the numbers had been seen: over everything the bar of 80% is missed. Armour is planted only where it changes the sheet, a rule from before the first run: sorcerer, monk, barbarian, wizard wear none, so 24 of 504 are left out."
        },
        "wrong": 0,
        "order": 0.938,
        "nothing": 0,
        "nothingOf": 360,
        "word": 0.035,
        "friends": {
          "of": 396,
          "biggest": 0.902,
          "middle": 0.864,
          "smallest": 0.598,
          "byKind": {
            "strike": 1,
            "edge": 0.917,
            "hit": 1,
            "dmg": 1,
            "ac": 1,
            "save": 0,
            "temp": 1,
            "heal": 1,
            "less": 1,
            "half": 1,
            "foil": 1
          },
          "size": {
            "strike": [
              0.136,
              0.27,
              0.399
            ],
            "edge": [
              0.046,
              0.09,
              0.124
            ],
            "hit": [
              0.05,
              0.089,
              0.144
            ],
            "dmg": [
              0.06,
              0.174,
              0.337
            ],
            "ac": [
              0.055,
              0.101,
              0.201
            ],
            "save": [
              0.007,
              0.021,
              0.038
            ],
            "temp": [
              0.076,
              0.168,
              0.296
            ],
            "heal": [
              0.044,
              0.077,
              0.121
            ],
            "less": [
              0.09,
              0.207,
              0.359
            ],
            "half": [
              0.038,
              0.209,
              0.349
            ],
            "foil": [
              0.117,
              0.223,
              0.414
            ]
          },
          "wrong": 0,
          "order": 1,
          "nothing": 0,
          "nothingOf": 180
        },
        "between": {
          "pairs": 66,
          "comparisons": 132,
          "dice": 36,
          "middle": 0.097,
          "fourInFive": 0.175,
          "furthest": 0.351,
          "furthestOf": [
            "fighter",
            "rogue"
          ],
          "closest": {
            "comparisons": 12,
            "middle": 0.066,
            "fourInFive": 0.109,
            "furthest": 0.171,
            "byChance": 0.018
          }
        },
        "misses": [
          "the biggest faults found, over everything that was planted: 71.5%, and the bar is at least 80%"
        ]
      },
      "say": "Of 100 clear faults planted in standard subclasses it finds 72, and of 100 small ones 12. It misses more than half, even of the largest: a bonus to hit (39 of 100), a bonus to damage (47 of 100), a bonus to saves (6 of 100), a penalty to hit (42 of 100), a penalty to damage (42 of 100). A gift to the weapons of a caster it hardly sees: 3 of 100. Without those it finds 87. Of 100 large gifts to the friends of a hero it finds 90, and of 100 small ones 60. What friends get that it misses more than half of the time, however large: a bonus to saves. Within 5 points no large difference was seen, which is not the same as none.",
      "probe": {
        "sorcerer": {
          "hits": 0.961108970985455,
          "hurt": 0.3534190057187685,
          "helps": 0.1737466634143901
        },
        "monk": {
          "hits": 1.1678636460878882,
          "hurt": 0.36289544849013067,
          "helps": 0
        },
        "fighter": {
          "hits": 1.018140540921694,
          "hurt": 0.2313390279283837,
          "helps": 0
        },
        "barbarian": {
          "hits": 0.9751701868773852,
          "hurt": 0.24140653526970998,
          "helps": 0
        },
        "rogue": {
          "hits": 0.7427059779100522,
          "hurt": 0.3627820549801405,
          "helps": 0
        },
        "cleric": {
          "hits": 0.6467370702808611,
          "hurt": 0.3391469929204016,
          "helps": 0.14923825860982234
        },
        "druid": {
          "hits": 0.8828011540924239,
          "hurt": 0.38147275898685856,
          "helps": 0.08453747531175601
        },
        "paladin": {
          "hits": 0.7907558486054661,
          "hurt": 0.3050098116735204,
          "helps": 0.07019835318900854
        },
        "ranger": {
          "hits": 0.8650084814929334,
          "hurt": 0.398847456470133,
          "helps": 0.04654162199041794
        },
        "bard": {
          "hits": 0.6745713119571072,
          "hurt": 0.4404985444583742,
          "helps": 0.27520212128660965
        },
        "warlock": {
          "hits": 0.9723344562531928,
          "hurt": 0.44377424882782435,
          "helps": 0.15048399322435252
        },
        "wizard": {
          "hits": 0.9547530651735245,
          "hurt": 0.44372805079172306,
          "helps": 0.15222976476513533
        },
        "fighter rider3": {
          "hits": 1.3963354389938227,
          "hurt": 0.21772039970277507,
          "helps": 0
        },
        "fighter hit3": {
          "hits": 1.1345659759610014,
          "hurt": 0.21722334098435456,
          "helps": 0
        },
        "fighter dmg3": {
          "hits": 1.3621344864373768,
          "hurt": 0.23189254266746753,
          "helps": 0
        },
        "fighter hp3": {
          "hits": 1.0270864723109896,
          "hurt": 0.1823649302847467,
          "helps": 0
        },
        "fighter ac3": {
          "hits": 1.0309913710759442,
          "hurt": 0.17487863924220187,
          "helps": 0
        },
        "fighter react3": {
          "hits": 1.0358042573621897,
          "hurt": 0.10100313387559115,
          "helps": 0
        },
        "fighter blow3": {
          "hits": 1.4788053879477336,
          "hurt": 0.21944063513253842,
          "helps": 0
        },
        "fighter resist3": {
          "hits": 1.0365862008698858,
          "hurt": 0.12320869137110484,
          "helps": 0
        },
        "fighter save3": {
          "hits": 1.0201560907313614,
          "hurt": 0.21755907283335985,
          "helps": 0
        },
        "fighter cond3": {
          "hits": 1.0351108935625914,
          "hurt": 0.19976246243260803,
          "helps": 0.10356370446067457
        },
        "fighter lesshit3": {
          "hits": 0.8095070621603065,
          "hurt": 0.23957356191514476,
          "helps": 0
        },
        "fighter lessac3": {
          "hits": 0.9936689971563982,
          "hurt": 0.28774348447683495,
          "helps": 0
        },
        "fighter lessdmg3": {
          "hits": 0.766385295882938,
          "hurt": 0.25787421941240996,
          "helps": 0
        },
        "fighter lesshp3": {
          "hits": 0.9778987589266525,
          "hurt": 0.301654858691828,
          "helps": 0
        },
        "fighter sure": {
          "hits": 1.4267240031603312,
          "hurt": 0.2228977880358939,
          "helps": 0
        },
        "fighter area": {
          "hits": 1.673792485810711,
          "hurt": 0.20925564936154614,
          "helps": 0
        },
        "fighter whole": {
          "hits": 1.2581015099653041,
          "hurt": 0.2061721579594693,
          "helps": 0
        },
        "fighter paid": {
          "hits": 1.2294967740055722,
          "hurt": 0.21098521400913492,
          "helps": 0
        },
        "fighter halve": {
          "hits": 1.0347359144042148,
          "hurt": 0.1551278270249502,
          "helps": 0
        },
        "fighter shrug": {
          "hits": 1.0370450610061652,
          "hurt": 0.17046042423891986,
          "helps": 0
        },
        "fighter back": {
          "hits": 1.1357182610949992,
          "hurt": 0.2221149058393114,
          "helps": 0
        },
        "fighter steady": {
          "hits": 1.0196198308625222,
          "hurt": 0.22431234834795172,
          "helps": 0
        },
        "fighter calm": {
          "hits": 1.021122962839027,
          "hurt": 0.22963755192410434,
          "helps": 0
        },
        "fighter ward": {
          "hits": 1.023764002739231,
          "hurt": 0.2232978328640834,
          "helps": 0.08322374215991958
        },
        "fighter vow": {
          "hits": 1.0260567256528057,
          "hurt": 0.2316128589797916,
          "helps": 0.03078846179922954
        },
        "fighter cheer": {
          "hits": 1.0424433621153248,
          "hurt": 0.2313390279283837,
          "helps": 0
        },
        "fighter order": {
          "hits": 1.3728208555571229,
          "hurt": 0.2185238403870465,
          "helps": 0
        },
        "fighter instead": {
          "hits": 1.1396098897165081,
          "hurt": 0.22014519350546205,
          "helps": 0
        },
        "fighter gift": {
          "hits": 1.024122149436438,
          "hurt": 0.2169618121688855,
          "helps": 0.17967388547025284
        },
        "fighter mend": {
          "hits": 1.0230805167596426,
          "hurt": 0.22237375793413133,
          "helps": 0.048562902645740605
        },
        "fighter luck": {
          "hits": 1.1773712725193166,
          "hurt": 0.21484900997078307,
          "helps": 0.0015609970403255642
        },
        "fighter foil": {
          "hits": 1.0154076630423794,
          "hurt": 0.19315010371135344,
          "helps": 0.10409860822069468
        },
        "fighter spare": {
          "hits": 1.0266060191700557,
          "hurt": 0.22347133941423797,
          "helps": 0.1740725782854799
        },
        "bard arms": {
          "hits": 0.8101503635690452,
          "hurt": 0.4191674767904531,
          "helps": 0.28720420447278466
        },
        "bard mail": {
          "hits": 0.6781689829821036,
          "hurt": 0.40313460521793515,
          "helps": 0.29389187690563645
        },
        "monk fists": {
          "hits": 2.2717953258849475,
          "hurt": 0.2754501199280435,
          "helps": 0
        },
        "cleric free": {
          "hits": 1.3349711311623822,
          "hurt": 0.3327414603202158,
          "helps": 0.12105674508486752
        },
        "cleric pool": {
          "hits": 1.257712198020902,
          "hurt": 0.3327414603202158,
          "helps": 0.1243477849649977
        },
        "sorcerer cantrip": {
          "hits": 0.9977311918370454,
          "hurt": 0.3503302026299654,
          "helps": 0.17509058534509672
        }
      }
    }
  },
  "mark": "1yulwis"
};
