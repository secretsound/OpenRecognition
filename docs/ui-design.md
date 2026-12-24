# Admin UI design system

The **OpenRecognition admin console** is a Vue 3 SPA in [`src/web/`](../src/web/), built with **Naive UI** and served by the FastAPI app at `/` when `src/web/dist` is built.

| Item | Location |
|------|----------|
| Entry | `src/web/src/main.ts` → `App.vue` |
| Tokens | `src/web/src/styles/tokens.css` |
| Color | `src/web/src/styles/theme.ts`, `useTheme.ts`, `useAccent.ts` |
| Kit | `src/web/src/components/kit/`, `src/web/src/styles/kit.css` |
| Shell | `src/web/src/layouts/AppLayout.vue` |
| Routes | `src/web/src/router/index.ts` |

This document defines **visual and interaction conventions**. For API behavior see Swagger at `/docs`. For backend structure see [architecture.md](architecture.md).

The console is organized around four jobs: **set up** the server, **teach** it who and what to know, **trust** a match, and **maintain** the rest. Daily work lives under **Use**. Configuration lives under **Set up**.

## Design principles

1. **One job per screen** — A person should see what to do without reading a second card. Technical options sit behind Options, Details, More, or a later section.
2. **Plain language** — Visible labels can be friendlier than the API (`Library`, `Recognize`, `Activity`, `Connections`). Routes stay stable (`/enrollments`, `/test`, `/logs`, `/integrations`).
3. **Guide training, do not gate it** — Users can always upload files. Guided capture is recommended, and quality runs on its own after samples change.
4. **Naive UI, then the kit** — Use Naive components for tables, forms, dialogs, and menus. Use the kit in `components/kit/` for page chrome, lists, chips, and meters. Custom color comes from `--or-*` tokens, not one-off hex values.
5. **Accessible by default** — Labels on icon buttons, keyboard-friendly controls, a visible focus ring, and the same structure in light and dark.

## Information architecture

| Group | Label | Route | Notes |
|-------|-------|-------|-------|
| Use | Overview | `/` | Status, what needs a look, recent activity |
| Use | Library | `/enrollments` | People, pets, objects, sounds |
| Use | Recognize | `/test` | Voice, photo, or video against the library |
| Use | Activity | `/logs` | Recognition and enrollment events |
| Set up | Connections | `/integrations/:tab?` | Webhooks, MQTT, Wyoming, MCP |
| Set up | Users | `/users` | Console accounts |
| Set up | API keys | `/keys` | REST scopes and MCP tools |
| Set up | Models | `/models` | Admins only |
| Set up | Settings | `/settings` | Appearance, recognition, security, system, advanced |

Nested routes:

| Screen | Route |
|--------|-------|
| Add a profile | `/enrollments/new` |
| Profile | `/enrollments/:id?tab=overview\|samples\|activity\|settings` |
| Old settings URL | `/enrollments/:id/settings` → `?tab=settings` |
| Old training URL | `/enrollments/:id/training` → `?tab=samples&teach=1` |
| Old webhooks URL | `/webhooks` → `/integrations/webhooks` |

Sign-in is `/login`. A new data directory asks for the first admin account before anything else.

## Page checklist

Every screen and dialog passes only when all of these are true:

- **One header.** `PageHeader`: one title, one short sentence, one primary button. Other actions live in a menu or a secondary button. Nested pages show a back control and a breadcrumb in the top bar. Top-level pages do not repeat the title there.
- **Same chrome.** Page padding is `--or-page-x` / `--or-page-y`. Sections stack with `--or-space-6`. Surfaces use `--or-surface`, a hairline `--or-line`, and `--or-radius-lg`. Tables are not striped.
- **Same status words** for profiles: **Ready**, **Needs samples**, **Needs a check**, **Off** (`enrollmentStatus` / `StatusPill`). The library and the profile use the same check. Scores stay on the profile.
- **Same feedback.** Loading uses `ContentSkeleton`. Empty and error states use `EmptyState` with one next step. Destructive actions confirm first. Unsaved forms use `StickySaveBar` and `useUnsavedGuard`.
- **Same dialogs.** `preset="card"`, class `or-modal` (narrow forms use `or-modal--narrow`), a plain title, and a footer with Cancel plus one primary button.
- **Narrow screens.** Under 900px the sidebar hides, Use items move to a bottom bar, and `DataList` swaps the table for cards. The main task does not require sideways scrolling.
- **Both themes, plus System.** Light, dark, and System share the same structure. Accent is the primary button, the active nav item, links, and the focus ring.

