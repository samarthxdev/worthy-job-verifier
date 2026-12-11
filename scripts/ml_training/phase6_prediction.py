"""
Phase 6: Terminal Menu CLI
Refactored to consume Stage 2 modular services.
"""

import os
import warnings
from services import JobIntelligenceService, COMPANY_SIZES, EXPERIENCE_LEVELS, DEGREES, JOB_TYPES, INDUSTRIES, EMAIL_DOMAINS

warnings.filterwarnings('ignore')

intelligence_service = JobIntelligenceService()

def select_option(title, options):
    print(f"\nSelect {title}:")
    keys = list(options.keys())
    for i, k in enumerate(keys, 1):
        print(f"  {i}. {k}")
    while True:
        try:
            choice = int(input(f"Enter option (1-{len(keys)}): "))
            if 1 <= choice <= len(keys):
                selected_key = keys[choice - 1]
                return selected_key
            print("Invalid option number. Try again.")
        except ValueError:
            print("Please enter a valid number.")

def ask_yes_no(prompt):
    while True:
        ans = input(f"  {prompt} (yes/no): ").strip().lower()
        if ans in ['yes', 'y']:
            return 1, 'Yes'
        elif ans in ['no', 'n']:
            return 0, 'No'
        print("Enter 'yes' or 'no'.")

def ask_number(prompt):
    while True:
        try:
            val = float(input(f"  {prompt}: "))
            if val >= 0:
                return val
            print("Value cannot be negative.")
        except ValueError:
            print("Please enter a valid number.")

def predict_salary_menu():
    print("\n--- SALARY PREDICTION ---")
    comp_size = select_option("Company Size", COMPANY_SIZES)
    exp = select_option("Experience Level", EXPERIENCE_LEVELS)
    degree = select_option("Degree Required", DEGREES)
    remote_val, rem_label = ask_yes_no("Is this a Remote job?")
    jtype = select_option("Job Type", JOB_TYPES)
    ind = select_option("Industry", INDUSTRIES)
    skills = input("\nEnter Required Skills (comma separated): ").strip() or "Not specified"

    input_data = {
        'company_size': comp_size,
        'experience': exp,
        'degree': degree,
        'remote': remote_val,
        'job_type': jtype,
        'industry': ind,
        'skills': skills
    }

    report = intelligence_service.analyze_job(input_data)
    sal_res = report.salary_analysis

    print("\n----------------------------------")
    print(f"Details: {exp} | {degree} | {comp_size} | {ind}")
    print(f"Skills : {skills}")
    print("----------------------------------")
    print(f"Estimated Salary: {sal_res['predicted_salary']}")
    print(f"Expected Range  : {sal_res['expected_range_str']}")
    print("----------------------------------")

def detect_fake_menu():
    print("\n--- FAKE JOB DETECTION ---")
    site_val, _ = ask_yes_no("Does company have a Website?")
    logo_val, _ = ask_yes_no("Does company have a Logo?")
    email_domain = select_option("Email Domain", EMAIL_DOMAINS)
    fee_val, _ = ask_yes_no("Is there an Application Fee?")
    urgent_val, _ = ask_yes_no("Is it Urgent Hiring?")
    comp_size = select_option("Company Size", COMPANY_SIZES)
    exp = select_option("Experience Level", EXPERIENCE_LEVELS)
    salary = ask_number("Advertised Salary (Rs.)")
    degree = select_option("Degree Required", DEGREES)

    input_data = {
        'has_website': site_val,
        'has_logo': logo_val,
        'email_domain': email_domain,
        'application_fee': fee_val,
        'urgent_hiring': urgent_val,
        'company_size': comp_size,
        'experience': exp,
        'salary': salary,
        'degree': degree
    }

    report = intelligence_service.analyze_job(input_data)
    safe_res = report.safety_analysis

    print("\n===============================")
    print(f"   PREDICTION: {safe_res['prediction_label']}")
    print("===============================")
    print(f"Confidence Level: {safe_res['confidence']:.2f}%")
    print(f"Company Trust Score: {safe_res['job_safety_score']}/100")
    print(f"Fraud Risk Level   : {safe_res['risk_level']}")

    print("\nReasons / Red Flags:")
    for rf in safe_res['red_flags']:
        print(f"  - {rf}")

def main():
    while True:
        print("\n===========================")
        print("   FAKE JOB DETECTOR MENU  ")
        print("===========================")
        print("1. Predict Salary")
        print("2. Detect Fake Job")
        print("3. Exit")
        c = input("\nEnter choice (1-3): ").strip()
        if c == '1':
            predict_salary_menu()
        elif c == '2':
            detect_fake_menu()
        elif c == '3':
            print("\nExiting program. Bye!")
            break
        else:
            print("Invalid selection. Please choose 1, 2, or 3.")

if __name__ == '__main__':
    main()
