# Changelog

All notable changes to `sprezzature-publish` are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.11.0] — unreleased

### Added

- `findable` counts what a generative engine can quote on each money page
  (`scripts/_geo_levers.py`): its figures, how many have a source beside them,
  its quotations and its cited sources, the three levers AGGARWAL et al. (KDD
  2024) measured. `--json` and the API return them under `levers`. `FIND006` now
  also advises a page that states figures and links no source. Prices and years
  are left out. The link of the call to action, a Calendly page for instance, no
  longer counts as a cited source.
- `audit_site` opens the images a page names (`scripts/_pixels.py`, Pillow
  reading the header only). `SITE025` reports a raster image narrower than
  twice its box, soft on a 2x (HiDPI) screen, unless a `srcset` makes up for
  it. `SITE026` reports a declared size whose ratio disagrees with the
  file's: the reserved box has the wrong shape, so the text moves when the
  picture arrives. `SITE027` reports a local `og:image` under 1200x630 or
  far from 1.91:1, which blurs or crops the share card.
- `md_to_html` writes four things on every local image. Its `width` and
  `height` come from the file. A `srcset` pairs it with a `name@2x.ext`
  sitting beside it. Past the first image it loads with `loading="lazy"
  decoding="async"`. A blurred placeholder fills its box until it arrives,
  the job BlurHash does without a decoder script; the image is shrunk to
  16 pixels, then inlined in its CSS background.
- `findable` reads how each declared CTA looks on a money page
  (`scripts/_cta_look.py`). `FIND010` reports a page whose body holds an
  action heavier than the primary CTA, such as a filled button beside a CTA
  left as a text link. Header, nav and footer stay out of the comparison,
  because all the pages of a site repeat them. Under `FIND011`, a CTA is
  reported when its visible label names no action (`Learn more`, `Submit`,
  `En savoir plus`) or opens on filler (`Click here to`, `Découvrez`), with
  the vocabulary of sprezzature-ui's `TELL010` and `TELL011` kept here to
  the declared CTAs.
- `tests/test_the_skill_references_match.py` requires each file of
  `references/` to equal the copy the skill ships. On 2027-01-01 they had
  drifted both ways. The skill's `audit-site.md` lacked `SITE025` to
  `SITE027`, while the repository's `lint-markdown.md` still named a local
  Ollama.

### Changed

- A missing `llms.txt` (`SITE105`), like one without the primary call to action
  (`FIND008`), is now advice instead of a warning. The file is a convenience for
  an agent reading the site. Google says it neither helps nor harms.
- `narrate` probes and runs its engine wrapper through `os_helper.system`.
  The model memo keys go through `os_helper.hash_string` with SHA-256, so
  every reply already stored is found again. The floor rises to
  `os-helper>=5.0.0`.
- The prompt loader reads YAML with PyYAML alone. The stdlib fallback parser
  is gone: PyYAML is a base dependency.

### Changed (breaking)

The command lines follow the suite's CLI contract (lot 7, 2026-12-28), which
bumps the version to 1.11.0.

- **`--json` replaces `--format json`** on `sprezzature-publish-lint`,
  `-audit`, `-cta` and `-findable`; `sprezzature-publish-faq` keeps
  `--format markdown|html` for its section and takes `--json` for JSON.
  Every JSON output is one envelope, `{"ok": true, "data": <result>,
  "error": null}`. The bare array or object of 1.10 now sits under `data`.
  `--format json` is refused with a message that names `--json`.
- **`sprezzature-publish-meta` and `narrate --ai-hints-only`** print their
  JSON inside the same envelope.
- **Exit codes.** The audits (`lint`, `audit`, `cta`, `faq`, `findable`)
  keep 0 for clean, 1 for errors found and 2 when they cannot run. That
  last case now prints one `Error: <type>: <message>` line on stderr, plus
  a failed envelope (`{"ok": false, "data": null, "error": {"type",
  "message"}}`) under `--json`. `meta` exits 1 when the model cannot be
  reached (it was 2). `narrate` exits 1 when its engine is not installed
  (it was 2).
- **Standard output carries the result alone.** `indexes`, `changelog` and
  `icons` write their `→ Wrote` lines on stderr. `audit --fix` lists the
  repaired files on stderr. The audit's routing note, the CTA prompts and
  the "No ctas.yaml yet" hint go to stderr. `narrate` keeps its `OK` line
  on stdout and sends the `ear:` and `takes:` details to stderr.
- **A failure from outside the code** (`OSError`, `ValueError`,
  `ImportError`, `RuntimeError`) prints one `Error:` line on every command
  instead of a traceback; Ctrl-C exits 130; any other exception keeps its
  traceback.
- **Dependencies declare floors only.** `requires-python` reads `>=3.10`, without the `<3.14` it declared since 1.4. `best-engine-ai-helper` and `wallet-helper` lose their `<2`. One ceiling stays, measured on 2026-12-29: `mcp<2.0`. fastapi-mcp 0.4.0 crashes on mcp 2.4.1 (`Server.__init__() takes 2 positional arguments but 3 were given`), while mcp 2.4 pulls cryptography 51, which has no wheel for macOS x86_64. A test fails on any other `<` in a dependency. It replaces `tests/test_a_capped_extra_says_so.py`, which checked that each inherited ceiling was announced.

### Changed

- **The JSON envelope comes from os-helper.** `sprezzature_publish/_envelope.py`, one of the copies each brick kept, is gone. The front door and every script now import `os_helper.envelope` (os-helper 4.4.0, a new base dependency) and print byte-identical output. At import, the lint and the audit still load click and the standard library alone, since os-helper's envelope module needs no other package. A test imports the front door in a fresh interpreter and finds neither requests nor yaml loaded.
- `FormatChoice`, the `--format` type that refuses `json`, now lives in `scripts/_click.py` only. Its message reads `JSON is asked for with --json, not --format json.`

### Fixed

- **A mistyped option answers under `--json`.** The command printed its message on
  stderr and left stdout empty, so a caller parsing JSON got nothing. It now
  prints the failed envelope too. The exit code stays 2.
- **The package installs on an Intel Mac again.** `mcp` pulls `cryptography`,
  whose last wheel for macOS x86_64 is 48.0.1. Above it, the installer compiled
  Rust sources and the whole install failed. Intel Macs now stop at 48.0.1;
  every other machine takes the latest.
- **`indexes` no longer announces what is not a page.** Run after `icons`, as the
  README says, it listed `head.html` in `sitemap.xml` and `llms.txt`, along with
  the pages marked `noindex`. It missed a `blog/` beside `index.html`. It now
  gives the audit's own answer, takes the name of the site from `README.html`,
  refuses a `--root` that does not exist instead of creating it, says when
  `--rss` found no posts.
- A post built beside its Markdown source has one entry in the feed, not two.
- **`cta` keeps the answers given in the terminal.** Without `--write` they were
  asked for, then lost. They go to `ctas.yaml` in the site folder, where `faq`
  and `findable` look.
- **A mistyped `--ctas` stops `cta`, `faq` and `findable`** (exit 2). It read as
  "no plan declared". A plan that cannot be read exits 2 too, not 1 like a
  finding.
- **A page that is not text stops the audit** (exit 2, one line that names it).
  `audit`, `cta`, `faq` and `findable` judged a UTF-16 page as an empty one, or
  left it out of its folder's report. `indexes` refuses it too, `html` skips it,
  `lint` exits 2 when it could read none of the files it was given.
- **`html` names the images to copy.** The pages were written and their images
  were not, with no word said. The 2x twin of an image whose name holds a space
  is found again: the space ended its URL in the `srcset`.
- `faq` keeps the site's own short answer to a question asked in a heading, which
  vanished from the draft when it shared no word with the question. `faq --audit`
  on a site with no FAQ says so, where it said that every FAQ was consistent.