## Color

`useTheme` writes palette and accent variables onto `<html>`, so teleported dialogs pick them up. Default mode is **System**. Default accent is **Forest** `#1f9d55`.

| Token | Use |
|-------|-----|
| `--or-accent` | Primary buttons, active nav, links, focus |
| `--or-success` | Ready, passed checks |
| `--or-warning` | Needs samples, quality issues, duplicate warnings |
| `--or-error` | Destructive actions |
| `--or-info` | Informational alerts |
| `--or-text-1` / `--or-text-2` / `--or-text-3` | Title, body, muted |
| `--or-bg` | Page |
| `--or-surface` | Cards, tables |
| `--or-surface-raised` | Menus, save bar |
| `--or-surface-sunken` | Quiet chips, inset wells |
| `--or-line` | Hairline borders |

Appearance swatches: Forest, Ocean, Violet, Indigo, Rose, Amber, Sunset, Mint, Steel. Stored in this browser (`or-theme`, `or-accent`).

### Modality color (chips and meters only)

Do not use these for primary buttons.

| Kind | Token | Hue |
|------|-------|-----|
| Voice | `--or-audio` | `#14a394` |
| Face / photo | `--or-image` | `#7c5cff` |
| Video / pet mark | `--or-video` | `#e39a1c` |

### Surfaces

| Surface | Light | Dark |
|---------|-------|------|
| Page | `#f5f4f1` | `#121110` |
| Card | `#ffffff` | `#1b1a18` |
| Raised | `#ffffff` | `#242220` |

Neutrals are warm stone, not cool gray.

## Type and space

- **Font:** Inter Variable (`@fontsource-variable/inter`), then system-ui. Mono is `ui-monospace`.
- **Page title:** `.or-title`, `clamp(1.5rem, …, 1.75rem)`, weight 600, tight tracking.
- **Section title:** `.or-heading`, 1.125rem.
- **Body:** 0.875rem. Muted copy uses `--or-text-3`.
- **Eyebrow:** `.or-caps` — 12px, uppercase, letter-spacing `0.06em`.

| Token | px | Use |
|-------|-----|-----|
| `--or-space-2` | 8 | Inside a control row |
| `--or-space-3` | 12 | Filters, card gaps |
| `--or-space-4` | 16 | Between related blocks |
| `--or-space-6` | 24 | Page padding, between sections |
| `--or-content-max` | 1120 | Main column |
| `--or-prose-max` | 680 | Settings, add-profile |

Breakpoints (also `useBreakpoint`): **640** phone, **900** sidebar and tables, **1200** a second column.

## Shell

- **Sidebar:** 248px expanded, 60px collapsed. Groups are **Use** and **Set up**. Collapsed, the groups flatten into one list. Account sits at the bottom: initials, name, role, and the color mode.
- **Top bar:** 52px. Search opens the command palette. Nested pages add Back and a breadcrumb. The page title stays in the content, not the bar.
- **Account menu:** Light, Dark, System, API docs, Sign out.
- **Command palette:** pages plus library names. Search in the top bar opens it.
- **Keyboard:** `n` opens Add. `r` opens Recognize. Both are ignored while typing in a field.
- **Phone:** sidebar is hidden. Bottom tabs are Overview, Library, Recognize, and Activity. Set up items live in More.
- **Banners:** `ConditionBanner` for things that block the next step (maintenance, secure context for the microphone). Dismiss is per visit.

Session identity comes from `/v1/auth/me` (name and scopes). The console maps those scopes to admin, operator, or viewer.

## Kit

Prefer these over a new one-off header or card.

