# EC499 Defense Slides

**Project:** Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks
**Candidate:** Maher Abdulnasir Alqadhi (2210249576) — **Supervisor:** Dr. Suad El-Geder
Department of Computer Engineering, Faculty of Engineering, University of Tripoli

The deck, poster and dashboard share the Computer Engineering department colours (cyan #58C7DC, with #1A8AA0
for text, and charcoal #4D4D4D) on white, with plain labels and no decorative effects; Inter for text and
JetBrains Mono only for numbers. "D3QN" is the final, planner-taught model; "D3QN (base)" is the original model.

## Files

| File | What it is |
|---|---|
| `EC499_Final_Defense_Presentation.pptx` | **Native PowerPoint**: editable text and shapes, on-click entrance animations that reveal content step by step (fade, bars wiping in), fade transitions, speaker notes |
| `index.html` + `assets/` | The same deck in a browser, with the same click-by-click reveals |
| `EC499_Defense_Slides.pdf` | PDF of the deck (every element visible) |
| `rendered/slide_NN.png` | Preview image of each slide |
| `build_deck.py` | Slide content: every number is read from the saved results |
| `deck_engine.py` | Layout engine: writes the PPTX (with animation timing) and the HTML from one slide description |
| `build_slides.py` | Entry point used by `reproduce_all.sh` (runs `build_deck.py`) |
| `visuals.py` | Data loading shared with the poster |
| `deck_content.py` | Text content used by the committee handout |
| `assets/fonts/` | Inter and JetBrains Mono (SIL Open Font License) |

## Rebuild after new results

```bash
python EC499slides/build_slides.py    # PPTX + index.html + PDF + preview images (needs Chrome/Chromium for the PDF)
```

## Presenting

**PowerPoint:** each click reveals the next part of a slide (title first, then charts, bars and cards in
order); when a slide is fully shown, the next click moves on. Install the two fonts in `assets/fonts/` on the
presenting computer for an exact match; otherwise PowerPoint substitutes a similar sans-serif font.

**Browser:** open `index.html`; click, → or Space reveals the next step, ← goes back, F toggles full screen.
`index.html?static=1#5` shows slide 5 fully revealed.
