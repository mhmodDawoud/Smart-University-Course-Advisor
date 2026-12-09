# Learning component

Grade feature engineering, model training, and inference live here.

- features.py builds the joined grade frame and point-in-time history features.
- training.py defines model families, preprocessing, hyperparameter candidates, validation selection, and fitting.
- inference.py loads the saved model bundle and predicts grades for candidate sections.
- The target is grade_points on a 0-4 scale. Prior statistics use strictly earlier terms.

The notebooks explain and display the workflow while calling these shared modules.
