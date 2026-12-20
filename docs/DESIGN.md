# ResQ AI web design

## Structure

The homepage combines a misty valley, a prominent location selector and a short two-part headline. Weather occupies the transition to the activity feed. Emergency reporting and the map remain separate actions. Other pages share the header, region, notification bell and footer. The compact navigation keeps the SOS action within reach. Workspaces carry a local simulation label.

Inter Variable supports controls and numeric summaries. Instrument Serif italic emphasizes the English headline. Devanagari uses the available system fallback. The local font packages include SIL Open Font License notices under `apps/web/public/licenses`. Lucide icons accompany text. The ResQ mark combines a cross and a pulse line. The map must retain visible OpenStreetMap attribution.

|Semantic token|Light|Dark|Use|
|---|---|---|---|
|Background|#f5f8f7|#0e1814|Page surface|
|Paper|#ffffff|#18241f|Cards, dialogs and menus|
|Ink|#121b16|#f3f8f5|Body and headings|
|Green|#1c412a|#b3e5bb|Navigation, primary actions, focus|
|Secondary|#5e6b65|#b2c2ba|Metadata and timestamps|
|Soft|#edf4ee|#263b30|Selected rows and supporting controls|

Use the variables in `apps/web/app/globals.css`. Align cards to the page container. The standard panel corner radius is 18px. Use compact spacing inside labels and wider space between sections. Keep actions grouped near the data they affect. Red emphasizes SOS and destructive operations. Icons, labels, timestamps and explanations accompany color distinctions. Unavailable values remain explicitly unknown. Reusable dialogs, formatted times, hazard labels, retry controls and action state live in `core.tsx`. Research-specific tables and image controls use `research.css`.

## Interaction requirements

- Show the local exercise notice before submission. Always allow text. Ask for location and microphone access only on a deliberate action. Show queued, received and human review states independently.
- Keep controls keyboard reachable with visible focus. Use labeled fields, named icon buttons, headings, announced status changes and focus restoration on dismissing dialogs. Give long tables and raster images their own scrolling region.
- Surface empty, missing, degraded, expired and failed states. Keep a list alongside maps. Support touch layouts and enlarged text. Honor reduced motion and use short transitions.
- Distinguish live observations, earlier cached data, regional exercises and historical experiments. Display uncertainty with an explicit legend and allow source inspection.
- Inspect the captured desktop and narrow-screen views under `artifacts/browser`. Automated WCAG A/AA checks cover the home screen. Test assistive technologies, translations, high-contrast modes and physical devices with representative users before any public trial.