| Need | Component | Notes |
|------|-----------|-------|
| Page title | `PageHeader` | Title, sentence, slots `lead`, `meta`, `action`, `extra`, `tabs` |
| Panel | `Surface` or `.or-surface` | Hairline, radius, padding `sm` / `md` / `lg` |
| Person or thing | `ProfileMark` | Initials from the name, type icon |
| Score | `ConfidenceMeter` | Value against the threshold |
| Small label | `Chip` | `default`, `accent`, `success`, `audio`, `image` |
| In-page sections | `SegmentedControl` | Profile tabs, Settings, Connections, Recognize modality |
| Type choice | `ChoiceCard` | Add-profile type grid |
| Filters | `FilterBar` | Shows Clear only while a filter is on |
| Lists | `DataList` | Table at 900px and up, cards below. Row click opens the record |
| Relative time | `TimeAgo` | Activity and About |
| Unsaved edits | `StickySaveBar` | With `useUnsavedGuard` |
| Loading | `ContentSkeleton` | `table`, `list`, `form`, `detail`, `cards` |
| Empty / error | `EmptyState` | Icon, title, one action |
| Status | `StatusPill` | Ready, Needs samples, Needs a check, Off |
| Type | `TypeTag` | Person, Pet, Object, Sound |
| Verdict copy | `verdictFromLog` / `verdictFromRecognize` | One sentence, not a pile of fields |
| Go anywhere | `CommandPalette` | Mounted by the shell |
| Conditions | `ConditionBanner` | Mounted by the shell |

`AppPageHeader` and `DetailHeader` are gone. Enrollment settings and the old training page are gone; those URLs redirect into the profile tabs.

## Interaction patterns

### List page

```
PageHeader (title, sentence, one primary action)
→ FilterBar
→ DataList (table or cards)
→ count line
→ NModal for create or edit
```

Library, Users, API keys, and Activity follow this. Library filters are name search plus type chips (All, People, Pets, Objects, Sounds). A row opens the profile. The overflow menu is Open, Recognize, and Turn on / Turn off.

### Add a profile

One form: type cards (Person, Pet, Object, Sound), a name, and species when the type is Pet. Create lands on Samples with the teach panel open (`?tab=samples&teach=1`).

### Profile

One `PageHeader`: mark, name, type, status, sample count, quality percent. Actions are **Add samples** (primary), **Recognize**, and **More** (turn on or off, delete).

Sections, in the URL as `tab`:

| Tab | What it holds |
|-----|----------------|
| Overview | Setup steps until the profile is usable and has been recognized once. Quality breakdown. About: id, species, model, created, updated, last seen |
| Samples | The sample table. Teach panel while `teach=1` |
| Activity | Events for this name, as verdict sentences |
| Settings | Name, on/off, custom confidence, learn-from-matches, Home Assistant person id |

Quality runs with `POST /v1/enrollments/:id/evaluate` when samples exist and quality is missing, and again after an upload or a wizard finishes. The user does not have to press Evaluate.

Setup steps, shown until quality is usable and a recognize run has been stored for this id:

1. Add samples
2. Quality looks good
3. Recognize once

That last step is `sessionStorage` key `or-tested-<id>`, set when Recognize is opened from this profile.

Settings save from `StickySaveBar`. Custom confidence only raises the bar above the server minimum. Sending `threshold: null` clears it. Omitting `threshold` leaves it unchanged.

**Learn from matches** (people only) saves a voice clip when the score is at least **Learn above**, it beats the next person by **Ahead of the next person**, the speech check passed, and the daily cap is not full. Older learned clips drop off at **Keep at most**. Clips the user added stay. Practice runs (`dry_run`) are never saved. Learned clips use source `match_learn` and show as **Learned match**. The form warns that a confident mistake becomes part of that voice.

### Guided capture

- Container: `NModal`, `preset="card"`, class `guided-modal`.
- Structure: `GuidedCaptureModal` — steps on the side, one primary button for the step.
- Finish: batch `POST .../samples`, then evaluate quality and close the teach panel.
- Voice metadata example: `{ "source": "voice_wizard", "phrase_index", "phrase_text" }`.

### Recognize

- Route: `/test?modality=audio|image|video&expect=<label>&enrollmentId=<id>`
- **Voice**, **Photo**, or **Video** is a segmented control. Voice and photo then offer upload and microphone or camera as stacked choices. Video is an upload you trim.
- **Run** is the only primary button. Audio mode, minimum confidence, and practice run sit under Options.
- Practice run (`dry_run: true`) is the default and does not notify Connections.
- The result is one verdict sentence, a `ProfileMark`, and a `ConfidenceMeter`. Candidates and request details stay collapsed. A match can be saved back as a sample.

### Connections

