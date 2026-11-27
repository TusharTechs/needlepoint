# Accessibility and cross-browser support: NEEDLEPOINT Studio

Target: WCAG 2.2 AA. Re-run everything below with:

```bash
pip install -e '.[dev]' && python -m playwright install firefox webkit
python scripts/ui_check.py            # Chrome + Firefox + WebKit (Safari's engine) x 320 / 375 / 1440 px
```

## Automated results (27 Nov 2026)

| Check | Chrome 158 | Firefox 159 | WebKit 27.2 (Safari engine) |
|---|---|---|---|
| Horizontal page overflow at 320, 375, 1440 px (all 6 sections) | none | none | none |
| Console / JavaScript errors | 0 | 0 | 0 |
| axe-core violations (all 6 sections, WCAG 2.x A/AA rules) | 0 | 0 | 0 |
| Generate → Inspector → proof overlay → Esc | pass | pass | pass |
| Focus moves into the Inspector and returns to the opening card on close | pass | pass | pass |
| Verifier Lab: plant defect → "Caught by" result | pass | pass | pass |
| `prefers-reduced-motion: reduce` honoured, no errors | pass | pass | pass |

Fixed during this pass:
- **Accessible names now contain the visible label** (WCAG 2.5.3 *Label in Name*). Difficulty chips and task cards had `aria-label`s that replaced their visible text. Extra context is now visually hidden text *alongside* the visible text.
- **Heatmap contrast.** Mid-scale cells could fall below 4.5:1. Each cell now uses black or white text and nudges its shade until it reaches ≥ 4.5:1.

Built-in measures:
- landmarks and a skip link; focus moves to each section's heading on navigation;
- visible focus rings; every control is reachable and operable by keyboard;
- the Inspector is a modal dialog with focus trap and Esc;
- chart cells and points are focusable (arrow keys), and tooltips appear on focus as well as hover;
- every chart has a table view;
- pass/fail is always icon + word, never colour alone;
- generation and Lab status are announced via `aria-live="polite"`;
- image alt text describes the layout but never the readings or answer;
- reduced motion; light and dark themes;
- bundled fonts (no layout shift across operating systems).

## What automation cannot prove: 5-minute VoiceOver pass (macOS)

Automated tools catch about a third to a half of accessibility issues. A human pass is still needed:

1. Start the Studio (`needlepoint serve`), open http://127.0.0.1:8000 in **Safari**, press **⌘ F5** to turn on VoiceOver.
2. **Skip link:** press Tab once. Expect "Skip to content". Press Return; focus lands on the main heading.
3. **Navigation:** VO + U → Landmarks. Expect banner, navigation, main, contentinfo. Choose *Factory*.
4. **Generate:** Tab to *Generate* and press Return. Expect a polite announcement such as "8 of 9 candidates certified".
5. **Task card:** Tab to the first card. Expect the operation, "task", difficulty and question text read in order. Press Return.
6. **Inspector:** expect the dialog title to be read; Tab cycles inside the dialog only. Press **P** and expect the proof verdict ("decoder read … agrees"). Press Esc; focus returns to the same card.
7. **Verifier Lab:** activate *Occluded needle*. Expect the result announced, including "Caught by G3".
8. **Capability Map:** in the heatmap, use the arrow keys and expect "Model, operation: NN% accuracy, 95% CI …". Activate *View as table* and read it with VO + arrow keys.
9. Turn VoiceOver off (⌘ F5). Record anything confusing in an issue.

Status: **not yet performed by a human** (the steps above are the protocol). NVDA + Firefox on Windows uses the same steps.

## Known limitations
- The heatmap scrolls inside its own panel at widths under about 360 px (no page-level overflow).
- Real Safari, as distinct from WebKit in Playwright, and mobile Safari on a device are not yet tested.
