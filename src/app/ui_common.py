"""Shared layout and rendering helpers for advisor pages."""

from __future__ import annotations

import streamlit as st
import matplotlib.pyplot as plt


def page_context():
    return st.session_state["advisor_tables"], st.session_state["advisor_bundle"]


def apply_visual_style():
    st.html("""
    <style>
    @keyframes rise-in { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }
    @keyframes slow-drift { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-7px); } }
    .advisor-hero {
      position: relative; overflow: hidden; padding: 1.7rem 2rem; margin: .3rem 0 1.3rem;
      border-radius: 24px; color: #f8fbff;
      background: linear-gradient(115deg, #101c3d 0%, #173d68 52%, #147d87 100%);
      box-shadow: 0 16px 38px rgba(15, 39, 74, .18);
      animation: rise-in .55s ease-out both;
    }
    .advisor-hero::after {
      content: ''; position: absolute; width: 230px; height: 230px; right: 8%; top: -135px;
      border-radius: 50%; background: rgba(119, 226, 205, .20); filter: blur(2px);
      animation: slow-drift 7s ease-in-out infinite;
    }
    .advisor-hero h1 { color: #fff; margin: 0 0 .35rem; font-size: clamp(1.65rem, 3vw, 2.35rem); }
    .advisor-hero p { color: #dceaf6; margin: 0; font-size: 1rem; }
    .advisor-eyebrow { color: #85e0d1; letter-spacing: .13em; text-transform: uppercase; font-size: .76rem; font-weight: 700; }
    @media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration: .01ms !important; animation-iteration-count: 1 !important; } }
    </style>
    """)


def render_hero(title: str, subtitle: str, eyebrow: str = "SMART UNIVERSITY ADVISOR"):
    apply_visual_style()
    st.html(f"""
    <section class="advisor-hero">
      <div class="advisor-eyebrow">{eyebrow}</div>
      <h1>{title}</h1>
      <p>{subtitle}</p>
    </section>
    """)


def show_recommendation(candidates, schedule, summary, model_kind: str):
    st.subheader("Your semester outlook")
    metrics = st.columns(4)
    metrics[0].metric("Predicted term GPA", _format_gpa(summary.get("term_gpa")), border=True)
    metrics[1].metric("Current cumulative GPA", _format_gpa(summary.get("current_cumulative_gpa")), border=True)
    metrics[2].metric("Projected cumulative GPA", _format_gpa(summary.get("projected_cumulative_gpa")), border=True)
    metrics[3].metric("Recommended credits", f"{summary.get('selected_credits', 0)}", border=True)
    st.caption(f"Predictions use {model_kind}; instructor suggestions use historical feedback ratings.")

    st.subheader("Recommended schedule")
    if schedule.empty:
        st.warning("No eligible schedule could be assembled for this student and semester.")
    else:
        view = schedule[["course_id", "name", "section_id", "instructor_id", "days", "start_time", "end_time", "credit_hours", "predicted_grade_points", "instructor_rating"]].rename(columns={
            "course_id": "Course", "name": "Course name", "section_id": "Section", "instructor_id": "Instructor",
            "days": "Days", "start_time": "Start", "end_time": "End", "credit_hours": "Credits",
            "predicted_grade_points": "Predicted grade", "instructor_rating": "Feedback rating",
        })
        st.dataframe(view.round(2), width="stretch", hide_index=True)
        fig, ax = plt.subplots(figsize=(9, 3.2), facecolor="#0e1117")
        _style_axes(ax)
        chart = schedule.sort_values("predicted_grade_points")
        ax.barh(chart.name, chart.predicted_grade_points, color="#19a7a1", height=.62)
        ax.set_xlim(0, 4)
        ax.set_xlabel("Predicted grade points", color="#cbd5e1")
        ax.grid(axis="x", color="#526174", alpha=.32)
        st.pyplot(fig)
        plt.close(fig)

    with st.expander("Eligible sections and predictions"):
        if candidates.empty:
            st.info("No eligible sections were found.")
        else:
            details = candidates[["course_id", "name", "section_id", "instructor_id", "days", "start_time", "end_time", "credit_hours", "predicted_grade_points", "instructor_rating"]].copy()
            st.dataframe(details.round(2), width="stretch", hide_index=True)
    if summary.get("selected_credits", 0) < summary.get("minimum_credits", 0):
        st.warning("The minimum preferred credit load could not be reached while respecting prerequisites, time conflicts, and the maximum credit limit.")


def _format_gpa(value):
    try:
        if value is None or value != value:
            return "—"
        return f"{float(value):.2f} / 4.00"
    except (TypeError, ValueError):
        return "—"


def _style_axes(ax):
    ax.set_facecolor("#111827")
    ax.tick_params(colors="#d5dfeb", labelsize=9)
    for spine in ax.spines.values():
        spine.set_color("#334155")
