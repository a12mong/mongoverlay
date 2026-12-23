# Third-party material in mongpoe2assist

mongpoe2assist isn't affiliated with or endorsed by Grinding Gear Games in any way. Path of Exile, its item names and its
pictures belong to Grinding Gear Games. No picture of the game is part of this program: pictures of items are downloaded
to the player's computer when the program runs.

| What | Where | Licence |
|---|---|---|
| [priceoverlay](https://github.com/drydream/priceoverlay) by drydream | the comparison of pictures in `mongpoe2assist/overlay/ritual.py` is based on it, and so are `cells` in `core/icons.py` and `save` in `core/paths.py` | MIT, below |
| [Affixsmith](https://github.com/ThirstyFishX/affixsmith) by ThirstyFishX and the Affixsmith contributors | rewritten in Python and changed, with Thai texts: what follows a press of the game's copy key (`overlay/engine.py`), how alike a digit is whatever its brightness, with the dark outline as a part of it (`overlay/digits.py`), how cells of a stash are found by the colour of their ground and which prices a click takes away (`overlay/stash.py`), what the lines of a copied item mean (`craft/item.py`), the rules for Whittling, bones and starting with an item in hand (`craft/orbs.py`, `craft/solve.py`), addresses of the trade site (`craft/trade.py`, `tools/make_stats.py`), most of the table of wanted modifiers (`craft/worth.py`), the colours of the windows (`ui/style.py`), and the tests that look the rules up in the source (`tests/test_rules.py`). Nothing of its data files, which are CC BY-NC-SA, is part of this program, and none of its pictures or shapes of digits: those here are drawings of our own | MIT, below; parts of its stash reader come from portlek, MIT, below |
| [Path of Building for PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2), by way of Affixsmith | how the number of a line on the trade site is calculated (`number` in `craft/trade.py`), and the extra stat of Time-Lost jewels | MIT, below |
| [Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2), by way of Affixsmith | the list of the numbers the trade site has, used to make and check `mongpoe2assist/assets/stats.json` | MIT, below |
| [Sidekick](https://github.com/Sidekick-Poe/Sidekick), by way of Affixsmith | that the filter for the radius of a Time-Lost jewel needs a choice (medium 1, large 2) | MIT, below |
| [OpenThai 2.2 OCR Text](https://huggingface.co/iapp/OpenThai2.2-OCR-Text-20261127) by iApp Technology, from PP-OCRv6 by the PaddlePaddle Authors | `mongpoe2assist/assets/ocr`: the models that find and read text, unchanged | Apache 2.0, `assets/ocr/LICENSE`; see `assets/ocr/NOTICE` |
| Item names of Path of Exile 2, English and Thai, from the lists of the official trade site and the export of [RePoE](https://github.com/repoe-fork/repoe) | `mongpoe2assist/assets/names.json` | they belong to Grinding Gear Games; the MIT licence of RePoE covers its code, not this data |
| Lines of the modifiers of Path of Exile 2, the numbers calculated from the names of their stats, and the Thai words for rarities and marks in `craft/item.py`, from the same export | `mongpoe2assist/assets/stats.json` | as above |
| Base types of Path of Exile 2, with their tags and what they always have, English and Thai, from the same export of RePoE | `mongpoe2assist/assets/bases.json` | as above |
| [NumPy](https://numpy.org), [OpenCV](https://opencv.org), [ONNX Runtime](https://onnxruntime.ai), [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz), [Python](https://www.python.org) with [Tcl/Tk](https://www.tcl.tk) and [OpenSSL](https://www.openssl.org) | libraries the program runs on | BSD-3-Clause, Apache 2.0, MIT, MIT, PSF, the licence of Tcl/Tk, Apache 2.0; full texts in the folder `licences` of the built program, that of Tcl/Tk in `_internal/_tk_data/license.terms` |

Downloaded while the program runs, and not part of it: prices from [poe.ninja](https://poe.ninja/poe2/economy), pictures of
items from `web.poecdn.com` and `assets.poe.ninja`, ratings of islands from the community's
[Expedition Cheatsheet](https://docs.google.com/spreadsheets/d/16YU8mSS7TdLPdmOunVjiPn_NrKVGfcnMkuMQDy8jgZA), and for the craft guide:

- modifiers, tiers, weights and the rules of orbs from [poe2db](https://poe2db.tw), whose content is under
  [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/): name the source, no commercial use, share alike.
  Two pages per kind of item, English and Thai, when the player needs it, at most one a second, kept for a week.
- weights from [Craft of Exile](https://www.craftofexile.com/?game=poe2), which publishes no terms, and whose author has not been
  asked yet. One file, kept for a week.

Programs the player may have are called when notes or clips are to be summed up: `claude` of Anthropic, `agy` and
[`gemini-api`](https://github.com/google-gemini/gemini-api-cli) (Apache-2.0) of Google. None is part of this program, and it
never sees passwords or keys; of `claude` it asks only whether somebody is signed in, by subscription or with a key. They are used unchanged, through the options they document for that. Google's
[FAQ](https://antigravity.google/docs/faq) allows this for `agy` (looked up on 23 December 2026).
Clips and captions are never downloaded: the terms of YouTube do not allow it. `gemini-api` hands the link of a public clip to
Google, whose models look at it themselves. What a clip is called and who made it comes from YouTube's oEmbed service, which
is there for that.

Looked at for what an overlay for the Expedition has to do, without taking code, texts or pictures from it, because it has no
licence: [PoeAncientsPriceHelper](https://github.com/pedro-quiterio/PoeAncientsPriceHelper) and its
[Thai version](https://github.com/zixsorus/PoeAncientsPriceHelper).

`mongpoe2assist-setup-*.exe` is made with [Inno Setup](https://jrsoftware.org), whose own small program is a part of it.

## priceoverlay

```
MIT License

Copyright (c) 2026 drydream

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Affixsmith, portlek, Path of Building, Exiled Exchange 2, Sidekick

All five are under the MIT License, whose text stands above under priceoverlay, with these copyright lines:

```
Copyright (c) 2026 ThirstyFishX and the Affixsmith contributors
Copyright (c) 2026 portlek (parts of the stash reader of Affixsmith)
Copyright (c) 2016 David Gowor (Path of Building)
Copyright (c) 2020 Alexander Drozdov (Exiled Exchange 2)
Copyright (c) 2020 Dominique Alexandre (Sidekick)
```
