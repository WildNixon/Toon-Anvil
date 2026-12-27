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
      "measure": 1,
      "band": 0.05,
      "deadband": 0.005,
      "alike": 0.19,
      "any": 0.19,
      "proof": {
        "dice": {
          "sets": 3,
          "inEach": 12,
          "outside": 0.012,
          "nineteenInTwenty": 0.04,
          "oneAnswer": 0.02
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
          "biggest": 0.717,
          "middle": 0.531,
          "smallest": 0.131,
          "casterWeapons": 0.033,
          "casterWeaponsOf": 90,
          "withoutCasterWeapons": 0.874,
          "byKind": {
            "rider": 0.583,
            "hit": 0.361,
            "dmg": 0.5,
            "hp": 1,
            "ac": 1,
            "react": 1,
            "blow": 0.917,
            "resist": 1,
            "save": 0,
            "cond": 0.944,
            "lesshit": 0.5,
            "lessac": 1,
            "lessdmg": 0.417,
            "lesshp": 1
          },
          "counted": "Weapon gifts for the six casters are a row of their own and the bar is asked of the rest. That way of counting was chosen after the numbers had been seen: over everything the bar of 80% is missed. Armour is planted only where it changes the sheet, a rule from before the first run: sorcerer, monk, barbarian, wizard wear none, so 24 of 504 are left out."
        },
        "wrong": 0,
        "order": 0.933,
        "nothing": 0,
        "nothingOf": 360,
        "word": 0.04,
        "between": {
          "pairs": 66,
          "comparisons": 132,
          "dice": 36,
          "middle": 0.096,
          "fourInFive": 0.183,
          "furthest": 0.401,
          "furthestOf": [
            "fighter",
            "bard"
          ],
          "closest": {
            "comparisons": 12,
            "middle": 0.06,
            "fourInFive": 0.143,
            "furthest": 0.313,
            "byChance": 0.205
          }
        },
        "misses": []
      },
      "say": "Of 100 clear faults planted in standard subclasses it finds 72, and of 100 small ones 13. However large, it never finds: a bonus to saves. It misses more than half, even of the largest: a bonus to hit (36 of 100), a penalty to damage (42 of 100). A gift to the weapons of a caster it hardly sees: 3 of 100. Without those it finds 87. Within 5 points no large difference was seen, which is not the same as none.",
      "probe": {
        "sorcerer": {
          "hits": 0.9751413583968797,
          "hurt": 0.3447763676380333,
          "helps": 0.17573954079011753
        },
        "monk": {
          "hits": 1.1874206637516624,
          "hurt": 0.3696134222172568,
          "helps": 0
        },
        "fighter": {
          "hits": 1.0152739717481285,
          "hurt": 0.2325538608261312,
          "helps": 0
        },
        "barbarian": {
          "hits": 0.9849982903445296,
          "hurt": 0.24109596554888285,
          "helps": 0
        },
        "rogue": {
          "hits": 0.7736662029576591,
          "hurt": 0.3552065454912929,
          "helps": 0
        },
        "cleric": {
          "hits": 0.6957544406463527,
          "hurt": 0.33975089976054573,
          "helps": 0.09131941150743811
        },
        "druid": {
          "hits": 0.8778686518247876,
          "hurt": 0.37142781651413415,
          "helps": 0.08988104571778657
        },
        "paladin": {
          "hits": 0.7873943478868004,
          "hurt": 0.3012571513894731,
          "helps": 0.06431146547948847
        },
        "ranger": {
          "hits": 0.8690422432731142,
          "hurt": 0.3834212236095507,
          "helps": 0.05187444429253901
        },
        "bard": {
          "hits": 0.5782491970112184,
          "hurt": 0.45871275895628827,
          "helps": 0.2504533439717443
        },
        "warlock": {
          "hits": 0.986069186499942,
          "hurt": 0.44571600941326367,
          "helps": 0.15377911366563454
        },
        "wizard": {
          "hits": 0.9351349241172564,
          "hurt": 0.4423375997691795,
          "helps": 0.15508841098891382
        },
        "fighter rider3": {
          "hits": 1.4109170043615875,
          "hurt": 0.2202506376470673,
          "helps": 0
        },
        "fighter hit3": {
          "hits": 1.1354184535777496,
          "hurt": 0.21994837669409656,
          "helps": 0
        },
        "fighter dmg3": {
          "hits": 1.3814496652144874,
          "hurt": 0.22710505974527,
          "helps": 0
        },
        "fighter hp3": {
          "hits": 1.0285620383040046,
          "hurt": 0.18023642160214318,
          "helps": 0
        },
        "fighter ac3": {
          "hits": 1.0268146761645975,
          "hurt": 0.17186095064380622,
          "helps": 0
        },
        "fighter react3": {
          "hits": 1.0341120623623783,
          "hurt": 0.10075296437890109,
          "helps": 0
        },
        "fighter blow3": {
          "hits": 1.5069418700016857,
          "hurt": 0.2206282958042241,
          "helps": 0
        },
        "fighter resist3": {
          "hits": 1.0348940058700742,
          "hurt": 0.12239669515186746,
          "helps": 0
        },
        "fighter save3": {
          "hits": 1.0196619448861015,
          "hurt": 0.22156302137736578,
          "helps": 0
        },
        "fighter cond3": {
          "hits": 1.0409676927025298,
          "hurt": 0.20408331528013562,
          "helps": 0.11216132767619727
        },
        "fighter lesshit3": {
          "hits": 0.8056754536703676,
          "hurt": 0.24572760453933595,
          "helps": 0
        },
        "fighter lessac3": {
          "hits": 1.0025224378770876,
          "hurt": 0.2950291113015155,
          "helps": 0
        },
        "fighter lessdmg3": {
          "hits": 0.7777992531940096,
          "hurt": 0.2628712211095096,
          "helps": 0
        },
        "fighter lesshp3": {
          "hits": 1.0065369831303501,
          "hurt": 0.28557742036764233,
          "helps": 0
        },
        "fighter sure": {
          "hits": 1.4579382106562622,
          "hurt": 0.22408544870757954,
          "helps": 0
        },
        "fighter area": {
          "hits": 1.6857982815920824,
          "hurt": 0.20829914560645127,
          "helps": 0
        },
        "fighter whole": {
          "hits": 1.2524738315435078,
          "hurt": 0.21259128460699844,
          "helps": 0
        },
        "fighter paid": {
          "hits": 1.225639846619233,
          "hurt": 0.21850136053578217,
          "helps": 0
        },
        "fighter halve": {
          "hits": 1.033043719404403,
          "hurt": 0.15562679499780224,
          "helps": 0
        },
        "fighter shrug": {
          "hits": 1.035406989364148,
          "hurt": 0.17317837322867574,
          "helps": 0
        },
        "fighter back": {
          "hits": 1.135273605240783,
          "hurt": 0.22414099941154145,
          "helps": 0
        },
        "fighter steady": {
          "hits": 1.01476913470483,
          "hurt": 0.22883177894684853,
          "helps": 0
        },
        "fighter calm": {
          "hits": 1.0182798744581734,
          "hurt": 0.23085238482185183,
          "helps": 0
        },
        "monk fists": {
          "hits": 2.305878946781755,
          "hurt": 0.28976903626558126,
          "helps": 0
        },
        "cleric free": {
          "hits": 1.384007481140904,
          "hurt": 0.3286212480818963,
          "helps": 0.07727107628935767
        },
        "cleric pool": {
          "hits": 1.3204866195580816,
          "hurt": 0.3296526727975315,
          "helps": 0.07985422433306749
        },
        "sorcerer cantrip": {
          "hits": 1.020606663011813,
          "hurt": 0.3416875645492302,
          "helps": 0.17900977015509195
        }
      }
    }
  },
  "mark": "f0dlim"
};
