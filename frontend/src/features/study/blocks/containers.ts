// UX.md 7.4: a block's card is drawn by its fill, never by a border.
//
// Every block card is filled from the surface ramp, one step above the canvas's `bg`, and that step
// is the boundary -- which is what globals.css has said since the flat-black skin ("cards read by
// elevation, not borders"). A hairline appears in exactly one case: a card whose fill sits *at or
// below* the canvas step (`bg-elev`, `bg-deep`) has no step to read, so the border is the only
// boundary it has. That fires twice in the catalog -- the code block's `bg-deep` and the flow
// diagram's `bg-elev` frame -- and both keep their `border-edge`.
//
// A card carrying a content or semantic tint (the misconception's rose, the quiz's brand wash, the
// quiz verdict's correct/warning box) keeps its own hairline: that border is painted from the tint's
// ramp, so it carries the tint's meaning rather than drawing a boundary.
//
// Padding is one recipe, not three. Cards whose content runs to the card edge -- a table's header
// band, an image, code -- take BLOCK_CARD_BLEED and pad inside instead.

export const BLOCK_CARD = "rounded-lg bg-surface px-5 py-4";
export const BLOCK_CARD_BLEED = "rounded-lg bg-surface";
export const VISUAL_BREAKOUT_WIDE = "canvas-visual-breakout canvas-visual-breakout-wide";
export const VISUAL_BREAKOUT_INTRINSIC = "canvas-visual-breakout canvas-visual-breakout-intrinsic";
