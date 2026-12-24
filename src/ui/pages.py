"""
Additional page functions for the VGC Analysis App
Plain page headers; see docs/DESIGN.md.
"""

import streamlit as st
import json
import os
from datetime import datetime
import pandas as pd


def render_feedback_viewer():
    """Render the feedback viewer page"""
    st.header("Feedback Viewer")

    feedback_json = "feedback_data.json"
    feedback_txt = "feedback_log.txt"

    has_json = os.path.exists(feedback_json)
    has_txt = os.path.exists(feedback_txt)

    if not has_json and not has_txt:
        st.info("No feedback has been submitted yet.")
        st.markdown("When users submit feedback through the **Report Issue** section in the sidebar, it will appear here.")
        return

    # Statistics
    st.subheader("Feedback Statistics")

    if has_json:
        try:
            with open(feedback_json, "r", encoding="utf-8") as f:
                data = json.load(f)

            feedback_list = data.get("feedback", [])
            total_count = len(feedback_list)

            if total_count > 0:
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Total Feedback", total_count)

                most_recent = max(feedback_list, key=lambda x: x["timestamp"])
                recent_date = datetime.strptime(most_recent["timestamp"], "%Y-%m-%d %H:%M:%S")
                days_ago = (datetime.now() - recent_date).days
                col2.metric("Most Recent", f"{days_ago} days ago" if days_ago > 0 else "Today")

                problem_types = {}
                for fb in feedback_list:
                    ptype = fb["problem_type"]
                    problem_types[ptype] = problem_types.get(ptype, 0) + 1

                most_common_type = max(problem_types, key=problem_types.get)
                col3.metric("Most Common Issue", most_common_type)
                col4.metric("Issue Types", len(problem_types))

                st.markdown("### Issue Types Distribution")
                df_problems = pd.DataFrame(list(problem_types.items()), columns=["Problem Type", "Count"])
                st.bar_chart(df_problems.set_index("Problem Type"))

        except Exception as e:
            st.warning(f"Could not load feedback statistics: {str(e)}")

    # View mode
    st.subheader("View Feedback")

    view_mode = st.radio(
        "Choose view format:",
        ["Structured View", "Raw Text View", "Export Data"],
        horizontal=True,
    )

    if view_mode == "Structured View" and has_json:
        render_structured_feedback(feedback_json)
    elif view_mode == "Raw Text View" and has_txt:
        render_raw_feedback(feedback_txt)
    elif view_mode == "Export Data" and has_json:
        render_export_feedback(feedback_json)
    else:
        st.error("Selected view format not available.")


def render_structured_feedback(feedback_json):
    """Render feedback in structured format"""
    try:
        with open(feedback_json, "r", encoding="utf-8") as f:
            data = json.load(f)

        feedback_list = data.get("feedback", [])

        if not feedback_list:
            st.info("No feedback entries found.")
            return

        feedback_list.sort(key=lambda x: x["timestamp"], reverse=True)
        st.markdown(f"**Showing {len(feedback_list)} feedback entries:**")

        for i, feedback in enumerate(feedback_list):
            with st.expander(f"#{feedback['id']} - {feedback['problem_type']} - {feedback['timestamp']}", expanded=i == 0):
                st.markdown("**Article URL:**")
                st.markdown(f"[{feedback['url']}]({feedback['url']})")

                col1, col2 = st.columns([1, 3])
                with col1:
                    st.markdown("**Problem Type:**")
                    st.code(feedback["problem_type"])
                with col2:
                    st.markdown("**Description:**")
                    st.markdown(feedback["description"])

                st.markdown(f"**Submitted:** {feedback['timestamp']}")

    except Exception as e:
        st.error(f"Error loading structured feedback: {str(e)}")


def render_raw_feedback(feedback_txt):
    """Render raw text feedback"""
    try:
        with open(feedback_txt, "r", encoding="utf-8") as f:
            content = f.read()

        if not content.strip():
            st.info("No feedback entries in text file.")
            return

        st.markdown("**Raw feedback log:**")
        st.text_area("Feedback Log", content, height=400)

        st.download_button(
            label="Download Text Log",
            data=content,
            file_name=f"feedback_log_{datetime.now().strftime('%Y%m%d')}.txt",
            mime="text/plain",
        )

    except Exception as e:
        st.error(f"Error loading raw feedback: {str(e)}")


