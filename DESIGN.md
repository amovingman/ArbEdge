---
name: ArbEdge
description: A dark market monitor for opportunity and paper stake inspection.
colors:
  accent: "#79a9e3"
  positive: "#75bda6"
  warning: "#e2b25e"
  negative: "#ef8595"
  ground: "#171719"
  surface: "#131217"
  raised: "#212023"
  text: "#f3f3f5"
  muted: "#a0a2a9"
  border: "#343439"
  rule: "#2a292f"
typography:
  headline:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "26px"
    fontWeight: 500
    lineHeight: 1.5
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "16px"
    fontWeight: 500
    lineHeight: 1.5
  body:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.5
  measurement:
    fontFamily: "IBM Plex Mono, monospace"
    fontSize: "13px"
    fontWeight: 400
  metric:
    fontFamily: "IBM Plex Mono, monospace"
    fontSize: "23px"
    fontWeight: 400
    lineHeight: 1.2
rounded:
  control: "6px"
spacing:
  compact: "8px"
  control-x: "12px"
  section: "16px"
  workspace-gap: "24px"
  desktop-gutter: "40px"
components:
  button-default:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  button-default-hover:
    backgroundColor: "{colors.raised}"
  button-inspect:
    backgroundColor: "transparent"
    textColor: "{colors.muted}"
    rounded: "{rounded.control}"
    padding: "6px 9px"
  button-clear:
    backgroundColor: "transparent"
    textColor: "{colors.muted}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
    height: "38px"
  navigation:
    backgroundColor: "transparent"
    textColor: "{colors.muted}"
    rounded: "0"
    padding: "0"
    height: "48px"
  stake-container:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "22px"
---

# Design System: ArbEdge

## Overview

**Creative North Star: "The Dark Market Monitor"**

A quiet, data-led working surface: neutral charcoal grounds, flat tonal layers, precise measurements, and restrained blue selection. Public Sans carries the interface; IBM Plex Mono separates prices, stakes, counts, and timestamps from explanatory text.

The outcome-by-outcome quote and stake ladder is the reusable signature. Imagery is absent; this is a code-led interface with no visual comp. The confirmed darker market-monitor direction governs the material character; surface composition remains in the direction brief.

**Key Characteristics:**

- Dense comparison with explicit source and freshness context.
- Flat surfaces, fine dividers, and restrained selection color.
- Readable monospaced measurements and progressive disclosure.

## Colors

Cool charcoal neutrals carry comparison; blue marks interaction, while semantic colors report operational state and modeled profit. Exact reused primitives live in the frontmatter.

### Primary

- **Selection blue** (`accent`): active tab underline, inspected row divider, selected Stakes control, keyboard focus, and caret.

### Secondary

- **Profit green** (`positive`): connected status and positive worst-case modeled net profit.
- **Caution amber** (`warning`): stale and reconnecting status.
- **Loss rose** (`negative`): unavailable status and negative modeled net profit.

### Neutral

- **Charcoal ground** (`ground`): page and table canvas.
- **Ink detail** (`surface`): fields and stake containers.
- **Raised charcoal** (`raised`): button hover feedback.
- **Reading white** (`text`): primary text and neutral theoretical returns.
- **Context grey** (`muted`): labels, metadata, timestamps, and zero profit.
- **Structural grey** (`border`) and **quiet rule** (`rule`): container edges and row separators.

**The Selection Line Rule.** Use blue for active selection, focus, and the input caret; preserve neutral returns and semantic profit colors.

## Typography

Public Sans is locally served for interface text (weights 400–700); IBM Plex Mono is locally served for measurements (weight 400). Both use `font-display: swap` and generic family fallbacks. There is no separate decorative display face.

The frontmatter records the reused hierarchy. Body text uses the body role; table copy is slightly denser (13px). Compact metadata and table headings reach the functional floor (11px). Event detail titles use medium-weight interface text (18px, line height 1.4). Quote prices use the mono face (18px, line height 1.4); theoretical returns use it at a smaller size (17px). On phones, page headings and metric counts reduce (23px and 18px respectively).

