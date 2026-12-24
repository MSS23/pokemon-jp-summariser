"""
Custom CSS for the VGC Team Analyzer: the "team sheet" look (docs/DESIGN.md).
Sora for text, JetBrains Mono for numbers and pastes, rose accent, neutral dark and light themes.
"""

import streamlit as st


# Color tokens per theme. Non-color tokens (spacing, fonts, type colors) live in :root below.
# Neutral greys on purpose: no navy dark, no cream light. Text tokens are >= 4.5:1 on background and surface.
THEME_TOKENS = {
    "dark": {
        "background": "#0F0F11",
        "foreground": "#F2F2F0",
        "surface": "#17171A",
        "surface-alt": "#1F1F23",
        "bg-hover": "#27272C",

        "text-primary": "#F2F2F0",
        "text-secondary": "#C8C8CE",
        "text-tertiary": "#9B9BA4",

        "border": "#2E2E34",
        "border-subtle": "#232328",

        "accent": "#E11D48",
        "accent-light": "#FB7185",
        "accent-surface": "#2B1219",
        "accent-dim": "rgba(225, 29, 72, 0.15)",
        "accent-glow": "rgba(225, 29, 72, 0.35)",

        # Bright variants: these double as heading/label text on dark surfaces (>= 4.5:1).
        "success": "#4ADE80",
        "success-dim": "rgba(74, 222, 128, 0.10)",
        "danger": "#F87171",
        "danger-dim": "rgba(248, 113, 113, 0.10)",
        "warning": "#FBBF24",
        "warning-dim": "rgba(251, 191, 36, 0.10)",
        "info": "#60A5FA",
        "info-dim": "rgba(96, 165, 250, 0.10)",

        "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.2)",
        "shadow-md": "0 4px 12px rgba(0, 0, 0, 0.3)",
        "shadow-lg": "0 10px 24px rgba(0, 0, 0, 0.4)",
        "sprite-shadow": "drop-shadow(0 2px 6px rgba(0, 0, 0, 0.45))",

        "scroll-thumb": "#2E2E34",
        "scroll-thumb-hover": "#6B6B75",
        "type-text-light": "#16161A",
    },
    "light": {
        "background": "#F6F6F5",
        "foreground": "#111114",
        "surface": "#FFFFFF",
        "surface-alt": "#EFEFEE",
        "bg-hover": "#E7E7E5",

        "text-primary": "#111114",
        "text-secondary": "#3D3D45",
        "text-tertiary": "#5E5E68",

        "border": "#DADAD7",
        "border-subtle": "#E6E6E3",

        "accent": "#E11D48",
        "accent-light": "#BE123C",
        "accent-surface": "#FCE7EC",
        "accent-dim": "rgba(225, 29, 72, 0.10)",
        "accent-glow": "rgba(225, 29, 72, 0.20)",

        "success": "#15803D",
        "success-dim": "rgba(21, 128, 61, 0.08)",
        "danger": "#B91C1C",
        "danger-dim": "rgba(185, 28, 28, 0.08)",
        "warning": "#B45309",
        "warning-dim": "rgba(180, 83, 9, 0.08)",
        "info": "#1D4ED8",
        "info-dim": "rgba(29, 78, 216, 0.08)",

        "shadow-sm": "0 1px 2px rgba(17, 17, 20, 0.05)",
        "shadow-md": "0 4px 12px rgba(17, 17, 20, 0.07)",
        "shadow-lg": "0 12px 28px rgba(17, 17, 20, 0.10)",
        "sprite-shadow": "drop-shadow(0 3px 6px rgba(17, 17, 20, 0.18))",

        "scroll-thumb": "#D4D4D1",
        "scroll-thumb-hover": "#A3A3A0",
        "type-text-light": "#FFFFFF",
    },
}


def _build_root_block(theme: str) -> str:
    """Build the :root token block for the chosen theme. Falls back to dark on unknown values."""
    tokens = THEME_TOKENS.get(theme, THEME_TOKENS["dark"])
    lines = [f"        --{k}: {v};" for k, v in tokens.items()]
    return "\n".join(lines)


