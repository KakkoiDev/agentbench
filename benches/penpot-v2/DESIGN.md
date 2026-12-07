# Designing well in Penpot

The brief says what must be there. This is how to make it look finished, like a designer made it, not a wireframe.
Plain flat boxes with default text in default sizes are not finished.

## Before drawing

Decide, in one line each: the mood (calm, playful, premium...), one main colour and one accent plus neutrals, two fonts
(a display or serif for headings, a clean sans for the rest), and the single thing the eye should land on first.

## Rules

1. **Hierarchy.** One focal point. A type scale with clear steps (e.g. 72 / 32 / 20 / 16 / 13): the headline at least
   2.5x body size. Use weight (400 / 600 / 700) and colour (dark for headings, softer for secondary text) too.
2. **Spacing.** A 4/8 px rhythm: gaps of 8, 16, 24, 32, 48. Margins of at least 24 (cards) to 40 (posters, screens).
   Equal gaps between equal things. More space between groups than inside them. Flex layout does this for you.
3. **Alignment.** Everything on a few shared edges or one centre line. Centre text in a fixed-width box (see below),
   never by guessing x.
4. **Colour.** Tints and shades of a few hues, not many hues. Text on its background must be easy to read (dark on
   light, or light on dark). A near-black (#111827, #1F2937) reads better than pure black.
5. **Depth and finish.** Rounded corners (8-16 on cards, pills fully round), a soft shadow under raised things (cards,
   buttons), a subtle gradient on large areas, thin borders (1 px, 10-15% opacity) on light cards. One or two
   decorative shapes or an illustration that fits the subject, behind the content.
6. **Real content.** Realistic words (a place, a time, a name), never "Lorem ipsum" or "Text". Icons can be simple
   shapes; for a photo or illustration, a gradient block in the right place reads better than nothing.
7. **Check it.** Export the board as a PNG and look at it as a stranger would: what do you see first? Anything cut off,
   touching an edge, overlapping, too small to read, misaligned by a few pixels? Fix it and export again.

## Penpot snippets that work (tested)

```js
// Google fonts (about 1900: Inter, Poppins, DM Serif Display, Playfair, Lora, Space Grotesk, Montserrat ...)
const font = (t, name, weight, size) => { const f = penpot.fonts.findByName(name);
  const v = f.variants.find(v => v.fontWeight == weight) || f.variants[0]; f.applyToText(t, v); t.fontSize = String(size); };

// Text centred in a box: widths of auto-sized text are only known after the script ends, so do not centre by t.width
const t = penpot.createText("Summer Market"); board.appendChild(t); font(t, "DM Serif Display", "400", 72);
t.growType = "auto-height"; t.resize(520, t.height); t.align = "center"; t.x = 40; t.y = 378;
t.fills = [{ fillColor: "#431407", fillOpacity: 1 }];
t.letterSpacing = "3";              // for small uppercase labels

// Gradient fill (coordinates 0-1 across the shape)
board.fills = [{ fillOpacity: 1, fillColorGradient: { type: "linear", startX: 0.5, startY: 0, endX: 0.5, endY: 1, width: 1,
  stops: [{ color: "#FEF3C7", offset: 0 }, { color: "#FDE68A", offset: 1 }] } }];

// Soft shadow, rounded corners, thin border
card.borderRadius = 16;
card.shadows = [{ style: "drop-shadow", offsetX: 0, offsetY: 8, blur: 24, spread: 0, color: { color: "#111827", opacity: 0.12 } }];
card.strokes = [{ strokeColor: "#111827", strokeOpacity: 0.1, strokeWidth: 1, strokeAlignment: "inner" }];

// A button or pill with its label centred: a board with a flex layout
const btn = penpot.createBoard(); parent.appendChild(btn); btn.resize(220, 48); btn.borderRadius = 24;
const fl = btn.addFlexLayout(); fl.dir = "row"; fl.alignItems = "center"; fl.justifyContent = "center";
const label = penpot.createText("Sign in"); btn.appendChild(label);
```

Shapes added later are drawn on top: add backgrounds and decorations first, text last (or re-append text to bring it
to the front).