**The Measurement Rule.** Use IBM Plex Mono and tabular numerals for numerical comparison; right-align numeric table columns.

## Layout

The existing monitor has a centered content ceiling (1680px), desktop gutters from the spacing scale, and a table/detail grid with a fixed inspection width (340px). The detail column narrows (310px) at the first breakpoint (1250px). Below the inline-detail breakpoint (1119px), the side inspection is replaced by expansion beneath the selected row; gutters narrow (28px), and outcome legs may share a row. At the phone breakpoint (600px), gutters narrow again (18px), filter controls use two columns with full-width search, and quote legs stack.

Table rows retain fine separators and generous vertical padding (19px desktop; 17px phone). The phone view hides the secondary sportsbook and age columns while keeping leg-level sportsbook and quote time inside the expanded inspection. Inline detail is left-aligned even though the enclosing spanning table cell inherits the last-column alignment. Numerical column alignment remains right. Explanatory table notes have a reading ceiling (75ch).

These are observed monitor arrangements, not a requirement that every future surface repeat this composition.

## Elevation & Depth

**The Flat Surface Rule.** Separate regions with tonal surfaces and fine rules; the shipped system has no shadows or gradients.

The inspection surface is darker than the page rather than lifted. Hover changes surface tone without movement. There are no animation tokens; reduced-motion preferences suppress transitions and smooth scrolling.

## Shapes

Controls and stake containers share gently rounded corners from the frontmatter. Tabs and the data table remain square and open. Fine strokes structure the interface (1px); selection uses the same stroke weight. Connection indicators are small circles (6px). Keyboard focus is a clearly separated outline (2px with 4px offset), distinct from selection.

## Components

### Buttons

Outlined, transparent default buttons inherit interface text. Hover uses raised charcoal; disabled controls reduce opacity (0.45). Stakes inspection is a compact quiet control (minimum height 34px) that changes from contextual grey to selection blue when active. Clear filters is a quiet borderless variant. Reconnect is a compact outlined variation (minimum height 32px). All keyboard controls retain the shared focus outline.

### Inputs / Fields

Dark inset fields share the control radius, structural border, and frontmatter dimensions. Labels sit above fields; placeholder text uses context grey. Numeric entry uses tabular figures. The minimum-return suffix sits inside the field edge, clear of its value.

### Navigation

Text-only view buttons have muted inactive labels, brighter active labels, and the selection-blue underline (1px). Hover brightens the label without a filled tab background. They retain visible focus and expose the selected view through `aria-pressed`.

### Cards / Containers

The paper stake container is a flat, stroked detail surface. Its desktop padding is in the frontmatter and tightens on smaller screens (18px). It has no shadow. The layout avoids wrapping each table record in a separate card.

### Connection status

A small semantic dot always accompanies a readable state label. Connected, stale, reconnecting, and unavailable are distinct states; color supplements text. Empty and unavailable table states retain concise heading and explanatory copy in the same data region.

### Quote and stake ladder

Each outcome begins with an interface label beside a large mono price, followed by sportsbook and quote time, then a paper stake aligned to the opposite edge. Fine rules separate legs. The totals retain a neutral total cost and signed semantic worst-case profit. Limits, fees, and settlement remain in a native disclosure; the summary retains keyboard focus and assumptions wrap at narrow widths.

## Do's and Don'ts

### Do:

- **Do** keep measurements aligned, source context legible, and state labels visible beside status color.
- **Do** retain the quote-and-stake ladder and its expandable assumptions across screen sizes.
- **Do** use the documented fonts and flat charcoal material for related working surfaces.

### Don't:

- **Don't** use positive profit color for theoretical return before costs.
- **Don't** make a status dot the only expression of connection state.
- **Don't** introduce decorative imagery or elevated card styling into the confirmed monitor world.
