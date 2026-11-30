"""Editable marketing content for the public site.

Add real learner stories here (or move them to a model later). The home page
hides the stories section until at least one entry exists, so no placeholder
testimonials are ever shown.

Example:
    LEARNER_STORIES = [
        {"name": "Full name", "role": "Web Developer, Nairobi", "quote": "…"},
    ]
"""

LEARNER_STORIES = []

# A stat card is shown only once its real database count reaches the threshold.
STAT_THRESHOLDS = {"students": 25, "courses": 3, "mentors": 3}
