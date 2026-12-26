# Contributing

The card is one JavaScript file, `sectograph-card.js`, with no build step. It
imports Lit from the file beside it. [docs/drawing-rules.md](docs/drawing-rules.md)
says what the card must draw; change it together with the card.

## Tests

You need [uv](https://docs.astral.sh/uv/) and Node.js 24 or newer. The tests run
the card's code in Node and need no Home Assistant and no browser.

```sh
uv run pytest -n auto
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

GitHub runs the same commands for every push and pull request, and HACS's own
check of the repository. In your own fork the HACS check can fail, because a fork
has no issues and topics; the check of your pull request is the one that counts.

## Browser check

This check measures the drawn card in a real browser: labels, rings and icons
must not cover each other. Run it after a change to what the card draws. It
takes about ten minutes. `--group` runs a part of it.

```sh
uv run --group render playwright install chromium
uv run --group render python -m tests.sectograph_fixture_render --roboto <folder>
```

`<folder>` holds the Roboto fonts, `Roboto-Regular.woff2`, `Roboto-Medium.woff2`
and `Roboto-Bold.woff2`. You find them in the Python package
`home-assistant-frontend`, in the folder `hass_frontend/static/fonts/roboto`.

The README's picture comes from the same tools, with invented events:

```sh
uv run --group render python -m tests.sectograph_picture --roboto <folder>
```

Use invented names and events in tests and pictures, never your own calendar.

## Files in the root folder

The Marketplace and HACS copy every `.js` file in the root folder to a person's
Home Assistant, and nothing else. So the root holds the card and the files it
loads, and no other `.js` file. `.gitignore` lists the files the repository may
hold; add a line there for a new one.

## Release

1. Set `VERSION` in `sectograph-card.js` to the new version, such as `v1.2.3`.
2. If the card uses something newer from Home Assistant, raise `homeassistant`
   in `hacs.json` and the version in the README.
3. Run the tests and the browser check, and commit.
4. Push the commit to `main` and wait until GitHub's checks pass.
5. Tag that commit with exactly the text of `VERSION` and push the tag. The
   tests compare the two.
6. Create a GitHub release for the tag, without attached files. With an attached
   file, the installers would copy only that file.

Never move a tag. If a release is broken, publish a new version.
