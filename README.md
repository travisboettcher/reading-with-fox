# Reading with Fox

An app that helps a child of about four to six learn to read, with a grown-up beside them. You host it yourself, for one child, and nothing
they say or photograph leaves your server.

- **Letters**: a garden with a plant for each sound. The child picks out the letter they hear, six a day, and the checks get further apart.
  Two right on different days make a bud, and buds unlock words.
- **New book**: hold the camera over each page of a real book. It takes the picture by itself once it has been held still on some words,
  and trims off what's around the page. Listen to any page, take it again or leave it out, and the book goes on the shelf at "Done".
- **Books**: the app reads each page aloud, lighting up each word on the photo, and stops at a word
  whose sounds the child knows. Two tries at most, then they say it together. It never says "wrong".
- **Show me a page**: point the camera at a page of any book on the shelf, and the app opens it there and reads.
- **Make a story**: up to six pages. On each, the child draws, adds friends and says what happens. The page keeps their exact words and their
  voice, its words light up as they're spoken, and they can spell one word.
- **Paint**: a drop for every word tried, three for a finished book or round of letters. It buys friends for the stories and clothes for the
  fox. Making stories is always free.
- **Grown-ups** (`/grownups`): add and fix books, fix story words, correct which sounds are known, record the letter sounds, teach the voice
  a name it says wrong, and choose how many words are read per page.

The app's own text calls the child "she".

## Run it

[`docker-compose.yml`](docker-compose.yml) runs both containers on your own computer:

```bash
docker compose up -d   # then open http://localhost:8000
```

The first start downloads about 1 GB of speech models from Hugging Face and PyTorch into the `models` volume. Until the voice is ready, the
browser's own voice is used. Plan for about 4 GB of memory.

Then, on the grown-ups page:

1. Record the letter sounds, about 30 short clips. Until then the app asks "What letter is at the start of moon?" instead.
2. Add a book from your phone, and fix any words that were misread.
3. Tap any sounds the child already knows. Otherwise the garden takes two days to unlock the first words.

### On your home network

Tablets and phones need **HTTPS**, because browsers only allow the microphone and camera on a secure page. Put the app behind a reverse proxy,
and **never on the open internet**: the child's side has no sign-in, and it holds a child's recordings and photos of books under copyright.

The grown-ups' addresses, `/grownups` and `/api/grownups`, need a sign-in from that proxy. The app refuses them unless the request carries an
`X-authentik-username` header, which [Authentik](https://goauthentik.io)'s forward auth sets. Any other proxy that sets that header after a
sign-in works too. **The proxy must remove the header from every request that didn't sign in**, and nothing else should be able to reach the
container directly. `GROWNUPS_LOGIN=off` turns the check off, for trying the app on your own computer.

### Settings

| Variable | Default | |
| --- | --- | --- |
| `VOICE_URL` | none | Where the voice container is. Without it, the browser's own voice is used |
| `STORY_LISTENER` | none | Writes down the stories: `whisper-small.en` or another Whisper size. Without it, a grown-up types them |
| `LISTENER` | none | Checks the words the child reads: `sounds`, `whisper-small.en` or `whisper-medium.en`. Without it, a grown-up taps |
| `LISTEN_CUTOFF` | `0` | The score below which `LISTENER` isn't sure. 0 means at least as likely as every other word |
| `LISTEN_THREADS` | `4` | Processor threads for listening |
| `GROWNUPS_LOGIN` | `on` | `off` opens the grown-ups page to everyone |
| `VOICE_TEMPERATURE` (voice) | `0` | 0 says a line the same way every time; 0.3 varies it a little |
| `VOICE_THREADS` (voice) | `4` | Processor threads for the voice |

Start without `LISTENER`. Speech recognition is unreliable with small children, so try it on your own child's voice before trusting it.
Whisper also takes several seconds a word on a small server.

### What it keeps

Everything is in `/data`: `reader.db` (SQLite), `pictures`, `voices` (stories) and `sounds` are worth backing up. `clips` holds single words,
which are deleted after 30 days, and `speech` is made again when needed.

## How it works

`reader/` is the server (FastAPI) and `static/` the pages: plain JavaScript with no build step, nothing loaded from outside, no analytics.

- **Reading a photo**: `pictures.py` finds the words and the shape around each, `layout.py` puts them in order, `curves.py` straightens text
  printed along an arc, and `places.py` matches a grown-up's corrections to the photo again. It can still get a page wrong, so check the words.
- **Trimming it**: `trim.py` tells the page from the room by color, starting from the words, and only cuts along edges that are nearly
  straight. The whole photo is kept, and the grown-ups page can bring it back.
- **Recognizing a page**: `recognize.py` compares the words with every page on the shelf, and the pictures when the words don't settle it.
  Photos taken to find a page aren't kept.
- **Choosing words**: `phonics.py` knows how words are built, and `schedule.py` when letters and words come round again.
- **The voice** (`voice/`): Jane, from Pocket TTS. She doesn't say when each word is spoken, so a speech aligner finds each word in her audio.
- **Listening** (`listening/`): each method compares the expected word with real words one sound away ("dog": dig, log, dot). Typical child
  sounds ("wed" for red, "fin" for thin) count as right.

## Development

```bash
python3.12 -m venv .venv && .venv/bin/pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-dev.txt
.venv/bin/pytest
DATA_DIR=data MODELS_DIR=models GROWNUPS_LOGIN=off .venv/bin/uvicorn reader.main:from_env --factory  # http://localhost:8000
```

To add words, put them in `tools/make_words.py` and run it. It drops any that aren't said the way they're spelled. Keep real recordings,
scanned pages and lines from published books out of this repo, tests included.

To release, change `VERSION` on `main`, for example to `1.1.0`. CI tests it and publishes `ghcr.io/travisboettcher/reading-with-fox:1.1.0` and
`ghcr.io/travisboettcher/reading-with-fox-voice:1.1.0`.

## Credits

- Voice: [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai, model [CC BY 4.0](https://huggingface.co/kyutai/pocket-tts).
  Jane's voice comes from the VCTK corpus, also CC BY 4.0. The models are downloaded when the app runs and aren't part of the images.
- Text recognition: [RapidOCR](https://github.com/RapidAI/RapidOCR), with PP-OCR models (Apache 2.0).
- Listening: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and `facebook/wav2vec2-lv-60-espeak-cv-ft`.
- Fonts: Andika and Fredoka ([SIL Open Font License](static/fonts/OFL.txt)).
- `reader/words.txt` was checked against the [CMU Pronouncing Dictionary](http://www.speech.cs.cmu.edu/cgi-bin/cmudict), © Carnegie Mellon
  University.

## License

[MIT](LICENSE), except the fonts, which keep their own license.
