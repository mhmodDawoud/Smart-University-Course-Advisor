# Project code map

The notebooks are teaching and reporting entry points. Reusable project behavior lives in the Python packages below.

- evaluation contains regression metrics, baselines, and GPA calculations.
- learning contains point-in-time features, model training and validation, bundle loading, and inference.
- search contains offered-course, pass-history, and prerequisite eligibility.
- optimization contains preference scoring, time-conflict checks, and greedy schedule construction.
- app connects the components to CSV inputs and the Streamlit interface.

Main flow: app data -> search eligibility -> learning predictions -> optimization schedule -> evaluation summaries.
