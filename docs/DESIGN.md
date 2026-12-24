# Design

One Streamlit app, styled by `src/ui/css.py`.

## Principles

1. **The team is the focus.** Once there is a result, the input folds into an "Analyze another article" expander and the header shrinks (`app.py`, `src/ui/components.py`).
2. **Phones count.** The sidebar collapses on phones, so anything required to start (the key form) is also on the page. The gate checks 1280 and 390 px widths.
3. **Never overstate certainty.** Cards carry "Matched article", "Corrected from article" or "Unverified". Cached results say so. A cut-off article shows a notice.
4. **Errors are short and actionable.** A bold headline, one sentence on what to do, a Material icon, and details in an expander (`app.py`).
5. **Show progress.** Long work uses `st.status` or `st.spinner`.

## Tokens (`src/ui/css.py`)

- Colours: `THEME_TOKENS`, a `dark` and a `light` set. Dark is the default. Add a colour to both.
- Accent: rose `#E11D48`. `--accent-light` is the readable text and link form in each theme.
- Status: `success`, `danger`, `warning`, `info`, each with a `-dim` background.
- Spacing `--sp-1` to `--sp-10`, radius `--r-sm` to `--r-full`, type colours `--type-*`, stat colours `--ev-*`.
- Fonts: Sora for text, JetBrains Mono for code.
- `.streamlit/config.toml` holds neutral base values only. The runtime theme comes from `css.py`.

Use a token, not a new hex value.

## Components to reuse (`src/ui/`)

- `components.py`: `esc`, `render_page_header`, `render_onboarding`, `render_analysis_input`, `render_team_preview`, `render_article_summary`, `render_truncation_notice`, `render_pokemon_team`, `render_export_section`.
- CSS classes: `page-hero`, `page-section`, `steps-grid` with `step-card`, `info-block`, `pkmn-card`, `team-grid`, `results-heading`.
- Copyable output goes in `st.code`, which has a copy button.
- Buttons and inputs are native Streamlit widgets. Use `width="stretch"`, not `use_container_width`.

## Rules for new UI

- Every value put into HTML with `unsafe_allow_html=True` goes through `esc()`.
- Do not force a font on Streamlit icon elements. The icon name then prints as text (`css.py`, "BASE").

## Accessibility and motion

- Text contrast at least 4.5:1 in both themes (`css.py` token comment). Check light and dark.
- Buttons and link buttons have a visible `:focus-visible` outline. Keep it.
- Aim for 44 px targets, as radios, link buttons and download buttons have.
- Decorative SVG is `aria-hidden`. Sprites have the Pokémon name as `alt`.
- Motion is short entrance fades, pops and stat-bar fills. The `prefers-reduced-motion` block in `css.py` turns them off. New animation must respect it.
- The gate and `verify.py` find controls by label and role. Renaming a label means updating them.