Segmented control: **Webhooks**, **MQTT**, **Wyoming**, **MCP**. The URL is `/integrations/<tab>`. One sentence above the control says what the selected connection does. Each panel keeps its own save or add action. MCP shows the HTTP address for Bifrost, header auth, OAuth sign-in, and the local command-line setup.

### Settings

Segmented control: **Appearance**, **Recognition**, **Security**, **System**, **Advanced**. Appearance is local (color mode and accent). The other sections patch `/v1/admin/settings` through `StickySaveBar`. Feature flags stay on Advanced. Restart stays on System.

### Models

- Admin route `/models`.
- When an NVIDIA GPU is visible, a memory bar splits VRAM into loaded models, idle models, other use, and free space.
- One table. Search, recommended set, category, and status filter the rows. Under 900px the same rows stack as cards.
- **Model** is the file name. **Category** is the job. **Version** is the label stored with new samples.
- **Add a model** creates a download for an existing category. **Use** picks which model in the category is loaded.
- Recommended sets come from `model_recommendations`. How a file runs sits under Advanced.

### Activity

- Route: `/logs`. Filters: event, media, label.
- The table uses the same words as the filter (Match, Unknown, Transcript, Samples added, and so on). A practice run is tagged **Practice**.
- A row opens `LogDetailModal`. The title is the event name. A real name is appended. The label `unknown` is not repeated in the title.
- Camera, latency, and candidate lists stay in the dialog.

## Enrollment types

| Type | Primary media | Guided modal | Recognize as |
|------|---------------|--------------|--------------|
| `person` | Voice and face | Voice and Face | Voice, or Photo when both exist |
| `pet` | Photos | Photo | Photo |
| `object` | Photos | Photo | Photo |
| `sound` | Audio clips | Voice | Voice |

Copy and accept strings: `src/web/src/utils/enrollmentMedia.ts`. Phrases: `src/web/src/constants/voicePhrases.ts`. Photo angles: `src/web/src/constants/captureSteps.ts`.

## Feedback

| Severity | API |
|----------|-----|
| Inline field error | `NFormItem` feedback |
| Transient success or error | `useMessage()` |
| Multi-step completion | `useNotification()` |
| Destructive confirm | `NPopconfirm` or `useDialog` |
| Leave with unsaved edits | `useUnsavedGuard` |

`NDialogProvider` is mounted in `App.vue`. Use `useDialog` when a menu item deletes a record, and `NPopconfirm` when the control itself is the delete button.

## Checklist: new admin page

- [ ] Route in `router/index.ts` with auth (not `public`). Breadcrumbs only when the page is nested.
- [ ] Menu entry in `AppLayout.vue` under Use or Set up. Admin-only if needed. Add it to the command palette and, if it is daily work, the phone tabs.
- [ ] `PageHeader` with title, one sentence, and one primary action.
- [ ] Passes the page checklist above.
- [ ] Lists use `DataList`. Filters use `FilterBar`.
- [ ] API via `api()` / `apiForm()` from `api/client.ts`.
- [ ] Loading: `ContentSkeleton`. Empty: `EmptyState`.
- [ ] Errors: `ApiError` message via `useMessage`.
- [ ] Color from `--or-*` tokens.

## Checklist: new guided wizard

- [ ] Steps defined in `constants/captureSteps.ts` (or `voicePhrases.ts` for audio)
- [ ] Extend `GuidedCaptureModal` or a type-specific wrapper
- [ ] Upload on complete only (local blobs until the last step)
- [ ] Emit `completed` with the updated `EnrollmentOut`
- [ ] Parent reloads samples and runs quality

## Anti-patterns

- Several primary buttons competing on one screen
- A second title in the top bar
- Striped tables, or a statistic row that repeats the list
- Primary buttons in modality colors
- Confidence, practice-run, and feature flags beside the main action
- A new page header component instead of `PageHeader`
- Hardcoded colors outside `theme.ts`
- Global Naive registration in `main.ts` (breaks tree-shaking)
- Skipping the secure-context check before the microphone (`secureContext.ts`)

## Related files

| Topic | Path |
|-------|------|
| Web dev | [src/web/README.md](../src/web/README.md) |
| Models | [models.md](models.md) |
| Home Assistant | [integrations/home-assistant.md](integrations/home-assistant.md) |
