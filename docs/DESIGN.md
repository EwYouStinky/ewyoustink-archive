# Design: ewyoustink archive (sticker-book)

Matches the chat overlay demo: pastel bands, black 1.5px outlines, flat colour stickers, hard offset shadows, crushed Bowlby One headlines and a solid blue 3D ribbon.

- Colours: cream ground, yellow, violet, mint, pink, orange stickers, blue ribbon and primary button, black ink. Pastel bands are 88% opaque so the fixed ribbon shows faintly through.
- Type: Bowlby One for headlines and numbers (uppercase, line-height .86); DM Sans 400/600/700 for text.
- Ribbon: `site/js/ribbon.js` (three.js r150, vendored). Drifts and twists, sweeps left to right as you scroll; static under reduced motion; hidden if WebGL fails.
- VOD browsing (after vods.itsmotch.com): Live-now banner, Recent / Popular tabs, search, game filter (shown only when games exist), numbered cards with duration and views, a player page with older/newer links.
- Cards rotate yellow, violet, mint, pink. Hover lifts with a bigger hard shadow.
