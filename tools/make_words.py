"""Rebuild reader/words.txt: `pip install cmudict`, then: python tools/make_words.py

To give her more words, add them to WORDS below. A word that isn't said the way it is spelled is dropped, with a note.
"""

import re
import sys
from pathlib import Path

import cmudict

sys.path.insert(0, str(Path(__file__).parent.parent))
from reader import phonics  # noqa: E402

# Words a five-year-old is likely to know by ear, the likeliest first within each spelling pattern.
WORDS = """
cat dog mom dad sun red bed pig hat cup hop map bug ten sit log fox hen mud lip bat net pin top rug jam wet zip pot bag leg win box
nut pet dig bus van run jet kid mop hug cap web six mad sad big hot not yes in on up at it and if am can get got had him let man men
pen pan nap tap tag wag dot fog frog hog jog fun bun cut hut fit hit bit pit lid did hid rib bib tub rub cub job rob sob cob gum hum
yum ham yam dam ram bad lad pad fan ran tan den fed led yell set met jet vet yet beg peg wig dip hip rip sip tip tin fin fix mix wax
tax ox ax us but nod rod rot lot cot jug mug tug hug bud cab lab lap gap rag sat rat mat pat fat pup sub bell tell sell well fell hill
fill will pill spill doll miss kiss hiss mess less dress grass off puff fuzz buzz egg add an gas zap gab hem gem pop cop sum
ship shop fish dish wish shut shed shell chin chip chop chat check chick chess much such rich lunch bunch bench duck sock rock lock
back pack sack black kick pick sick lick stick truck stuck luck neck peck deck snack crack clock block quack quick quit this that then
them than with thin thick bath path math moth cloth rash rush brush crash splash mash hush fresh
he she we me be go no so hi
bake cake lake make take snake wake name game same came gave wave cave safe tape grape plate skate gate late hate plane whale bike
like hike ride hide slide side time dime line nine pine vine five dive drive bite kite white smile mile pile wipe bone home nose rose
hose rope hope hole mole note joke poke woke broke stone cone throne cute cube tube rule mule use
jump lamp stamp camp help milk hand sand land band stand and end bend send lend tent went sent bent dent nest best rest test vest fast
last past mask desk list lift gift left soft melt belt felt salt must just dust lost cost wind plant pond hunt frog flag flat flip
flop slip slam sled clap clip club plum plug plus glad grab grin grill trip trap trot track trick drum drip drop dress crab crib from
spin spot stop step stem star swim snap snip sniff smell smash skip skin skunk twin twig scrub strap string nuts cats dogs
"""

CMU = {
    "AE": "A", "EH": "E", "IH": "I", "AA": "O", "AO": "O", "AH": "U", "UH": "UU", "UW": "OO", "IY": "EE", "EY": "AY", "OW": "OH",
    "AY": "IE", "HH": "H", "JH": "J",
}  # fmt: skip


def voiced(sounds):
    """`th` may be said either way (thin, this)."""
    return tuple("DH" if s == "TH" else s for s in sounds)


def main():
    said, lines, dropped = cmudict.dict(), [], []
    for word in dict.fromkeys(WORDS.split()):
        parsed = phonics.parse(word)
        real = [tuple(CMU.get(s, s) for s in (re.sub(r"\d", "", p) for p in pron)) for pron in said.get(word, [])]
        match = [r for r in real if parsed and voiced(r) == voiced(parsed.sounds)]
        if match and word not in phonics.BY_HEART:
            lines.append(f"{word}\t{' '.join(match[0])}")
        else:
            dropped.append(word)
    header = (
        "# Words that sound the way they are spelled, and their sounds in listening/words.py's names.\n"
        "# Made by tools/make_words.py, checked against the CMU Pronouncing Dictionary.\n"
    )
    (Path(phonics.__file__).parent / "words.txt").write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(lines)} words. Dropped: {' '.join(dropped)}")


if __name__ == "__main__":
    main()
