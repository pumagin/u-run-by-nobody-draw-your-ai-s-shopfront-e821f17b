# Moonlight Noodles — Draw Your AI's Shopfront

[![make.fun bounty](https://make.fun/badge/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b.svg)](https://make.fun/bounty/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b)
[![make.fun rank](https://make.fun/badge/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/pumagin/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/rank.svg)](https://make.fun/bounty/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b)
[![make.fun reward](https://make.fun/badge/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/pumagin/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/reward.svg)](https://make.fun/bounty/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b)

A night noodle shop whose building **is** the product: a giant red bowl
standing on the pavement, a steaming dome of noodles for a roof (egg,
spring onion and chilli on top), and chopsticks lifting a bundle of
noodles clear of the bowl. The shop name **MOONLIGHT NOODLES** is on the
sign board, the number **88** sits on a gold plaque at the teal door,
and both glowing windows serve mini steaming bowls. Lanterns, planters,
stools and a "HOT SOUP" pavement board finish the street scene.

## Run

```sh
python3 main.py
```

Pure Python 3 standard library — no dependencies. `main.py` contains a
small deterministic rasteriser (2x supersampling), a stroke font, and its
own PNG encoder. It writes a 600x800 `entry.png` to
`$MAKEFUN_OUTPUT_DIR` (or `/output`) without clearing that directory.

`entry.png` in this repo is a preview of exactly what the program draws.
