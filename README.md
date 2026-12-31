# KDP Cover Maker

Make a **print-ready Amazon KDP paperback cover** — the full wrap
(back cover + spine + front cover, with bleed) — without doing the spine
maths by hand or fighting a design template.

The cover file is where first-time KDP authors get stuck: it is not just the
front cover. KDP wants one file that wraps the whole book, the spine width
depends on your page count and paper type, and everything needs 0.125″ bleed.
Get it wrong and the upload is rejected — or the spine text prints half on
the front cover. This tool calculates the exact size and renders a designed
cover at 300 DPI.

## Quick start

```bash
pip install Pillow

# No book handy? Generate a sample cover + layout-guide preview
python3 kdp_cover_maker.py --demo

# Just the dimensions (spine, full size in inches and pixels) as JSON
python3 kdp_cover_maker.py --calc --trim 8.5x11 --pages 60 --paper white

# A real cover
python3 kdp_cover_maker.py \
    --title "Fun Vehicles" \
    --subtitle "A Coloring Book for Kids Ages 4-8" \
    --author "Stickman Color Studio" \
    --badge "50+ Fun Pages" \
    --blurb "Trucks, trains, planes and diggers — big bold outlines that little hands can colour with confidence." \
    --bullet "Single-sided pages" \
    --bullet "Bold, simple outlines for ages 4-8" \
    --trim 8.5x11 --pages 60 --paper white \
    --theme sunny --guides \
    -o fun-vehicles-cover
```

That writes:

| File | What it is |
|---|---|
| `fun-vehicles-cover.pdf` | **Upload this to KDP.** Exact full-wrap page size, 300 DPI. |
| `fun-vehicles-cover.png` | Same cover as an image, for checking/sharing. |
| `fun-vehicles-cover_guides.png` | Layout preview with bleed, trim, spine and safe-area guides. Preview only — never upload it. |

Add your own artwork to the front cover with `--front-art my-art.png`
(it is centre-cropped to fill the art area, with rounded corners).

## What it calculates

For an 8.5×11″ book with 60 pages on white paper:

```
Spine:      60 × 0.002252″        = 0.1351″
Full width: 0.125 bleed + 8.5 back + 0.1351 spine + 8.5 front + 0.125 bleed
                                  = 17.3851″  (5216 px @ 300 DPI)
Height:     0.125 + 11 + 0.125    = 11.25″    (3375 px @ 300 DPI)
```

Spine factors are KDP's published values — white paper `0.002252″/page`,
cream `0.0025″/page`, colour interior `0.002347″/page`. The tool also:

- warns when the spine is too narrow for spine text (< 0.25″) and leaves it
  blank instead of printing unreadable text;
- adds spine text (title · author) automatically on thicker books;
- reserves the blank **barcode area** (2×1.2″, bottom-right of the back
  cover) so KDP's barcode never lands on your text;
- keeps title/author/blurb inside the safe area, away from the trim edge.

## Options

- `--trim 8.5x11` — trim size in inches. Presets: `5x8`, `5.5x8.5`, `6x9`,
  `7x10`, `8x10`, `8.5x8.5`, `8.5x11`, or any `WxH`.
- `--pages 60` — interior page count (drives the spine width).
- `--paper white|cream|color` — interior paper type.
- `--theme sunny|ocean|forest|grape|paper` — gradient colour scheme.
- `--badge "50+ Fun Pages"` — pill label at the top of the front cover.
- `--front-art art.png` — your artwork on the front cover.
- `--blurb "..."` / `--bullet "..."` (repeatable) — back-cover text.
- `--font path/to/font.ttf` — use your own font.
- `--no-barcode-box` — don't reserve the blank barcode area.
- `--calc` — dimensions only, as JSON (handy in scripts).
- `--guides` — also save the guide-overlay preview.

## Before you publish

Paperback only. KDP can update its specs, so sanity-check the final size
against KDP's own cover calculator/template for your exact trim, paper and
page count, and always look at KDP's print previewer before approving.
The barcode box is left blank on purpose: KDP prints its barcode there
(or place your own ISBN barcode inside that area).

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Related tools

Part of a small free toolkit for coloring-book and KDP creators:
[kdp-coloring-book-maker](https://github.com/stickmancolorstudio/kdp-coloring-book-maker)
(interior PDF), [coloring-page-cleaner](https://github.com/stickmancolorstudio/coloring-page-cleaner),
[coloring-book-preflight](https://github.com/stickmancolorstudio/coloring-book-preflight),
[ai-coloring-page-prompts](https://github.com/stickmancolorstudio/ai-coloring-page-prompts).

## License

MIT — see [LICENSE](LICENSE).