- `lint --fix` leaves the line endings of a Windows file alone. A link to
  `my%20guide.md` finds `my guide.md`. `lint --ai` says when the model did not
  answer.
- `icons logo.svg --raster logo.png` no longer asks for `--raster`. `changelog`
  refuses a `--repos-root` that does not exist. The audit reads a site built under
  a folder named `.private` or `venv`.
- The documents no longer promise a feed of any neighbouring repository.
  `changelog` reads sprezzature's.

## [1.10.0] — 2026-12-19

### Fixed

- **Every model call asks for `mistral-5-nano` when nobody named a model.** `pick_default_model` fell back on best-engine-ai-helper's own default, chosen for any user of that package. It now resolves through `_server.named_model`: `BEST_LLM_TEXT` or `BEST_LLM_VISION` (environment, then saved selection), else `mistral-5-nano`.
- The capped-extra table reads best-engine-ai-helper 1.14.1, the new floor.

### Changed

- **`meta`, `plain`, `faq`, `lint --ai` and `narrate --ai-hints` need only an
  OpenAI-compatible server**, named by `BEST_LLM_BASE_URL` (`OLLAMA_URL` still
  read as an older name): `POST /v1/chat/completions` and `GET /v1/models`.
  `scripts/_server.py` replaces `_ollama.py`, which stays as an alias.
- **Mistral 5 Nano is the suite's one local model** (`mistral-5-nano`), decided by Warith HARCHAOUI on
  2026-12-19; `qwen3-vl:8b` is no longer named anywhere in the code. Requires
  `best-engine-ai-helper>=1.14.1`, the first release on PyPI with its `server` module.

## [1.9.0] — 2026-12-10

### Changed

- `POST /v1/faq` drafts answers with the local model by default, as
  `sprezzature-publish-faq` does; `llm` was false over HTTP and true on the
  command line. When the model cannot answer, the site's own sentences are
  used, as before. Raw HTML written in a Markdown page still passes through to
  the built page, as CommonMark specifies: the site builder trusts its author.

### Fixed

- Narration and read-along leave out `role="tooltip"` elements, as they already left out `aria-hidden` ones. A glossary card written inside the sentence that names its term was read aloud in the middle of that sentence ("only the random seed The integer that initialises the generator…"), and its own full stops cut the sentence, so the page carried more markers than the narration had cues.
- The check of a delivered page (`disagreements`) skips the same hidden elements, so a narrated page with glossary cards no longer reports its correct sentences as misaligned. The space the walker leaves where a card was taken out ("seed , the number") is ignored on both sides.
- **A folder of Markdown as people leave it builds a correct site** (`md_to_html`). A Latin-1 file is reported and skipped rather than stopping the build; a symlink to a file elsewhere builds; front matter behind a byte-order mark or CRLF line ends stays off the page; a `# comment` in a code fence is no longer the title; the meta description is plain words, cut at a word; an Arabic or Hebrew page carries `dir="rtl"`; `[guide](guide.md)` points at `guide.html`; `.venv/` and `node_modules/` under the source tree are not walked. Front matter `title:` and `description:` now win.
- **The indexes hold to their specifications** (`site_indexes`, `changelog_feed`). A control character no longer makes the XML unreadable; the sitemap uses the default namespace (no `ns0:`); URLs are percent-encoded (RFC 3986); the Atom `<id>` is the feed's own URL and no longer changes every day (RFC 4287 §4.2.6); the feed names an author; `lastmod` is the day a page changed, not the day of the build; a Markdown source built to an HTML page is listed once, as the page. An HTML description is read with a parser, so `L'équipe` is no longer cut at its apostrophe.
- **`--fix` keeps what it cannot derive** (`audit`, `findable`, `faq`). A page that is not UTF-8 is never rewritten; a written `robots.txt` keeps its rules and only gains a missing `Sitemap:` line; the repaired sitemap is the one the audit expects (no `noindex` page, no fragment, every page of an emitted site); only icon and manifest links come from a `head.html`; a folk GEO tag is removed whatever its attribute order.
- **The head is read as a browser reads it.** An inline SVG's `<title>` no longer joins the page title; `rel="alternate icon"` counts as a favicon; a page that omits the optional `<head>` tag is not reported as headless, and `--fix` places its lines before `<body>`.
- **Untrusted input cannot stall the API or crash a command.** YAML is read without aliases (a 355-byte alias bomb held `/v1/cta` for eight seconds); a `ctas.yaml` written as a list gives a message; a CTA given as a bare URL is kept; `/v1/lint` with `name: ".."` answers; `/v1/findable` skips include fragments as the command does.
- **Generated links are safe.** A FAQ answer link keeps a label holding `]` and a URL holding `)`, and drops any scheme other than `http`, `https`, `mailto` and `tel`.
- `/v1/render` takes the command line's defaults: KaTeX from the CDN (it loaded `katex.min.css` relative to the saved page, so no formula rendered) and the page language detected, not `en`. It accepts `katex_base`.
- `changelog_feed` dates a release by the date before its title, and only by a date that exists.
- `sprezzature-publish-icons` enlarges a small logo to fill the large icons, refuses a theme colour that is not hexadecimal (it was written into `head.html` as given), and treats a missing source as a usage error.
- `sprezzature-publish-meta` fetches through the audit's fetch: declared charset, User-Agent, 5 MB cap, and a message for an HTTP error.
- `readalong` refuses an `--out` that would overwrite its input, and a page that is not UTF-8; `sprezzature-publish-mcp` reports a non-numeric `SPREZZATURE_PUBLISH_PORT` as a usage error.
- `scripts/_vtt.py` carries sprezzature-audio's fix of 2026-12-10: a cue's text can no longer end the cue or open markup. The read-along reader spells out the character references the writer now uses.
- Generated pages set their colour scheme before the first paint, and the theme button's accessible name contains its visible label (WCAG 2.5.3).

### Added

- `SITE017`: a relative `canonical`, `og:image` or `og:url`. `--fix --og-image card.png` resolves the value against `--base-url`.

## [1.8.0] — 2026-11-27

### Added

- **`unpublished:` in `ctas.yaml`.** A list of site-relative paths or globs (`[films.html, fr/films.html]`) for pages that sit in the folder but are not online. `findable`, `cta` and the FAQ audit skip them, and the sitemap check (`SITE103`) no longer expects them. `render_ctas_yaml` writes the list back. On sprezzature.ai, a page held back from the deploy was an error twice (`FIND003`, `SITE103`) and a warning twice more.

### Changed

- **A page that is `noindex` on purpose is not a money page.** A page that carries a CTA but asks not to be indexed (the thank-you page after a payment) no longer counts as a money page, so it draws no `FIND002`, `FIND003` or `FIND005`. `FIND002` now speaks of a CTA's landing page, which stays a money page whatever its robots meta says, and is still an error when it is `noindex`.

## [1.7.3] — 2026-11-22

### Removed

- A name taken out of the acknowledgements in two test fixtures (`tests/fixtures/cta/sprezzature/`), and out of the repository history. Earlier source archives carried it; they are withdrawn.

### Added

- Every command line ends its `--help` on one line, after a blank one: `⭐️ on GitHub: https://github.com/warith-harchaoui/sprezzature-publish`. A test checks it for each console script. README.md and LISEZMOI.md carry one invitation to star the repository, right after the paragraph that says what the tool does.

## [1.7.2] — 2026-11-21

### Added

- **A FAQ section the model drafted says so, in a `<meta name="generator">`.** `sprezzature-publish-faq` (HTML and Markdown output) puts `<meta name="generator" content="généré avec l'aide de l'IA de sprezzature par deraison.ai / generated with the help of sprezzature AI by deraison.ai">` in front of the section when at least one answer came from the model, and the JSON output gains a `generator` key. An extract or an existing answer carries nothing. A `<meta>` is never rendered: nothing visible changes.
- **Narrations are tagged by the voice's package.** The audio file written for a read-along carries the same sentence in its own metadata (comment tag, `ai_generated_fr`, `ai_generated_en`) and `narration.vtt` a `NOTE` block before the first cue: that is `sprezzature-audio` 1.11.2, now the floor. Nothing is audible, nothing is shown.