def apply_custom_css():
    """Apply theme-aware CSS styling and PWA head tags."""
    theme = st.session_state.get("theme", "dark")
    if theme not in THEME_TOKENS:
        theme = "dark"

    # Theme color for browser chrome (PWA / mobile address bar)
    pwa_theme_color = THEME_TOKENS[theme]["background"]

    # PWA meta tags + service worker registration
    st.markdown(
        f"""
    <link rel="manifest" href="./static/manifest.json">
    <meta name="theme-color" content="{pwa_theme_color}">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
    <meta name="apple-mobile-web-app-title" content="VGC Analyzer">
    <link rel="apple-touch-icon" href="./static/icon-192.svg">
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
    <script>
    if ('serviceWorker' in navigator) {{
        navigator.serviceWorker.register('./static/sw.js').catch(()=>{{}});
    }}
    </script>
    """,
        unsafe_allow_html=True,
    )

    # First block: theme-dependent design tokens (rendered via f-string)
    st.markdown(
        f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

    /* Theme tokens — active theme: {theme} */
    :root {{
{_build_root_block(theme)}
        --border-focus: var(--accent);
    }}
    </style>
    """,
        unsafe_allow_html=True,
    )

    # Second block: static layout/component rules (no f-string — keeps {{}} simple)
    st.markdown(_STATIC_CSS, unsafe_allow_html=True)


_STATIC_CSS = """
    <style>
    @keyframes fadeIn {
        from { opacity: 0; transform: translateY(6px); }
        to   { opacity: 1; transform: translateY(0); }
    }
    @keyframes fillBar { from { width: 0%; } }

    /* ===== Theme-invariant tokens ===== */
    :root {
        --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px;
        --sp-5: 20px; --sp-6: 24px; --sp-8: 32px; --sp-10: 40px;

        --font-sans: 'Sora', system-ui, -apple-system, sans-serif;
        --font-mono: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace;

        --r-sm: 6px; --r-md: 8px; --r-lg: 12px; --r-xl: 16px; --r-full: 9999px;

        --type-normal:   #A8A77A; --type-fire:     #EE8130; --type-water:    #6390F0;
        --type-grass:    #7AC74C; --type-electric: #F7D02C; --type-psychic:  #F95587;
        --type-fighting: #C22E28; --type-poison:   #A33EA1; --type-ground:   #E2BF65;
        --type-flying:   #A98FF0; --type-bug:      #A6B91A; --type-rock:     #B6A136;
        --type-ghost:    #735797; --type-dragon:   #6F35FC; --type-dark:     #705746;
        --type-steel:    #B7B7CE; --type-fairy:    #D685AD; --type-ice:      #96D9D6;

        --ev-hp: #FF5959; --ev-atk: #F5AC78; --ev-def: #FAE078;
        --ev-spa: #9DB7F5; --ev-spd: #A7DB8D; --ev-spe: #FA92B2;
    }

    /* ===== BASE ===== */
    /* Exclude Material Symbols icons: forcing Sora on them prints the ligature name ("lock", "visibility")
       instead of the glyph. Widgets mark them with a test id, markdown icons with an inline font-family. */
    *:not([data-testid="stIconMaterial"]):not([data-testid="stExpanderIcon"]):not([style*="Material Symbols"]) {
        font-family: var(--font-sans) !important;
    }
    code, pre, .stCode, .stCode * { font-family: var(--font-mono) !important; }

    /* Theme tokens win over Streamlit's built-in theme, or text can end up unreadable on the wrong surface. */
    html, body, .stApp, [data-testid="stAppViewContainer"], .main {
        background: var(--background) !important;
        color: var(--text-primary) !important;
        -webkit-font-smoothing: antialiased;
        -moz-osx-font-smoothing: grayscale;
        font-variant-numeric: tabular-nums;
    }

    .stApp p, .stApp span, .stApp li, .stApp label,
    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6,
    .stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown span,
    [data-testid="stMarkdownContainer"],
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li,
    [data-testid="stMarkdownContainer"] span,
    [data-testid="stCaptionContainer"],
    .stCaption {
        color: var(--text-primary);
    }
    .stApp h1, .stApp h2, .stApp h3 { letter-spacing: -0.015em; }

    .stApp a, [data-testid="stMarkdownContainer"] a {
        color: var(--accent-light);
        text-decoration: underline;
        text-underline-offset: 2px;
    }
    .stApp a:hover, [data-testid="stMarkdownContainer"] a:hover { color: var(--text-primary); }

    [data-testid="stMainBlockContainer"] { max-width: 1040px; padding-top: var(--sp-8); }

    hr { border: none; height: 1px; background: var(--border); margin: var(--sp-6) 0; }

    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: var(--background); }
    ::-webkit-scrollbar-thumb { background: var(--scroll-thumb); border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: var(--scroll-thumb-hover); }

    .sr-only {
        position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
        overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
    }

    /* ===== STREAMLIT OVERRIDES ===== */
    #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; }
    /* Keep the sidebar expand control visible once the hidden header is gone. */
    [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"] { visibility: visible; }

    /* Buttons */
    .stButton button, [data-testid="stPopover"] button {
        min-height: 44px;
        border-radius: var(--r-md);
        border: 1px solid var(--border);
        background: var(--surface);
        color: var(--text-primary);
        font-weight: 600;
        padding: var(--sp-2) var(--sp-5);
        font-size: 0.875rem;
        transition: background-color 0.15s ease, border-color 0.15s ease, transform 0.1s ease;
        box-shadow: none;
    }
    .stButton button:hover, [data-testid="stPopover"] button:hover {
        background: var(--bg-hover);
        border-color: var(--text-tertiary);
        color: var(--text-primary);
    }
    [data-testid="stPopover"] button * { color: var(--text-primary) !important; }
    .stButton button:active { transform: scale(0.98); }
    .stButton button:disabled { opacity: 0.45; cursor: not-allowed; }

    /* Tertiary buttons are text buttons: no box until hover. */
    .stButton button[kind="tertiary"] {
        background: transparent;
        border-color: transparent;
        color: var(--text-secondary);
        font-weight: 500;
        padding: var(--sp-2) var(--sp-3);
    }
    .stButton button[kind="tertiary"]:hover { background: var(--bg-hover); border-color: transparent; }
    .stButton button[kind="tertiary"] * { color: inherit !important; }

    .stButton button[kind="primary"],
    .stFormSubmitButton button[kind="primaryFormSubmit"] {
        background: var(--accent);
        color: #FFFFFF;
        border: 1px solid var(--accent);
    }
    .stButton button[kind="primary"]:hover,
    .stFormSubmitButton button[kind="primaryFormSubmit"]:hover {
        background: #C8143D;
        border-color: #C8143D;
    }
    .stButton button[kind="primary"] *,
    .stFormSubmitButton button[kind="primaryFormSubmit"] * { color: #FFFFFF !important; }
    .stFormSubmitButton button { min-height: 44px; border-radius: var(--r-md); font-weight: 600; }

    .stButton button:focus-visible,
    .stDownloadButton button:focus-visible,
    .stFormSubmitButton button:focus-visible,
    [data-testid="stPopover"] button:focus-visible,
    [data-testid="stLinkButton"] a:focus-visible {
        outline: 2px solid var(--accent-light) !important;
        outline-offset: 2px;
    }

    /* Link buttons (e.g. "Get a free key") */
    [data-testid="stLinkButton"] a {
        border-radius: var(--r-md) !important;
        border: 1px solid var(--border) !important;
        background: transparent !important;
        color: var(--text-primary) !important;
        text-decoration: none !important;
        font-weight: 500;
        min-height: 44px;
    }
    [data-testid="stLinkButton"] a:hover { background: var(--bg-hover) !important; }
    [data-testid="stLinkButton"] a p { color: inherit !important; }

    /* Inputs */
    .stTextInput > div > div > input,
    .stTextArea > div > div > textarea,
    .stSelectbox > div > div,
    .stNumberInput > div > div > input,
    [data-baseweb="select"] > div,
    [data-baseweb="input"] input,
    [data-baseweb="textarea"] textarea {
        background: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--r-md) !important;
        color: var(--text-primary) !important;
        transition: border-color 0.15s ease !important;
    }
    [data-baseweb="input"] input, [data-baseweb="textarea"] textarea { font-size: 0.95rem !important; }
    .stTextArea textarea, [data-testid="stTextAreaRootElement"], [data-testid="stTextAreaRootElement"] > div {
        background: var(--surface) !important;
        color: var(--text-primary) !important;
        border-color: var(--border) !important;
        border-radius: var(--r-md) !important;
    }
    .stTextArea textarea { font-size: 0.95rem !important; line-height: 1.6 !important; }

    /* Input shell incl. the password show/hide button (was a white strip in dark mode) */
    [data-testid="stTextInputRootElement"] {
        background: var(--surface) !important;
        border-color: var(--border) !important;
        min-height: 44px;
    }
    [data-testid="stTextInputRootElement"] > div,
    [data-testid="stTextInputRootElement"] button {
        background: transparent !important;
        color: var(--text-secondary) !important;
    }
    [data-testid="stTextInputRootElement"]:focus-within,
    [data-testid="stTextAreaRootElement"]:focus-within,
    [data-baseweb="textarea"]:focus-within {
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 3px var(--accent-dim) !important;
    }
    .stTextInput input::placeholder, .stTextArea textarea::placeholder { color: var(--text-tertiary) !important; }

    /* Selectbox (react-aria combobox in Streamlit 1.67) */
    [data-testid="stSelectbox"] [role="group"] {
        background: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--r-md) !important;
        min-height: 44px;
    }
    [data-testid="stSelectbox"] input, [data-testid="stSelectbox"] svg { color: var(--text-primary) !important; fill: currentColor; }
    [role="listbox"] { background: var(--surface) !important; border: 1px solid var(--border) !important; }

    [role="listbox"] [role="option"],
    [data-baseweb="popover"] [role="option"],
    [data-baseweb="menu"] li {
        color: var(--text-primary) !important;
        background: var(--surface) !important;
    }
    [role="listbox"] [role="option"]:hover, [role="listbox"] [role="option"][data-focused="true"],
    [data-baseweb="popover"] [role="option"]:hover,
    [data-baseweb="menu"] li:hover { background: var(--bg-hover) !important; }
    [data-testid="stPopoverBody"] { background: var(--surface) !important; border: 1px solid var(--border) !important; }
    [data-testid="stPopoverBody"] .stButton button[kind="tertiary"] {
        justify-content: flex-start; text-align: left; width: 100%;
    }

    /* Labels */
    .stTextInput label, .stTextArea label, .stSelectbox label,
    .stRadio label, .stFileUploader label {
        color: var(--text-secondary) !important;
        font-weight: 500 !important;
        font-size: 0.85rem !important;
    }

    /* Horizontal radios read as a segmented control: the selected option is the raised segment. */
    .stRadio [role="radiogroup"] {
        display: inline-flex; gap: 2px; padding: 3px;
        background: var(--surface-alt);
        border: 1px solid var(--border-subtle);
        border-radius: var(--r-md);
    }
    .stRadio [role="radiogroup"] > div { border-radius: var(--r-sm); transition: background-color 0.15s ease; }
    .stRadio [data-testid="stRadioOption"] {
        margin: 0 !important;
        min-height: 38px;
        padding: 0 var(--sp-4) !important;
        display: flex; align-items: center; justify-content: center;
        cursor: pointer;
    }
    /* Hide the radio dot: the raised segment shows the choice. */
    .stRadio [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }
    .stRadio [data-testid="stRadioOption"] p { color: var(--text-secondary) !important; font-weight: 500; margin: 0; white-space: nowrap; }
    .stRadio [role="radiogroup"] > div[data-selected="true"] { background: var(--surface); box-shadow: var(--shadow-sm); }
    .stRadio [role="radiogroup"] > div[data-selected="true"] p { color: var(--text-primary) !important; font-weight: 600; }
    .stRadio [role="radiogroup"] > div:not([data-selected="true"]):hover { background: var(--bg-hover); }
    .stRadio [role="radiogroup"] > div:has(input:focus-visible) { outline: 2px solid var(--accent-light); outline-offset: 1px; }

    /* Status */
    .stStatus { background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: var(--r-lg) !important; }

    /* Alerts: a tinted fill and a full hairline border in the alert's colour, no side stripe. */
    .stAlert { border-radius: var(--r-md) !important; }
    .stAlert, .stAlert *, [data-testid="stAlertContainer"], [data-testid="stAlertContainer"] *,
    [data-testid="stNotification"], [data-testid="stNotification"] * { color: var(--text-primary) !important; }
    [data-testid="stAlertContainer"] {
        background: var(--surface) !important;
        border: 1px solid var(--border) !important;
    }
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {
        background: var(--info-dim) !important; border-color: color-mix(in srgb, var(--info) 40%, transparent) !important;
    }
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
        background: var(--success-dim) !important; border-color: color-mix(in srgb, var(--success) 40%, transparent) !important;
    }
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
        background: var(--warning-dim) !important; border-color: color-mix(in srgb, var(--warning) 40%, transparent) !important;
    }
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
        background: var(--danger-dim) !important; border-color: color-mix(in srgb, var(--danger) 40%, transparent) !important;
    }

    /* Expanders and status boxes (st.status renders as an expander) */
    [data-testid="stExpander"] details {
        background: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--r-md) !important;
    }
    [data-testid="stExpander"] summary { min-height: 44px; }
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary * { color: var(--text-primary) !important; }
    [data-testid="stExpander"] summary:hover { background: var(--bg-hover) !important; }

    /* Captions: secondary text, still >= 4.5:1 in both themes */
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
        color: var(--text-secondary) !important;
    }

    /* Code */
    .stCode, pre, code {
        background: var(--surface) !important;
        border: 1px solid var(--border-subtle) !important;
        border-radius: var(--r-md) !important;
        color: var(--text-primary) !important;
    }
    .stCode *, pre *, code * { color: var(--text-primary) !important; }
    .stCode pre { font-size: 0.85rem !important; line-height: 1.6 !important; }

    /* Download buttons */
    .stDownloadButton button {
        min-height: 44px;
        background: var(--surface) !important;
        border: 1px solid var(--border) !important;
        color: var(--text-primary) !important;
        border-radius: var(--r-md) !important;
        font-weight: 600;
    }
    .stDownloadButton button:hover { background: var(--bg-hover) !important; }

    /* Tabs */
    [data-baseweb="tab-list"] { gap: var(--sp-4); border-bottom: 1px solid var(--border-subtle); }
    [data-baseweb="tab"] p { color: var(--text-secondary) !important; font-weight: 500; }
    [data-baseweb="tab"][aria-selected="true"] p { color: var(--text-primary) !important; font-weight: 600; }
    [data-baseweb="tab-highlight"] { background: var(--accent) !important; }

    /* File uploader */
    [data-testid="stFileUploaderDropzone"] {
        background: var(--surface) !important;
        border: 1px dashed var(--border) !important;
        border-radius: var(--r-lg) !important;
    }
    [data-testid="stFileUploaderDropzone"] * { color: var(--text-secondary) !important; }
    [data-testid="stFileUploaderDropzone"] button {
        min-height: 44px; background: var(--surface-alt) !important;
        border: 1px solid var(--border) !important; color: var(--text-primary) !important;
    }
    [data-testid="stFileUploaderDropzone"] button * { color: var(--text-primary) !important; }

    /* ===== SIDEBAR ===== */
    section[data-testid="stSidebar"] {
        background: var(--surface) !important;
        border-right: 1px solid var(--border-subtle) !important;
        color: var(--text-primary) !important;
    }
    section[data-testid="stSidebar"] p,
    section[data-testid="stSidebar"] span,
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] { color: var(--text-primary); }
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p { color: var(--text-secondary) !important; }
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: var(--sp-2); }
    section[data-testid="stSidebar"] .stButton button[kind="tertiary"] {
        justify-content: flex-start; text-align: left; padding-left: var(--sp-2);
    }
    section[data-testid="stSidebar"] .stButton button[kind="tertiary"] p {
        overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }

    .sidebar-header { margin: 0 0 var(--sp-2); }
    .sidebar-label {
        font-size: 0.75rem !important;
        font-weight: 600;
        color: var(--text-tertiary) !important;
        margin: var(--sp-5) 0 var(--sp-1) !important;
    }
    .sidebar-status { font-size: 0.85rem; color: var(--text-secondary); margin-bottom: var(--sp-2); }
    .sidebar-status, .sidebar-status * { color: var(--text-secondary) !important; }
    .sidebar-rule { margin: var(--sp-4) 0 !important; background: var(--border-subtle) !important; }

    /* ===== HEADERS ===== */
    .wordmark {
        display: inline-flex; align-items: center; gap: var(--sp-2);
        font-size: 0.8rem; font-weight: 700; letter-spacing: 0.01em;
        color: var(--text-primary) !important;
    }
    /* The mark: a Japanese "kana" box beside a Latin box, the translation the app does. */
    .wordmark::before {
        content: "日→EN";
        font-family: var(--font-mono);
        font-size: 0.66rem; font-weight: 600;
        padding: 2px 5px;
        border-radius: 4px;
        background: var(--accent);
        color: #FFFFFF;
    }

    .app-head { margin: 0 0 var(--sp-6); }
    .app-head h1 {
        font-size: 2.1rem !important;
        font-weight: 700 !important;
        line-height: 1.15 !important;
        max-width: 20ch;
        margin: var(--sp-4) 0 var(--sp-2) !important;
        padding: 0 !important;
        color: var(--text-primary) !important;
    }
    .app-head__sub { color: var(--text-secondary) !important; font-size: 0.95rem; margin: 0 !important; }
    .app-head--compact { margin-bottom: var(--sp-3); }
    .app-head--page h1 { font-size: 1.75rem !important; max-width: none; }

    /* ===== ONBOARDING ===== */
    .onboarding { padding: var(--sp-4) 0 0; border-top: 1px solid var(--border-subtle); }
    .onboarding h2 {
        font-size: 1.05rem !important; font-weight: 600 !important;
        margin: 0 0 var(--sp-1) !important; padding: 0 !important;
    }
    .onboarding p { color: var(--text-secondary) !important; font-size: 0.9rem; margin: 0 0 var(--sp-3) !important; }

    /* ===== TEAM SHEET (empty slots and the text preview) ===== */
    .sheet { margin: var(--sp-6) 0 var(--sp-2); }
    .sheet__title {
        font-size: 0.85rem !important; font-weight: 600 !important;
        color: var(--text-secondary) !important;
        margin: 0 0 var(--sp-2) !important; padding: 0 !important;
    }
    .sheet__rows, .team-preview__list {
        list-style: none; margin: 0 !important; padding: 0 !important;
        border-top: 1px solid var(--border);
        counter-reset: slot;
    }
    .sheet__rows li, .team-preview__list li {
        position: relative;
        margin: 0 !important;
        padding: var(--sp-3) var(--sp-2) var(--sp-3) 40px;
        min-height: 48px;
        border-bottom: 1px solid var(--border-subtle);
        font-size: 0.9rem;
        line-height: 1.5;
        color: var(--text-secondary);
    }
    .team-preview__list li::before {
        counter-increment: slot;
        content: counter(slot);
        position: absolute; left: var(--sp-2); top: var(--sp-3);
        font-family: var(--font-mono); font-size: 0.8rem;
        color: var(--text-tertiary);
    }
    .team-preview__list li strong { color: var(--text-primary); font-weight: 600; }
    .team-preview__list li code {
        margin-left: var(--sp-2);
        padding: 1px 6px !important;
        font-size: 0.8rem;
        background: var(--surface-alt) !important;
        border: none !important;
    }
    .sheet__slot {
        position: absolute; left: var(--sp-2); top: var(--sp-3);
        font-family: var(--font-mono); font-size: 0.8rem; color: var(--text-tertiary) !important;
    }
    /* One skeleton style for the app: a rounded bar the shape of a name line. Static, not shimmering. */
    .sheet__blank {
        display: inline-block; vertical-align: middle;
        width: 38%; height: 10px; margin-top: 6px;
        border-radius: 3px;
        background: var(--surface-alt);
    }
    .sheet__rows li:nth-child(2n) .sheet__blank { width: 30%; }
    .sheet__rows li:nth-child(3n) .sheet__blank { width: 44%; }
    .sheet__note { font-size: 0.8rem !important; color: var(--text-tertiary) !important; margin: var(--sp-2) 0 0 !important; }

    /* ===== RESULT HEADER ===== */
    .result-head h1 {
        font-size: 1.75rem !important; font-weight: 700 !important; line-height: 1.2 !important;
        margin: 0 0 var(--sp-2) !important; padding: 0 !important;
    }
    .result-meta { display: flex; flex-wrap: wrap; gap: var(--sp-1) 0; margin: 0 0 var(--sp-5) !important; font-size: 0.85rem; }
    .result-meta span { color: var(--text-secondary) !important; }
    .result-meta span + span::before { content: "·"; margin: 0 var(--sp-2); color: var(--text-tertiary); }
    .result-lede {
        font-size: 1.05rem; line-height: 1.6; max-width: 68ch;
        color: var(--text-primary) !important;
        margin: 0 0 var(--sp-5) !important;
    }
    .notes {
        display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: var(--sp-6);
        padding: var(--sp-4) 0; margin-bottom: var(--sp-4);
        border-top: 1px solid var(--border-subtle); border-bottom: 1px solid var(--border-subtle);
    }
    .notes__col h4 {
        font-size: 0.8rem !important; font-weight: 600 !important; color: var(--text-tertiary) !important;
        margin: 0 0 var(--sp-1) !important; padding: 0 !important;
    }
    .notes__col p { font-size: 0.9rem; line-height: 1.55; margin: 0 !important; color: var(--text-secondary) !important; }

    .results-heading {
        font-size: 1.1rem !important; font-weight: 700 !important;
        color: var(--text-primary) !important;
        margin: var(--sp-10) 0 var(--sp-4) !important; padding: 0 !important;
    }
    .export-label {
        font-size: 0.95rem !important; font-weight: 600 !important;
        margin: var(--sp-5) 0 0 !important; padding: 0 !important;
    }

    /* ===== TEAM STRIP ===== */
    .team-grid {
        list-style: none; margin: 0 0 var(--sp-6) !important; padding: 0 !important;
        display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: var(--sp-2);
    }
    .team-grid__item {
        margin: 0 !important;
        display: flex; flex-direction: column; align-items: center; gap: var(--sp-1);
        text-align: center;
    }
    .team-grid__item img { width: 64px; height: 64px; object-fit: contain; filter: var(--sprite-shadow); }
    .team-grid__item span { font-size: 0.8rem; font-weight: 600; color: var(--text-primary) !important; }

    /* ===== POKEMON ENTRY ===== */
    .pkmn-card {
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: var(--r-lg);
        padding: var(--sp-4) var(--sp-5) var(--sp-5);
        margin-bottom: var(--sp-4);
        animation: fadeIn 0.35s ease both;
    }
    .pkmn-card__head {
        display: grid; grid-template-columns: auto 56px minmax(0, 1fr);
        align-items: center; gap: 2px var(--sp-3);
        padding-bottom: var(--sp-3);
        border-bottom: 1px solid var(--border-subtle);
    }
    .pkmn-card__head .pkmn-card__slot, .pkmn-card__head .pkmn-card__sprite { grid-row: span 2; }
    .pkmn-card__head .acc-badge { grid-column: 3; justify-self: start; }
    .pkmn-card__head:not(:has(.acc-badge)) .pkmn-card__slot,
    .pkmn-card__head:not(:has(.acc-badge)) .pkmn-card__sprite { grid-row: auto; }
    .pkmn-card__slot { font-family: var(--font-mono); font-size: 0.8rem; color: var(--text-tertiary) !important; }
    .pkmn-card__sprite { width: 56px; height: 56px; object-fit: contain; filter: var(--sprite-shadow); }
    .pkmn-card__name {
        font-size: 1.2rem !important; font-weight: 700 !important; line-height: 1.2 !important;
        margin: 0 !important; padding: 0 !important;
        overflow-wrap: break-word;
    }

    /* Badges are for exceptions: Corrected and Unverified get a pill, Matched is a quiet mark. */
    .acc-badge {
        display: inline-block; white-space: nowrap;
        font-size: 0.72rem; font-weight: 600;
        padding: 2px 8px; border-radius: var(--r-full);
        border: 1px solid var(--border);
    }
    .acc-badge--matched { border: none; padding: 0; color: var(--text-tertiary) !important; font-weight: 500; }
    .acc-badge--corrected {
        color: var(--warning) !important; background: var(--warning-dim);
        border-color: color-mix(in srgb, var(--warning) 45%, transparent);
    }
    .acc-badge--unverified { color: var(--text-secondary) !important; background: var(--surface-alt); }

    .pkmn-facts {
        display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 6px var(--sp-3);
        margin: var(--sp-3) 0 var(--sp-2); font-size: 0.9rem;
    }
    .pkmn-facts dt { color: var(--text-tertiary); font-size: 0.8rem; padding-top: 1px; }
    .pkmn-facts dd { margin: 0; color: var(--text-primary); font-weight: 500; overflow-wrap: anywhere; }
    .tera-chip {
        display: inline-block; padding: 0 8px; border-radius: var(--r-full);
        font-size: 0.78rem; font-weight: 600; color: #FFFFFF;
    }

    .pkmn-moves {
        list-style: none; margin: var(--sp-2) 0 0 !important; padding: 0 !important;
        display: grid; grid-template-columns: 1fr 1fr; column-gap: var(--sp-4);
    }
    .pkmn-move {
        margin: 0 !important; padding: 7px 0;
        border-bottom: 1px solid var(--border-subtle);
        font-size: 0.9rem; font-weight: 500;
    }
    .pkmn-move--empty::before { content: "—"; color: var(--text-tertiary); }

    .pkmn-card__section-title {
        display: flex; align-items: baseline;
        margin: var(--sp-4) 0 var(--sp-2);
        font-size: 0.8rem; font-weight: 600; color: var(--text-secondary);
    }
    .pkmn-card__section-hint { margin-left: auto; font-weight: 500; font-size: 0.75rem; color: var(--text-tertiary); }

    .pkmn-ev-summary {
        font-family: var(--font-mono); font-size: 0.85rem; font-weight: 500;
        color: var(--text-primary); margin-bottom: var(--sp-2);
    }
    .pkmn-evs { display: grid; gap: 5px; }
    .pkmn-ev { display: grid; grid-template-columns: 32px minmax(0, 1fr) 28px; align-items: center; gap: var(--sp-2); }
    .pkmn-ev__label { font-family: var(--font-mono); font-size: 0.72rem; color: var(--text-tertiary); }
    .pkmn-ev__track { height: 6px; background: var(--surface-alt); border-radius: 3px; overflow: hidden; }
    .pkmn-ev__fill { height: 100%; border-radius: 3px; animation: fillBar 0.6s cubic-bezier(0.16, 1, 0.3, 1) both; }
    .pkmn-ev__value { font-family: var(--font-mono); font-size: 0.75rem; text-align: right; color: var(--text-primary); }
    .pkmn-ev--zero .pkmn-ev__label, .pkmn-ev--zero .pkmn-ev__value { opacity: 0.6; }
    .pkmn-ev-empty { font-size: 0.85rem; color: var(--text-tertiary); }

    .pkmn-strategy {
        margin-top: var(--sp-4); padding: var(--sp-3) var(--sp-4);
        background: var(--surface-alt); border-radius: var(--r-md);
    }
    .pkmn-strategy h4 {
        font-size: 0.78rem !important; font-weight: 600 !important; color: var(--text-tertiary) !important;
        margin: 0 0 var(--sp-1) !important; padding: 0 !important;
    }
    .pkmn-strategy p { font-size: 0.88rem; line-height: 1.55; margin: 0 !important; color: var(--text-secondary) !important; }

    /* ===== TYPE COLORS (Tera chips) ===== */
    .type-normal   { background-color: var(--type-normal); }
    .type-fire     { background-color: var(--type-fire); }
    .type-water    { background-color: var(--type-water); }
    .type-grass    { background-color: var(--type-grass); color: #16161A !important; }
    .type-electric { background-color: var(--type-electric); color: #16161A !important; }
    .type-psychic  { background-color: var(--type-psychic); }
    .type-fighting { background-color: var(--type-fighting); }
    .type-poison   { background-color: var(--type-poison); }
    .type-ground   { background-color: var(--type-ground); color: #16161A !important; }
    .type-flying   { background-color: var(--type-flying); }
    .type-bug      { background-color: var(--type-bug); color: #16161A !important; }
    .type-rock     { background-color: var(--type-rock); }
    .type-ghost    { background-color: var(--type-ghost); }
    .type-dragon   { background-color: var(--type-dragon); }
    .type-dark     { background-color: var(--type-dark); }
    .type-steel    { background-color: var(--type-steel); color: #16161A !important; }
    .type-fairy    { background-color: var(--type-fairy); }
    .type-ice      { background-color: var(--type-ice); color: #16161A !important; }

    /* ===== CALLOUTS (truncation, corrections) ===== */
    .callout {
        border: 1px solid var(--border); border-radius: var(--r-md);
        padding: var(--sp-3) var(--sp-4); margin: var(--sp-3) 0;
    }
    .callout--warning { background: var(--warning-dim); border-color: color-mix(in srgb, var(--warning) 40%, transparent); }
    .callout h4 {
        font-size: 0.9rem !important; font-weight: 600 !important; color: var(--warning) !important;
        margin: 0 0 var(--sp-1) !important; padding: 0 !important;
    }
    .callout p, .callout li { font-size: 0.875rem; color: var(--text-primary) !important; margin: 0; }
    .callout ul { margin: 0 !important; padding-left: var(--sp-5) !important; }
    .trunc-notice { margin-bottom: var(--sp-4); }

    /* ===== SECONDARY PAGES ===== */
    .page-section p { color: var(--text-secondary) !important; font-size: 0.95rem; max-width: 64ch; }
    .steps { margin: 0 !important; padding-left: var(--sp-6) !important; }
    .steps li { margin: 0 0 var(--sp-2) !important; padding-left: var(--sp-1); color: var(--text-secondary) !important; }
    .steps li::marker { font-family: var(--font-mono); color: var(--text-tertiary); }
    .steps li strong { color: var(--text-primary); }
    .soon { display: flex; align-items: center; gap: var(--sp-2); flex-wrap: wrap; color: var(--text-secondary) !important; font-size: 0.9rem; }

    /* ===== PHONES ===== */
    @media (max-width: 640px) {
        [data-testid="stMainBlockContainer"] { padding-left: var(--sp-4); padding-right: var(--sp-4); padding-top: var(--sp-6); }
        .app-head h1 { font-size: 1.6rem !important; }
        .result-head h1 { font-size: 1.4rem !important; }
        .team-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); row-gap: var(--sp-3); }
        .pkmn-card { padding: var(--sp-3) var(--sp-4) var(--sp-4); }
        .pkmn-card__head { grid-template-columns: auto 48px minmax(0, 1fr); }
        .pkmn-card__sprite { width: 48px; height: 48px; }
        .notes { grid-template-columns: 1fr; gap: var(--sp-4); }
        .stRadio [role="radiogroup"] { display: flex; }
        .stRadio [role="radiogroup"] > div { flex: 1; }
    }

    /* ===== REDUCED MOTION ===== */
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation-duration: 0.01ms !important;
            transition-duration: 0.01ms !important;
        }
    }
    </style>
    """
