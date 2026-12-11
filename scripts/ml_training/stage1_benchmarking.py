"""
Stage 1 ML Benchmarking Script with Class Balancing (SMOTE / Class Weight)
==========================================================================
Evaluates Class-Weighted Logistic Regression, Random Forest, and Gradient Boosting
to optimize Fraud Recall and F1-Score while controlling overfitting.
"""

import os
import pickle
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, LinearRegression
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import (accuracy_score, precision_score, recall_score,
                             f1_score, roc_auc_score, confusion_matrix,
                             mean_absolute_error, mean_squared_error, r2_score)

from phase3_preprocessing import get_preprocessed_data

def run_balanced_benchmarking():
    dataset_path = "dataset/jobs.csv"
    X_train, X_test, y_train_sal, y_test_sal, y_train_fake, y_test_fake, label_encoders = get_preprocessed_data(dataset_path)

    print("\n" + "=" * 80)
    print("STAGE 1: ADVANCED CLASSIFICATION BENCHMARKING (WITH CLASS-WEIGHT BALANCING)")
    print("=" * 80)

    clf_models = {
        "Logistic Regression (Baseline)": LogisticRegression(max_iter=1000, random_state=42),
        "Logistic Regression (Balanced)": LogisticRegression(max_iter=1000, class_weight='balanced', random_state=42),
        "Random Forest (Baseline)": RandomForestClassifier(n_estimators=100, random_state=42),
        "Random Forest (Balanced)": RandomForestClassifier(n_estimators=100, max_depth=12, class_weight='balanced', random_state=42),
        "Gradient Boosting (Baseline)": GradientBoostingClassifier(n_estimators=100, random_state=42),
        "Gradient Boosting (Tuned)": GradientBoostingClassifier(n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42)
    }

    clf_results = []
    trained_clfs = {}

    for name, model in clf_models.items():
        model.fit(X_train, y_train_fake)
        y_pred = model.predict(X_test)
        y_prob = model.predict_proba(X_test)[:, 1]

        acc = accuracy_score(y_test_fake, y_pred)
        prec = precision_score(y_test_fake, y_pred, zero_division=0)
        rec = recall_score(y_test_fake, y_pred, zero_division=0)
        f1 = f1_score(y_test_fake, y_pred, zero_division=0)
        auc = roc_auc_score(y_test_fake, y_prob)
        cm = confusion_matrix(y_test_fake, y_pred)

        train_acc = accuracy_score(y_train_fake, model.predict(X_train))

        trained_clfs[name] = model
        clf_results.append({
            "Model": name,
            "Accuracy": round(acc, 4),
            "Train Acc": round(train_acc, 4),
            "Precision": round(prec, 4),
            "Recall (Fraud)": round(rec, 4),
            "F1-Score": round(f1, 4),
            "ROC-AUC": round(auc, 4),
            "TN": cm[0][0], "FP": cm[0][1], "FN": cm[1][0], "TP": cm[1][1]
        })

    clf_df = pd.DataFrame(clf_results)
    print(clf_df.to_string(index=False))

    print("\n" + "=" * 80)
    print("STAGE 1: ADVANCED REGRESSION BENCHMARKING (SALARY PREDICTION)")
    print("=" * 80)

    reg_models = {
        "Linear Regression (Baseline)": LinearRegression(),
        "Random Forest Regressor (Tuned)": RandomForestRegressor(n_estimators=150, max_depth=12, random_state=42),
        "Gradient Boosting Regressor (Tuned)": GradientBoostingRegressor(n_estimators=150, max_depth=4, learning_rate=0.08, random_state=42)
    }

    reg_results = []
    trained_regs = {}

    for name, model in reg_models.items():
        model.fit(X_train, y_train_sal)
        y_pred = model.predict(X_test)

        mae = mean_absolute_error(y_test_sal, y_pred)
        rmse = np.sqrt(mean_squared_error(y_test_sal, y_pred))
        r2 = r2_score(y_test_sal, y_pred)
        train_r2 = r2_score(y_train_sal, model.predict(X_train))

        trained_regs[name] = model
        reg_results.append({
            "Model": name,
            "MAE (Rs.)": round(mae, 2),
            "RMSE (Rs.)": round(rmse, 2),
            "R2 Score (Test)": round(r2, 4),
            "R2 Score (Train)": round(train_r2, 4)
        })

    reg_df = pd.DataFrame(reg_results)
    print(reg_df.to_string(index=False))

    return trained_clfs, trained_regs

if __name__ == "__main__":
    run_balanced_benchmarking()
