"""
Stage 1 Model Replacement & Verification Script
=================================================
Replaces fake_detector.pkl with Random Forest (Balanced) and
salary_model.pkl with Gradient Boosting Regressor (Tuned).
Verifies model persistence and functionality.
"""

import os
import pickle
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, GradientBoostingRegressor

from phase3_preprocessing import get_preprocessed_data

def replace_and_verify():
    dataset_path = "dataset/jobs.csv"
    X_train, X_test, y_train_sal, y_test_sal, y_train_fake, y_test_fake, label_encoders = get_preprocessed_data(dataset_path)

    print("\n--- Training Best Benchmark Models for Export ---")
    
    # 1. Classification: Random Forest (Balanced)
    best_clf = RandomForestClassifier(n_estimators=100, max_depth=12, class_weight='balanced', random_state=42)
    best_clf.fit(X_train, y_train_fake)
    
    # 2. Regression: Gradient Boosting Regressor (Tuned)
    best_reg = GradientBoostingRegressor(n_estimators=150, max_depth=4, learning_rate=0.08, random_state=42)
    best_reg.fit(X_train, y_train_sal)

    print("\n--- Saving New Validated Models to .pkl ---")
    with open("fake_detector.pkl", "wb") as f:
        pickle.dump(best_clf, f)
    print("Saved fake_detector.pkl (Random Forest Balanced)")

    with open("salary_model.pkl", "wb") as f:
        pickle.dump(best_reg, f)
    print("Saved salary_model.pkl (Gradient Boosting Regressor)")

    # Verification: Test unpickling and inference
    print("\n--- Verifying Model Reloading & Prediction Output ---")
    with open("fake_detector.pkl", "rb") as f:
        loaded_clf = pickle.load(f)
    with open("salary_model.pkl", "rb") as f:
        loaded_reg = pickle.load(f)

    # Test sample vector (11 features)
    sample_vec = np.array([[2, 0, 0, 2, 5, 0, 1, 1, 0, 0, 0]]) # Typical Software Engineer
    pred_fake = loaded_clf.predict(sample_vec)[0]
    prob_fake = loaded_clf.predict_proba(sample_vec)[0][pred_fake]
    pred_salary = loaded_reg.predict(sample_vec)[0]

    print(f"Sample Fake Prediction: {pred_fake} (Confidence: {prob_fake*100:.2f}%)")
    print(f"Sample Salary Prediction: Rs. {int(pred_salary):,}")
    print("\nModel Replacement & Verification Successful!")

if __name__ == "__main__":
    replace_and_verify()