### Left alone

- `plain-language` and `meta` print to standard output, with no file and no header to carry a mention.

## [1.7.1] — 2026-11-19



### Changed

- The licence line reads `Copyright (c) 2026, Warith Harchaoui` in LICENSE, README.md and LISEZMOI.md; the licence is unchanged, BSD 3-Clause.
- The project name is written `sprezzature`, all lowercase, even at the start of a sentence, in every displayed string and document (API title, MCP server description, comments, examples). Code identifiers such as `SprezzatureCommand` and `SPREZZATURE_*` do not change.
- **Helper dependencies capped at their next major.** `best-engine-ai-helper<2`, and where they were open `vocal-helper<6`, `video-helper<3`, `audio-helper<3`: AI Helpers moved several majors in two weeks (vocal-helper 3 → 5), and an open bound let a future major land unannounced. Checked against the current releases on 2026-11-16: the suite passes.
### Changed

- The dark-mode link blue of the generated pages is `#0091FF`, Apple's
  dark-mode blue of June 9, 2025 (was `#0A84FF`), in step with the
  corporate palette of [deraison.ai/colors](https://deraison.ai/colors/),
  the source of truth for every colour in the suite. The "how it works"
  diagram is redrawn in the same colours.

## [1.7.0] — 2026-11-12

### Added

- **The skill ships inside the package.** `SKILL.md`, its references and its
  trigger catalogue now live in `sprezzature_publish/skill/` and travel in
  the wheel, so one `pip install sprezzature-publish` carries all five
  surfaces: the library, the command line (click), the web service (FastAPI,
  with the `Dockerfile` and `docker-compose.yml`), the MCP (Model Context
  Protocol, the protocol through which AI agents call tools in English)
  server mounted on it by fastapi-mcp, and the skill. Until now the skill
  lived only in the `sprezzature` hub.
- `sprezzature-publish-skill`, also reachable as `sprezzature-publish skill`
  and `make-site skill`, reports whether the copy an agent reads is in step
  with the package; `--install` copies it into `~/.claude/skills`
  (`--agent opencode` for `~/.opencode/skills`) and moves a superseded copy
  aside to `skills-superseded/`; `--path` prints where pip put it.
- `sprezzature_publish.skill_path()` returns the skill folder.

### Documentation

- README and LISEZMOI describe the five surfaces, the skill and its
  command, `sprezzature-publish tools`, and say that `--help` after a tool
  name on the front door shows only the one-line summary: the full options
  are on the tool's own command (`sprezzature-publish-lint --help`).
- `EXAMPLES.md` gains the four tools it never showed: `audit`, `cta`, `faq` and
  `findable`, plus the skill.
- `TRIGGERS.md` no longer routes "render the diagrams" to `html`, which has not
  drawn a diagram since 1.6.0.
- The 1.6.0 entry below named a route `POST /v1/html`; the route is
  `POST /v1/render`.

## [1.6.0] — 2026-11-08

### Removed

- **Mermaid is gone.** `mmdc` could compute a wrong viewBox, and the diagram
  came out cropped and without its labels. The `mmdc` dependency,
  `render_mermaid_block`, `have_python_mmdc`, `have_node_mmdc`, the
  `--render-mermaid` option and `--out-dir` (it only named where those PNGs
  went), the `lint_file(render_mermaid=, out_dir=)` arguments, the
  `.mmd` / `.mermaid` files in the lint and the pre-commit hook, the
  Mermaid-label prompt of `lint --ai`, and the `html` PNG rendering.

### Changed

- **`MMD001` changes meaning.** It was an error, "failed to render". It is
  now a warning on every fenced Mermaid block, which says to draw the
  diagram with `sprezzature-figures render flowchart` and embed the SVG (Scalable Vector Graphics, an image made of shapes, sharp at any zoom). The
  exit code does not move.
- `sprezzature-publish-html` leaves a Mermaid block on the page as code and
  says so in the result for that file. The route `POST /v1/render` no longer
  answers 502 about a diagram.

### Fixed

- `lint_file(path)` and `convert_one(src, out_dir)`, the calls the package
  docstring shows, raised `TypeError`: their options now have defaults.
- The MCP server announced its description as its version, because
  `fastapi-mcp` passes it in that slot. `serverInfo.version` now says the
  version and the description goes to `instructions`.
- `indexes --help` left `articles/` out of the auto-detected blog folders.
  `icons --help` showed an SVG example that writes only `favicon.svg`.

## [1.5.1] — 2026-11-06

### Fixed

- **`findable` recognises a site served under a directory.** `_page_url`
  wrote `/index.html` where the sitemap and the canonical say `/saggio/`,
  so `FIND003` and `FIND004` fired on every page of deraison.ai/saggio. The
  prefix comes from `--base-url`, or from the sitemap when every address
  lives under one directory whose home page is listed.

## [1.5.0] — 2026-11-05

### Added: lessons from a real site (deraison.ai, 2026-11-05)

- `FAQ005` (warning): an answer longer than three sentences or 80 words, or
  whose first sentence does not name the organisation from `ctas.yaml`.
  `audit_faq(pages, organization=...)`; `faq --audit` and `findable` pass it.
- `references/faq-aeo.md`: one FAQ per money page, never the same question
  twice, markup on the page it describes; the anatomy of an answer; the
  questions a services firm is asked; the calibration site and what is
  still open.

### Fixed

- `changelog` listed seven bricks by hand: ui, publish and video, added
  later, never had an entry in the sprezzature.ai feed. The list now comes
  from the hub's `SKILLS.txt`.
- `changelog` wrote its feed to `~/web` by default: the path still assumed
  the module lived inside the hub. It now defaults to the hub's `web/` beside
  this clone.
- `meta`, `plain` and `faq` asked the model, in their language line, to
  write "the alt text in English" (or in French, and so on): the line was
  copied from the alt-text tool. It now asks for prose in that language.
- `meta`, `plain`, `faq`, `narrate --ai-hints` and `lint --ai` now send every
  model call to the server `OLLAMA_URL` names, through
  `best_engine_ai_helper.llm.chat(engine=...)`. The error message named
  `OLLAMA_URL` while `chat()` resolved its own server; `lint --ai` posted to
  Ollama by hand, outside best-engine altogether. Floor
  `best-engine-ai-helper>=1.11.0`, the first with `engine=`.
- `audit` and `findable` read a hand-written site as it is: an include
  fragment (`head.html`) is not a page (`SITE000`); a `noindex` page is not
  missing from the sitemap (`SITE103`); a sitemap URL is stale only when no
  file serves it, so a `fr/` tree outside the generator's folders is no
  longer "gone" (`SITE104`).
- `faq --audit`: `3.10` is a version, not three hundred and ten; a single
  digit, a standard's number (`ISO 3166`) and a number inside code
  (`min-h-11`, in Markdown backticks or an HTML `<code>`) are not claims to
  source (`FAQ001`). An answer quoting an element (`<div>`) no longer disagrees
  with its own markup (`FAQ003`).
- Upper-case Markdown notes below the root (`css/BUILD.md`) are not pages;
  `README.md` and anything at the root still are.
- `sprezzature-publish -V` was a usage error; the front door now answers
  `-V` and `--version` like the thirteen tools.
- The last answer of a heading-based FAQ ran on into the call to action
  after it; it now ends when the FAQ's container closes.
- A question written as a heading inside `<summary>` was read twice.
- The extractive fallback quoted bibliography notes as answers; passages
  under reference headings no longer enter the corpus.
- When the model was unreachable, `meta` and `plain` said to run
  `best-engine-ai-helper pull` "for this machine's model". That pulls the
  best model for the hardware, while both tools ask for one fixed tag; the
  hint now names it (`ollama pull qwen3-vl:8b`). `lint --ai-model` said its
  default was hardware-picked; it is that same tag.
- Three import guards (`meta`, `plain`, `narrate --ai-hints`) told a reader
  to install the `[prose]` extra, which no longer exists.
  `tests/test_no_message_names_a_missing_extra.py` holds every `[name] extra`
  in the code against `pyproject.toml`.

### Docs — the prose says what the code does

- **The default voice is Chatterbox, not Kokoro.** Left without `--engine`,
  `narrate` asks speaker-helper's router, which answers Chatterbox in English
  and in French. README, LISEZMOI, `references/audio-narration.md` and the
  skill called Kokoro the default and installed its model files, so the
  documented two lines installed one engine and ran another. They now install
  `--engine chatterbox` and name Kokoro as the light one, taken on purpose.
- `references/plain-language.md` said the model is chosen for the machine
  and pulled by `best-engine-ai-helper pull`; it is `qwen3-vl:8b`, called
  through best-engine-ai-helper, and pulled with `ollama pull`.
- `references/audit-site.md` counted six rules needing the CTAs (calls to action, the buttons a site wants clicked) with no spec
  behind them; with `FAQ005` there are seven.
- The README figure said the lint has no dependencies and that everything
  heavier is an extra named after its tool; the lint needs click and the
  standard library, and there are no feature extras. It also promised an MP3
  where the default is WAV (Waveform Audio File Format, uncompressed audio). Text changed in both languages, figure redrawn.
- README and LISEZMOI said `requests` is what `lint --ai` uses; it goes
  through best-engine-ai-helper, imported only under `--ai`. `LANDSCAPE.md` and
  `PAYSAGE.md` said a reader who wants only pages never installs a text-to-speech
  stack; `sprezzature-audio` is a base dependency, so it is installed and
  never loaded.
- The lint's docstring promised plain-language suggestions under `--ai` and a
  `--fix` for code-fence languages; neither exists.
- The hub's copy of the skill references lagged the package: `audit-site.md`
  lacked `FAQ005` and the 1.5.0 rewordings, and `faq-aeo.md` was missing. Both
  are copied over, and the skill lists `faq-aeo.md` and every lint rule
  family (`MDX`, `MMD`).

## [1.4.1] — 2026-11-05

### Fixed — the tools listing

- `sprezzature-publish tools` cut each summary at the first "."; `indexes`
  read "robots." and `cta` "write ctas.". It now stops at the end of the
  first sentence, and a test keeps both file names whole.

### Docs — the prose says what the code does

- **Four documented command lines did not run.** `-html README.md docs/`
  (one positional argument, not two), `-indexes site/` (it takes `--root`),
  and `-readalong` without `--out`, or `--check` without `--narration`, in
  README, LISEZMOI and `EXAMPLES.md`. `tests/test_the_documented_commands_run.py`
  checked that every flag existed, so all four passed; it now hands each line,
  continuations joined, to the tool's own click parser, also reads
  `references/*.md`, and fails on a command no console script installs.
  `readalong.usage_problem` is the mode check the tool and the test now share.
- **References caught up with renames and the folded extras.**
  `sprezzature-publish-md-to-html` and `-narrate-post` became `-html` and
  `-narrate`; `make-alt`, `alt_from_ollama.py`, `captions_from_whisper.py`
  and `lint_a11y.py` became the neighbours' console scripts; `mmdc` is a base
  dependency rather than a requirements file; the lint prompts live in
  `scripts/prompts/`. Claims with no code behind them are gone: a
  `--user-agent-block` flag, a "click here" lint rule, a validator rejecting
  long descriptions, a near-duplicate title check, `--fix` repairing code
  fence languages.
- **The voice is `sprezzature-audio`.** README and LISEZMOI sent readers to
  `speaker-helper`; it is what sprezzature-audio runs on, not the door.
- **LISEZMOI caught up with README**: Python, HTTP (HyperText Transfer Protocol, how a program asks a server for data) and container sections,
  eight MCP tools named, French non-breaking spaces. `sprezzature-publish-changelog`
  is described as what it is, one feed from every sibling repository's
  changelog, not posts. `LANDSCAPE.md` / `PAYSAGE.md` count thirteen tools and no
  longer say the audit is unreleased.
- Help text and messages: `-plain`, `-meta` and the 503s of `/v1/render`
  and `/v1/plain` no longer point at extras or a script path that a
  `pip install` does not have; `-narrate`, `-readalong` and `-changelog`
  show their examples under their command names.

### Fixed

- **speaker-helper 0.15 turned the suite red without touching it.** Its
  catalogue gained `audio8` (Edge0's Audio8-TTS-Realistic, a French-only
  operating point, MLX (Apple's machine-learning framework) on Apple Silicon behind speaker-helper's `[audio8]`
  extra), and sprezzature-audio ships no wrapper for it, so
  `test_every_engine_the_router_can_answer_is_one_this_package_can_invoke`
  failed. `audio8` is now named in `NOT_WRAPPED_ON_PURPOSE` with that reason;
  no wrapper is added.

### Removed

- **`scripts/requirements-*.txt`**, five files nothing installed from: their
  contents have been base dependencies since 2026-11-01, and the only
  pointers to them were two docstrings and an error message, now saying so.
  `MANIFEST.in` and the package data stop shipping them.
- **The "needs [extra]" branch of `sprezzature-publish tools`.** There is no
  extra left to name, so it could only print `ready` or `unavailable`, which
  it still does; a test now runs the listing.

### Added

- **`tests/test_the_light_tools_stay_light.py`.** `CODING.md` promises that
  `lint_markdown`, `site_indexes` and, now written down, `audit_site` import
  only click and the standard library at module level. Since every heavier
  package is in the base install, nothing caught a slipped import any more.

## [1.4.0] — 2026-11-04

### Changed — click only, and the container serves `/mcp`

- **Every command is click now.** `sprezzature-publish-lint`, `-html`,
  `-icons`, `-indexes`, `-changelog`, `-narrate`, `-readalong` and the
  `sprezzature-publish-mcp` server built argparse parsers; they are click
  commands through `scripts/_click.py`, with the same flags, defaults,
  choices, positional arguments, `-V/--version` and exit codes (a usage
  error still exits 2). `main(argv=None) -> int` keeps its signature, and
  `narrate_post.parse_args()` still returns the parsed flags. Example lines
  in `--help` keep their layout. `scripts/_argparse.py` had no caller left
  and is deleted. `tests/test_every_command_is_click.py` runs every console
  script's `--help` for click's `Usage:` line and fails on any
  `import argparse` in the package.
- **A bad `--bg` colour is a usage error.** `sprezzature-publish-icons --bg zz`
  ended in an `argparse.ArgumentTypeError` traceback, because the colour was
  parsed after the parser; it now exits 2 with the message.
  `favicons.parse_hex` raises `click.BadParameter`.
- **The Docker image serves the MCP endpoint.** Its `CMD` ran
  `uvicorn sprezzature_publish.api:app`, and `/mcp` is mounted only when
  `sprezzature_publish.mcp` is imported, so the container answered `/v1/...`
  and `/health` and had no `/mcp`. It runs `sprezzature-publish-mcp --host
  0.0.0.0 --port 8000` now, which serves both on one port; `docker-compose.yml`
  says the same command out loud.
- **The lint's promise, told truthfully.** README, LISEZMOI, `EXAMPLES.md`,
  `TRIGGERS.md`, `CODING.md`, `CONTRIBUTING.md`, `LANDSCAPE.md` and `PAYSAGE.md` said the lint and the
  indexes had no dependencies at all. They need click and the standard
  library, nothing else (the lint picks up `requests` for `--ai` when it is
  there), which is what keeps the lint fit for a pre-commit hook. The same
  pages stop sending readers to extras that were folded into the base on
  2026-11-01.


### Added — search, generative and answer engine optimization, ordered by the call to action

Three tools on one reader, so a site is read once and judged by what it is
for. The research behind every choice, with its sources, is in
`references/seo-essentials.md`.

- **`sprezzature-publish-cta`** (MCP `find_calls_to_action`, `/v1/cta`). The
  declared calls to action are the first input of everything below, **asked,
  not guessed**: detection offers what the site already links to, the author
  picks, `ctas.yaml` records it, and every page is checked against it
  (`CTA000`–`CTA002`). Rules only, prominence judged relative to the page, so
  Tailwind, Framer's inline styles and Bootstrap read the same. Measured on
  34 hand-labelled (page, destination) pairs from two real sites: precision
  and recall 1.00, with recall held per kind so a whole category cannot
  vanish under a global floor. Path patterns (`/book`, `/pricing`) count only
  on the site itself: `tobyord.com/book` is a book.
- **`sprezzature-publish-faq`** (MCP `build_faq`, `/v1/faq`). Most sites have
  no FAQ, so this **builds** one: questions from a hint file, the site's own
  FAQs, a buyer's checklist and its question headings, ranked by the CTA (call to action, the one button the site wants clicked);
  answers grounded in the site's passages (BM25, standard library), drafted
  by the local model or extracted, and **thrown away if they state a number
  no cited passage states**. What the site cannot answer goes to a gap
  report. The `FAQPage` JSON-LD (JSON for Linked Data, JSON being JavaScript Object Notation: a hidden block telling search engines what the page is) is built from the visible text, never the
  other way round. Audit `FAQ001`–`FAQ004`; `--fix` rewrites the markup of
  `.html` pages only.
- **`sprezzature-publish-findable`** (MCP `report_findability`,
  `/v1/findable`). One report: the `SITE`, `CTA` and `FAQ` rules plus
  `FIND001`–`FIND009`, money pages first, each finding tagged `seo`, `geo`
  and/or `aeo`. A `noindex`, a `nosnippet`, a missing sitemap entry or a
  canonical pointing elsewhere is an **error on a money page** and a choice
  anywhere else.
- **`sprezzature-publish-indexes --offer … --cta LABEL=URL`**: `llms.txt`
  leads with the offer and a "Next step" section carrying each CTA's own URL,
  and the pages that carry a CTA come first in `llms.txt` and
  `llms-full.txt`.
- One reader for every format a site keeps content in: HTML, PHP (PHP: Hypertext Preprocessor, the language a server runs to build each page on request) templates
  (code blocks dropped, line numbers kept), Markdown, JSON and YAML (YAML Ain't Markup Language, a settings file edited by hand) data.
  The booking button of the calibration site lived in `layouts/nav.php`.

### Fixed — claims the sources no longer support

- `FAQPage` is no longer offered to the meta drafter as a `schema_type`, nor
  listed as a page kind in `references/meta-tags.md`: Google stopped showing
  FAQ rich results on 2026-05-07.
- `SITE011` no longer says generative engines read structured data; Google
  says generative search needs no special markup. `SITE105` no longer calls
  `llms.txt` the file generative engines look for: Google says it neither
  helps nor harms.
- `pyyaml` is a declared base dependency; it arrived only through
  best-engine.

### Changed — one `pip install`

**Everything this package does now installs with it.** 9 extras became
**one**, and it is not a feature: `[dev]` is the test toolchain.

  The lint, the renderer, the icon set, the local-model tools, the narration and
  both surfaces. The base was **one** dependency, so `pip install
  sprezzature-publish` gave a lint and nothing else — and `[all]` named four of
  the eight, so even "install everything" did not.

  `requires-python` becomes `>=3.10,<3.14`: `sprezzature-audio`, now a base
  dependency, declares `<3.14` at the version named here. The hub's own guard
  dictated that edit by name.

Measured across the suite before touching anything: **59 extras over eleven
repositories**, and **six bricks whose base was a single dependency** — so
`pip install <brick>` installed almost nothing and did almost nothing, and
choosing the right extra was a thing a reader had to know *before* the package
could do its job. Here the base goes from **1** to **14**
dependencies.

All eleven unions were dry-run resolved in a clean venv before any manifest was
edited, so this is a measured feasibility and not an optimistic one.

### Fixed — the places that encoded the extras

Install lines, error messages, docstrings, the `Dockerfile`, the CI (continuous integration, the checks GitHub runs on every push) workflow and
the README/LISEZMOI install sections all named extras that no longer exist. pip
treats an unknown extra as a **warning and exits 0**, so none of these would
have failed loudly: they would have quietly installed nothing.

The hub's `test_no_document_promises_an_extra_that_does_not_exist` found the
cross-repository ones — a document in one brick naming another brick's extra —
which no per-repository pass would have caught.

### Removed

- **`kyutai` leaves `ENGINES` and `DEFAULT_VOICE`.** `sprezzature-audio` 1.8.0
  dropped the wrapper, the console script and the `[narrate-kyutai]` extra, so
  offering the name here would have printed an install line for an extra that
  no longer exists.

  The engine itself stays in `speaker-helper`'s catalogue, which is where the
  engine list belongs. Measured before removing the wrapper: kyutai has
  exactly one operating point (French), and swept over five conditions and
  five languages the router answered **chatterbox** everywhere it answered at
  all — never kyutai. Not wrapping it costs nothing.

### Changed

- **`test_every_engine_the_router_can_answer_is_one_this_package_can_invoke`
  gains `NOT_WRAPPED_ON_PURPOSE`.** Its invariant was "every catalogue engine
  has a wrapper here", so dropping the kyutai wrapper broke it — correctly,
  because an unwrapped engine the router could answer is a real hazard.

  Rather than weaken the check, the exemption is **enumerated**: the engine by
  name, with the reason and the measurement. A new catalogue entry still
  fails. A stale exemption fails too — a second assertion requires every
  exempted name to still be in the catalogue, because an exemption for an
  engine that no longer exists hides the next real one. Sabotage-checked:
  removing `kokoro` from `ENGINES` fails with the name in the message.

### Fixed

- **Three stale or wrong statements in the `[narrate]` dependency comment**,
  all measured against the index on 2026-11-01 and none of them visible from
  inside this repository.

  It said `sprezzature-audio[narrate]>=1.3.0` "resolves to 1.4.0". It resolves
  to **1.5.0** — the highest version satisfying the floor, not the lowest.

  It did not say that **the index is two releases behind this checkout**:
  `sprezzature-audio` is 1.8.0 in its working tree and stops at 1.5.0 on PyPI,
  because 1.6.0 and 1.7.0 were never uploaded. So anything verified by running
  the siblings side by side describes the checkouts, not what `pip install`
  gets.

  And it did not say why the `speaker-helper` floor **cannot** be raised here.
  Audio raised its own to `>=0.14.1,<1` the same day, because the offline
  ratification table that pins chatterbox for French only exists from 0.12.0
  and an older router routes differently while importing fine. That floor
  reaches this package transitively and only once audio is published: every
  audio version on the index today names `speaker-helper>=0.8.0`, so no floor
  writable here can reach 0.14.1, and pointing at `>=1.8.0` would make
  `[narrate]` unresolvable. The comment is now the handle for that decision
  rather than silence about it.


### Added

- **`narrate_post.py` can ask for the container it wants**, as
  `--audio-format` (default `wav`, unchanged) and `--bitrate`. Its docstring
  promised `out_dir/<slug>.wav` "(or .mp3)" and no code path produced the
  second, so every caller re-encoded downstream with its own ffmpeg flags.
  Sixteen narrations on the deraison site did exactly that, carrying
  `-codec:a libmp3lame -b:a 64k -ar 24000 -ac 1` in a shell script, which is
  knowledge that belongs in the audio packages and nowhere else.

  Nothing is encoded here. The flag reaches `sprezzature-audio`, which asks
  `speaker-helper` for the container, which asks `audio-helper` for the codec.
  The report the wrapper prints names the file that was actually written, so
  the manifest records the container that exists.

  Both flags are forwarded **only when asked for**: argparse rejects an
  unknown flag outright, so sending a WAV default to a wrapper older than
  sprezzature-audio 1.7.0 would fail a whole narration over a request that
  matches what it already does. Same restraint as `--lexicon`, same reason.

- **`sprezzature-publish-audit`: the return trip.** Nine tools wrote
  something; one audited, and it audited the Markdown from *before* the
  render. Nothing read back what had been emitted — and nothing served the
  commonest case of all: a site that already exists, in HTML, with no
  Markdown source behind it.

  It takes a directory, a single page, or a live URL, and reports what will
  keep a search engine, a share card or a generative engine from finding the
  page: `<head>` meta, Open Graph, Twitter Card, JSON-LD, icon and manifest
  links, `robots.txt`, `sitemap.xml`, `llms.txt`, a feed, and the icon set on
  disk. `--fix` writes back only what is **derived**: the canonical URL from
  `--base-url`, `og:*` and `twitter:*` mirrored from the title and
  description the page already carries, the icon links from the `head.html`
  that `favicons` wrote and nobody pasted, and `robots.txt` / `sitemap.xml`
  regenerated through `site_indexes` itself. The wording of a title, the
  choice of an `og:image`, the body of a JSON-LD block: reported with the
  command that drafts them, never written. A URL is reported, never
  repaired.

  Image alt text is not here and will not be: `sprezzature-accessibility`
  already reads raw HTML and drafts the missing alt. Every report says so,
  so that a clean one does not read as "my site is fine".

  Reachable as a library (`scan_page`, `audit_page`, `audit_indexes`,
  `plan_insertions`, `apply_fix`), as `POST /v1/audit`, and from there as an
  MCP tool.

  Every rule cites a specification or the search engine's own documentation,
  and the three that have none say so: `references/audit-site.md` carries the
  table rule by rule — WHATWG (Web Hypertext Application Technology Working Group, where browser makers write the HTML standard) HTML, RFC (Request for Comments, the numbered documents that define internet standards) [6596](https://datatracker.ietf.org/doc/html/rfc6596)
  (canonical), [RFC 9309](https://datatracker.ietf.org/doc/html/rfc9309)
  (robots.txt, an IETF (Internet Engineering Task Force, the body that writes internet standards) Proposed Standard since 2022),
  [sitemaps.org 0.9](https://www.sitemaps.org/protocol.html),
  [ogp.me](https://ogp.me/), X Cards,
  [JSON-LD 1.1](https://www.w3.org/TR/json-ld11/),
  [Web App Manifest](https://www.w3.org/TR/appmanifest/) of the W3C (World Wide Web Consortium, the body that publishes the web's standards), Apple's
  web-app configuration guide, RFC 4287 / RSS (Really Simple Syndication, a feed a reader app follows) 2.0,
  [llmstxt.org](https://llmstxt.org/). Two tests keep the code and the
  citations from drifting apart in either direction.

  Reading Apple's own guide changed a rule: manifest icons take precedence
  *only* when no `apple-touch-icon` is declared in the head, so a page
  carrying a manifest and no `apple-touch-icon` has made a supported choice.
  That finding is a note now, not a warning.

### Fixed

- **The maskable icon put artwork outside the safe zone.** The W3C Web App
  Manifest defines that zone as "a circle with center point in the center of
  the icon and with a radius of 2/5 (40%) of the icon size", and says a user
  agent `MAY` make every pixel outside it transparent
  ([§ icon masks](https://www.w3.org/TR/appmanifest/#icon-masks)).
  `favicons.py` placed the artwork in a centred *square* covering 80 % of the
  canvas — corners 56.6 % of the icon size from the centre, outside the
  circle — under a docstring promising it stayed fully visible. Both could
  not be true. `MASKABLE_SAFE` is now derived from the spec rather than
  chosen: `sqrt(2) × 0.4 ≈ 0.5657`, the largest centred square that fits
  inside the safe circle. Logos come out visibly smaller than the common
  80 % convention; that convention is right about the usual round mask and
  silent about the rest, which the spec is not.

- **`discover_pages` read only Markdown under `docs/`.** A site whose docs
  are HTML was absent from every sitemap this package ever generated. Both
  suffixes now, with the directory allowlist unchanged — a stray page under
  `logs/` is still not a page.

- **`kyutai` joins the engines `--engine` accepts**, and `--lexicon` is
  forwarded to whichever engine runs. Both arrived in `sprezzature-audio`
  with `speaker-helper` 0.11.

  Kyutai is the French answer: a Paris lab's `tts-1.6b-en_fr`, which renders
  French natively where the other three reach it through an English-first
  pipeline. It is not the default, and the licence bar `narrate_post` already
  states is why — its code is MIT (Massachusetts Institute of Technology licence, a short permissive one) and its weights CC-BY-4.0, permissive but
  not "Apache-2.0 in code *and* weights". Ask for it by name on a French page.

  The lexicon is the one that changes a reading. A post about this suite is
  full of words no engine can work out — WebVTT, RTTM (Rich Transcription Time Marked, a file of who spoke when), OKLCH (a colour space: lightness, chroma, hue), GMTED2010 (Global Multi-resolution Terrain Elevation Data 2010, a world elevation dataset) — and
  each engine guesses differently, so the same page narrated twice does not
  say the same words. `--lexicon` states them once.

- **`ENGINES` is the list of wrappers that resolve, and nothing more.** An
  earlier note in this section argued the opposite: that the router decides
  about *speech* while this list decides what the package is willing to
  install by default, the licence bar being the difference. The argument was
  coherent, and superseded below — the list is no longer a ranking and no
  longer carries a default, because the choice is not made here.

### Fixed

- **A probe whose deadline was shorter than the thing it probed.**
  `_engine_is_available` runs a wrapper's `--check` as a subprocess and gave
  it 30 seconds — the number chosen when kokoro was the only engine, whose
  probe answers in 0.4 s warm. `narrate_chatterbox --check` measures 11 s warm
  on the same machine, importing torch, torchaudio, transformers and perth
  before it can answer at all, and has been seen past two minutes under load.
  So the probe was killed, sometimes, and `narrate_post` printed
  `engine 'chatterbox' is not installed` above an install command the reader
  had just finished running.

  A 30-second deadline there measured the machine's load and reported it as a
  missing installation. `ENGINE_PROBE_TIMEOUT_S` is 600 s now and
  `SPREZZATURE_ENGINE_PROBE_TIMEOUT` moves it; the cost of being generous is
  nil, since the subprocess being timed is about to be asked to synthesise
  several thousand words.

  And a deadline reached anyway is reported as **available**, not absent. The
  two are not symmetric: a wrapper still importing is a wrapper that is
  there, and if something really is wrong the honest report is the one the
  real run prints with the wrapper's own stderr attached — not a verdict
  reached by a stopwatch. Failure to *launch* (`OSError`) still means absent,
  which is a different observation and stays one.

- **`--engine` decided what it should have been asking.** It defaulted to
  `kokoro`; it defaults to nothing, and `speaker-helper`'s router answers from
  the language and the offline condition. The old default was defensible right
  up to the moment it differed from the router, and then the disagreement was
  silent: the page is narrated, the cues line up, nothing fails, and the voice
  is simply not the one the suite chose. Naming `--engine` still overrides,
  which is the difference between a default and a decision.

  Two honest limits are written down where they live. Without `--lang` the
  page's language is not known when the question is asked — it is detected
  further down, from the assembled segments — so the router is asked about
  English; harmless while offline routing answers the same engine in every
  language, and `--lang` makes the question exact. And the router's catalogue
  lives in another package and grows there, so an answer this orchestrator has
  no wrapper for now gets named as such instead of falling through to an
  install hint for an extra that was never published.

- **A lone `»` was narrated as a sentence.** `_SENTENCE_END` required
  whitespace after the closing mark, and `closers` is greedy: on
  "« Une question ? »" it took " »" first, found nothing for `\s+`, backtracked
  to *zero* closers, matched the space before the quote, and left the quote
  standing alone. The same sentence with text after it split correctly, which
  is why it survived — it only fires when the quote closes the block. The gap
  now accepts the end of the block as well as whitespace.

  Four cues of a bare "»" had reached the French narrations: 120 ms of nothing
  under kokoro, and under chatterbox's multilingual model an alignment
  watchdog that dies on anything near three tokens. `_merge_orphans` is the
  belt to that brace — any fragment carrying no letter and no digit folds into
  its neighbour, backwards by preference, since a closing mark belongs to what
  it closes. Each of the two is pinned by its own test, because each one alone
  is enough to make the other's removal invisible.

### Fixed

- **A cache test pinned an absence.** `test_a_row_without_a_language_is_read_again`
  asserted `returncode == 2` because no engine was installed anywhere it ran;
  once `speaker-helper` started shipping the backends, the same cache miss
  reached a real synthesis and exited 0, and the test failed on a machine
  where everything was working. What it means to assert is that the cache did
  not answer, so that is what it asserts; what happens after the miss is a
  fact about the machine.


### Fixed

- **A narrated page is read in one language now, because the orchestrator
  says which.** `narrate_post` worked the language out from the whole text
  already, and used it only to decide what `speakable` spells out. It never
  told the engine. An engine told nothing detects the language of **each
  block** and picks a voice per block, and a voice *is* a language here: it
  chooses the phonemiser, so French read by an English voice is not an
  accent, it is an American spelling the words out.

  Measured on one site's fourteen narrations, 4141 blocks: **89 were read by
  a voice foreign to their page**, Italian, Spanish and Portuguese among
  them. The blocks that go wrong are the short ones, where there is nothing
  to detect: a French letter opened on an English voice because its heading
  was two words and its second line was "Stanislas, 2021". Pinning the
  language takes all 89 back to the voice of their page.

  Three parts, and the fix is only whole with all three:
  - `--lang` is sent to the wrapper on every call, from the language already
    detected for the page. The flag existed and nothing was passing it.
  - `--lang` is now accepted on `narrate_post` too, for the page that quotes
    another language at length and reads as that one.
  - The manifest records the language, the voice that actually spoke and
    whether a language fell back for want of a voice. The language is part
    of the cache key: without that, a recording made block by block answers
    the next run as fresh and the mixture survives the change that removes
    it. Rows written before this carry no language, so they miss once and
    are read again, which is the point rather than a cost. A WAV carries no
    record of the voice that made it, so the row is the only place the
    question can be answered.

- **The cues, the audio and the page now travel under one version, so a
  cache can no longer serve them out of step.** They are a single object:
  cue 246 means the sentence marked `ra-246`, and that mapping holds only
  for the recording the markers were laid against. Their URLs never changed
  when the recording did, so a reader who had the page in cache kept last
  week's cues against this week's markers.

  Measured on a page re-recorded the day before: the server held 452 cues,
  the browser held 433 from before, the page's markers were the new ones,
  and cue 246 fired at 25:08 on a sentence the new recording speaks at
  23:59. That is not a reading slightly out of step, it is a highlight
  sitting on an unrelated paragraph for the rest of a forty-minute page, and
  it would have lasted the full seven days of the cache lifetime.

  `<source>` and `<track>` now carry `?v=<digest>`, hashed from the bytes of
  the cues and the audio. Hashed rather than stamped from an mtime, which
  differs between two machines building the same page and would make every
  rebuild look like a change. When the recording does not move, neither does
  the token, and the cache keeps doing its job. A missing recording yields
  no version at all rather than a `?v=` pointing nowhere.

  One thing fell out of it: `player_html` reads the audio type from the
  extension, and these two parameters are URLs rather than paths, so the
  query had to come off before the suffix. It did not, and the tests caught
  it: `.mp3?v=…` is not in the type table.

- **The narration cache never hit on a normal run.** The manifest stores the
  audio path relative to `out_dir.parent`, and the cache tested it relative
  to the working directory, so the file was found only when the two
  coincided. Every re-run re-read the whole page. Absolute paths hit either
  way, which is what the tests built, which is why it stayed hidden.

## [1.3.0] — 2026-10-21

### Added

- **`CODING.md`, `CONTRIBUTING.md`, `EXAMPLES.md` and `TRIGGERS.md`**, the
  four root documents the other bricks carry and this one went out without.
  `EXAMPLES.md` is a worked invocation per tool; `TRIGGERS.md` is the
  routing file an agent reads to choose between the suite's nine packages.
  A guard in the monorepo now asks the question of all nine, so the next
  package cannot ship without them.

- **The two repairs a narrated page needs.** `build` writes a voice into a
  page and refuses to write one onto prose that moved while the recording
  was running. That net covers one order of events; two others happen and
  neither was covered.
  - **`--strip` takes the player back out.** The timings live in the page,
    one `data-start` per sentence, so editing the prose moves every sentence
    after the edit out from under its timestamp. The repair is to take the
    player out, edit, and record again, which needs a way to take the player
    out. Every caller was writing that by hand; on one site it was written
    from scratch three times in three days, and each rewrite walked into the
    same two traps. A pattern that stops at the first `</div>` cuts the
    player in half, because the player holds seven nested `<div>` of its
    own; and unwrapping a `<span class="ra-s">` by deleting the tag *and*
    its content silently deletes the sentence. Both are tested.
  - **`--check` reads a page that shipped.** Nothing fires when a page is
    edited after it has a voice. The markers stay, their times stay, and
    every one of them now points at the wrong sentence, which is worse than
    no highlight because it is confidently wrong. `--tolerate` names a
    string the comparison is allowed to find changed.
  - `strip` and `check` are exported from `sprezzature_publish` beside
    `build`, so a caller that builds a site in a loop can do all three
    without shelling out.

### Fixed

- **The documented-commands guard could only read argparse.** It parses every
  fenced `bash` block in the docs and asks each parser whether it accepts the
  flags on the line, by reading `add_argument` out of the source. Two of the
  nine tools declare their flags with Click, so their real flags looked
  unknown. The escape hatch written for exactly that case did not fire: it
  asked whether the accepted set was empty, and the set is seeded with
  `--help` and `--version`, so it never is. It now reads `@click.option` too,
  and asks whether anything was found beyond that seed. Nothing in the docs
  exercised a Click tool until `EXAMPLES.md` was written, which is why the
  hole stayed invisible.

## [1.2.0] — 2026-10-18

### Added

- **What the voice says, where it differs from what the page shows.** A page
  is read with the eyes and a narration with the ears, and some of what is
  on a page is written for the eye alone. The cue keeps the page's words —
  so a read-along still highlights exactly what a reader sees — and only the
  string handed to the engine changes, carried in a new `say` field.
  - **Footnote markers are not spoken.** A superscript "1" is a signpost to
    the bottom of the page; read aloud it lands glued to the word before it,
    and "the Ralph technique one, after Ralph Wiggum" is a sentence about a
    version number. Judged by content rather than by class name — a `<sup>`
    whose whole content is a number, bare or bracketed, which is the
    convention Markdown, Wikipedia and hand-written HTML all share.
  - **Mathematics is read, not spelled.** `\(R = T_{BA} \circ T_{AB}\)`
    was spoken as "backslash, open parenthesis, R equals T underscore". It is
    now "R equals T B A composed with T A B" — in the language the page is
    written in, detected with `langdetect` through the shared `_lang`
    helper, because a French page read with English operator names is worse
    than silence. A language with no vocabulary is refused, not served
    English.
  - **A formula too tangled to spell out is narrated instead.** Above a
    complexity threshold, and only with `--ai-hints`, the local model is
    asked for a one-sentence reading through the `latex_caption` prompt this
    package already ships for screen-reader captions. The deterministic
    reading is the baseline, not a degraded mode: a model that fails, or
    that answers with LaTeX, costs nothing.
- **`--no-follow`** builds the player without the sentence highlight. A
  supported shape, not a degraded one: some readers who listen *and* read
  want to read ahead of the voice rather than be led by it.

### Changed

- **The player is a bar across the foot of the window.** At the foot and not
  the top, and that is the one placement decision with a reason rather than
  a taste behind it: pages that carry a narration usually also carry a
  sticky masthead, and a second sticky bar under the first stacks two chrome
  strips over the text. The foot is also where a thumb already is on a
  phone. One behaviour at every width, not an inline card that becomes a bar
  on scroll — that is two components to keep agreeing.
- **It is thin.** 53 px: the scrubber rides the bar's top edge instead of
  taking a row of its own, because a progress line is a line. The title
  truncates below 34rem and the speed control leaves below 22rem; the
  controls never shrink below their touch target.
- **The page keeps its last paragraph out from under the bar.** The bar
  measures itself and publishes `--ra-bar`; the stylesheet spends it as
  `padding-bottom`. Measured rather than assumed, because the height depends
  on the host page's font, and a guess a few pixels short hides the end of
  the article — the one place a reader will not think to look for a bar.
- **It remembers where the reader got to**, in `localStorage`, keyed by path
  so a campaign link's query string does not turn the same article into a
  different recording. A finished recording forgets its position, because
  "continue" that lands on the closing word is worse than starting over.
- **The colours come from the page.** `page_palette` reads the colours a
  page actually paints with — from its markup and from whatever stylesheets
  resolve to files beside it — and the player wears them. Two properties,
  because an accent usually has only one of its two jobs: `--ra-accent`
  fills the button and the progress, `--ra-tint` washes the bar and the
  highlight. When a page's accent is too pale to carry a fill, the fill
  takes the page's ink and the accent stays where it works — which is the
  page's own arrangement, a pale chip with dark type on it.

  The rule that makes this work: a colour on the right of a **custom
  property definition** is skipped, a colour inside a real declaration is
  kept. A framework default sitting on every rich-text block of a page gets
  counted thirty-one times otherwise, and the player ends up wearing a
  colour that appears nowhere on the page.

### Fixed

- `reading_meta_html` is `listening_meta_html`, and a formula's join no
  longer glues a digit to the word before it ("plus1").

## [1.1.0] — 2026-10-18

### Changed

- **The read-along player is a designed bar** rather than a native
  `<audio controls>` in a box: a round play button, the title beside it, a
  hairline scrubber, ±15 s, and a speed control. Progressive enhancement
  over the native element, which still ships visible and is hidden by the
  same attribute that reveals the bar — so there is no state in which a
  reader sees two players or none. Every control is a real `<button>` and
  the scrubber an `<input type="range">`, so the keyboard, touch and a
  screen reader's slider gestures all work because the browser implements
  them.
- **The caption under the player is one number, not two.** It read
  "45 min read · 64 min listen", which set an estimate beside a measurement
  and invited a comparison that can only come out one way — speech is
  slower than reading. The reading figure was also the weaker of the two: a
  word count times an assumed speed, against the narration's own length
  down to the sample. `reading_meta_html` is now `listening_meta_html` and
  takes no word count.
- **The right-hand clock counts down.** With the caption saying the length,
  a clock showing the total put the same number twice in a card the width
  of a paragraph. What changes while a recording plays is what is left.
- The total duration is written into the markup server-side, from the cues.
  With `preload="none"` the browser knows nothing about the file until the
  reader presses play, and `0:00` beside a sixty-four-minute recording is
  wrong at exactly the moment someone is deciding whether to commit to it.

- **The player has a colour.** `--ra-accent` is the one colour a host page
  is invited to set; everything else is still derived from the page's own
  text colour, which is the only thing a component injected into an unknown
  page can know. Its default is a teal, and the choice is a contrast
  calculation rather than a preference: the accent has to clear 3:1 — the
  threshold for a non-text interface element — against a light page *and* a
  dark one, and the obvious alternatives fail one side. It tints the play
  button, the progress fill, the card, and the read-along highlight itself,
  which is the surface a reader looks at for an hour.
- **The ±15 s buttons are legible.** Two earlier versions were not, and
  neither was visible in the markup — only at the size they are actually
  drawn. The first laid "15" over a filled disc and the two collided; the
  second opened the ring but drew it tight enough that the digits touched
  it, with the arrowhead sitting on the ring's own end.

### Fixed

- **`narrate_post` and `readalong` did not connect.** The first writes
  `narration.wav`; the second looked only for `<page-stem>.<ext>`, so for
  any page not called "narration" the audio was never found. A missing
  recording is deliberately not an error here — most pages are not narrated
  — so both commands exited 0 and the page simply came out without a
  player. They are documented one after the other in `readalong.py`'s own
  epilog.
- **The sibling-checkout fallback counted one directory too deep.** It was
  right while these scripts lived in the monorepo and wrong from the moment
  the package was extracted, resolving to a path outside the home
  directory. A fallback that cannot fire looks exactly like one that was
  never needed.
- **`sprezzature-publish-narrate` died on `--help`** without the `[prose]`
  extra, because the LLM (large language model, the kind of AI behind ChatGPT) client was imported at module load while
  `--ai-hints` is off by default. The one install shape the feature is
  named after — `[narrate]` — was the one that could not run it.

### Note

`kokoro` is now the default narration engine (see `sprezzature-audio`
1.3.0), and `--voice` left empty means the language of the text is detected
and the voice that speaks it is chosen.

## [1.0.0] — 2026-10-18

First release as a standalone package. The tools are not new — they have
built this suite's own site since the monorepo days — but until now they
could only be reached by someone who had cloned that repository.

### Added

- **Five surfaces over nine tools.** A library (`sprezzature_publish`), two
  front doors over the same table (`make-site` with argparse,
  `sprezzature-publish` with click) plus one command per tool, an HTTP API (application programming interface, the entry points a program calls),
  an MCP server, and the `SKILL.md` that stays in the monorepo.
- **`Dockerfile` and `docker-compose.yml`**, always together. The compose
  file declares the port, the volume, the environment and the command; the
  local model server is a separate profile, because two tools of nine need
  it and someone who only wants pages should not be made to run one.

### Changed

- **The voices left.** Narration synthesis — the OpenVoice and Chatterbox
  wrappers, the voice chooser and the model installer — now ships with
  `sprezzature-audio`. Captions turn sound into timed text, narration turns
  text into timed sound: one package owns that modality in both directions.
  This one keeps the orchestrator, the read-along and the document parsing,
  and invokes the voices as subprocesses so their heavy imports never enter
  its graph.
- **The lint keeps zero dependencies.** That is the reason it is worth
  putting in a pre-commit hook, so everything heavier became an extra named
  after the tool that needs it: `[html]`, `[icons]`, `[lint]`, `[prose]`.
  `import sprezzature_publish` resolves its exports lazily for the same
  reason — a caller who only lints never imports Pillow.

### Fixed

- **Four exported names did not exist.** The first draft of the library
  surface advertised `lint_text`, `build_icons`, `narrate` and a `fix_file`
  that no module defined. Caught before the package was built, by checking
  every export against the source rather than trusting the list.
- **The render route would have returned 500 every time.** It read
  `conversion.out_path`; the renderer returns a `Conversion` carrying `dst`
  and `ok`. Caught by calling the route rather than by reading it.

[1.0.0]: https://github.com/warith-harchaoui/sprezzature-publish/releases/tag/v1.0.0
