---
name: accessibility
description: UI changes work with keyboards, screen readers and good contrast
applies_to: ["*.tsx", "*.jsx", "*.vue", "*.svelte", "*.html", "*.astro", "*.erb", "*.hbs", "*.css", "*.scss", "*.swift", "*.kt", "*.dart"]
severity: major
default: off
---
Look for:
- Images without alt text; icon-only buttons and links without an accessible name
- Clickable `div`/`span` instead of buttons or links; missing keyboard handlers or focus styles
- Form inputs without labels; errors shown only by color
- Removed focus outlines; focus traps in modals; wrong tab order
- Low color contrast for text, or meaning carried only by color
- ARIA roles or attributes that are wrong or contradict the element

Don't report:
- Purely visual taste
