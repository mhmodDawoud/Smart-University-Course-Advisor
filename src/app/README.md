# Local Streamlit app

The app is the integration layer for the project components.

- recommender.py loads the required CSV tables and orchestrates search, learning, optimization, and GPA summaries.
- streamlit_app.py provides the user interface.

Reusable algorithms belong in their matching src packages so notebooks, the app, and tests can share them.