def render_export_feedback(feedback_json):
    """Render export options for feedback"""
    try:
        with open(feedback_json, "r", encoding="utf-8") as f:
            data = json.load(f)

        feedback_list = data.get("feedback", [])

        if not feedback_list:
            st.info("No feedback entries to export.")
            return

        st.markdown("**Export Options:**")

        df = pd.DataFrame(feedback_list)
        csv = df.to_csv(index=False)

        col1, col2 = st.columns(2)

        with col1:
            st.download_button(
                label="Download as CSV",
                data=csv,
                file_name=f"feedback_export_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
            )

        with col2:
            json_str = json.dumps(data, indent=2, ensure_ascii=False)
            st.download_button(
                label="Download as JSON",
                data=json_str,
                file_name=f"feedback_export_{datetime.now().strftime('%Y%m%d')}.json",
                mime="application/json",
            )

        st.markdown("**Data Preview:**")
        st.dataframe(df, width="stretch")

    except Exception as e:
        st.error(f"Error preparing export: {str(e)}")


def _page_header(title: str, sub: str = "") -> None:
    sub_html = f'<p class="app-head__sub">{sub}</p>' if sub else ""
    st.markdown(f'<div class="app-head app-head--page"><span class="wordmark">VGC Team Analyzer</span>'
                f'<h1>{title}</h1>{sub_html}</div>', unsafe_allow_html=True)


def render_settings_page():
    """Render the settings page"""
    _page_header("Settings")
    st.markdown(
        '<section class="page-section"><h2 class="results-heading">Display Preferences</h2>'
        '<p>Switch between dark and light mode with <strong>Appearance</strong> at the bottom of the sidebar. '
        'Export and analysis options are not built yet.</p></section>',
        unsafe_allow_html=True,
    )


def render_help_page():
    """Render the help and guide page"""
    _page_header("Help & Guide")

    st.markdown('<h2 class="results-heading">Getting Started</h2>', unsafe_allow_html=True)
    st.markdown(
        '<ol class="steps">'
        '<li><strong>Add a key.</strong> Save a free Google Gemini key on the home page or in the sidebar.</li>'
        '<li><strong>Paste the article.</strong> Its URL, or the text itself if the page will not load.</li>'
        '<li><strong>Analyze.</strong> Gemini translates the report and fills the team sheet.</li>'
        '<li><strong>Export.</strong> Copy the Showdown paste, or download the translation.</li>'
        '</ol>',
        unsafe_allow_html=True,
    )

    st.markdown('<h2 class="results-heading">Supported Sites</h2>', unsafe_allow_html=True)
    st.markdown("""
- **note.com**: Japanese VGC articles and team reports
- **Hatena Blog** (hatenablog.com / .jp, hateblo.jp)
- **liberty-note.com**: team reports from top players
- **yakkun.com**: Pokemon Tettei Kouryaku party posts
- **FC2 blog** and **livedoor Blog**
- **Ameblo / Seesaa**: best effort
- **Plain text**: paste anything else, including X/Twitter posts, which can't be read from a link
""")

    st.markdown('<h2 class="results-heading">Tips for Best Results</h2>', unsafe_allow_html=True)
    st.markdown("""
- Pick articles that list the team with its spreads.
- With Article Text, include the whole team section.
- Shorter articles use less of your quota and finish faster.
""")

    st.markdown('<h2 class="results-heading">API Usage & Limits</h2>', unsafe_allow_html=True)
    st.markdown("""
Analysis runs on your own Google Gemini key.

- **Free tier**: limited requests per minute and per day
- **Rate limits** reset after 1 to 2 minutes
- **Daily quotas** reset at midnight Pacific Time
""")

    with st.expander("Common API Issues"):
        st.markdown("""
**Rate Limit Reached**: wait 1 to 2 minutes and try again.

**Quota Exceeded**: wait for the daily reset, or move to a paid Google Cloud plan.

**Authentication Issues**: check the key in Google AI Studio and that the Gemini API is enabled.
""")

    with st.expander("Troubleshooting"):
        st.markdown("""
**The page can't be read**: check the link. Some sites block automated access, so paste the text instead.

**No team found**: the article may not list the team. Paste just the team section as Article Text.

**Slow analysis**: long articles take longer. Check your connection.
""")


def render_switch_translation_page():
    """Render the Nintendo Switch team translation page"""
    _page_header("Switch Translation", "Translate a team from a Nintendo Switch screenshot.")
    st.markdown('<p class="soon"><span class="acc-badge acc-badge--corrected">Coming Soon</span> '
                'Uploads are shown here but not processed yet.</p>', unsafe_allow_html=True)

    st.markdown('<h2 class="results-heading">Upload Team Screenshot</h2>', unsafe_allow_html=True)
    uploaded_file = st.file_uploader(
        "Team screenshot",
        type=["png", "jpg", "jpeg"],
        help="A clear 1080p screenshot of the full team of six, not cropped.",
    )
    if uploaded_file is not None:
        st.image(uploaded_file, caption="Uploaded Team Screenshot", width="stretch")
        st.info("Image processing is not built yet, so nothing was read from this screenshot.")
