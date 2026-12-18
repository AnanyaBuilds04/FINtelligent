-- FINtelligent Relational Schema (MySQL 8.x, InnoDB, utf8mb4)
-- All monetary columns use DECIMAL(12,2). Never store banking credentials, OTPs, PINs, CVVs, or full card/account numbers.

CREATE DATABASE IF NOT EXISTS fintelligent
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE fintelligent;

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  currency CHAR(3) NOT NULL DEFAULT 'INR',
  locale VARCHAR(16) NOT NULL DEFAULT 'en-IN',
  state VARCHAR(80) NULL,
  failed_login_attempts INT UNSIGNED NOT NULL DEFAULT 0,
  locked_until DATETIME NULL,
  last_login DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Expense Categories (NULL user_id = system default; non-NULL = user-defined)
CREATE TABLE IF NOT EXISTS expense_categories (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NULL,
  name VARCHAR(80) NOT NULL,
  slug VARCHAR(80) NOT NULL,
  planner_bucket ENUM(
    'essential_expenses',
    'household_expenses',
    'savings',
    'investments_goals',
    'emergency_fund',
    'personal_expenses'
  ) NOT NULL DEFAULT 'household_expenses',
  is_default TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_exp_cat_user (user_id),
  UNIQUE KEY uq_exp_cat_user_slug (user_id, slug),
  CONSTRAINT fk_exp_cat_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Income Records
CREATE TABLE IF NOT EXISTS income_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  source VARCHAR(120) NOT NULL,
  amount DECIMAL(12,2) NOT NULL,
  income_date DATE NOT NULL,
  notes VARCHAR(500) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_income_user_date (user_id, income_date),
  CONSTRAINT chk_income_amount CHECK (amount > 0),
  CONSTRAINT fk_income_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Expense Records
CREATE TABLE IF NOT EXISTS expense_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  category_id BIGINT UNSIGNED NOT NULL,
  amount DECIMAL(12,2) NOT NULL,
  expense_date DATE NOT NULL,
  description VARCHAR(300) NULL,
  payment_mode ENUM('UPI','Cash','Debit Card','Credit Card','NetBanking','Auto-Debit','Other') NOT NULL DEFAULT 'UPI',
  source_payment_id BIGINT UNSIGNED NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_expense_user_date (user_id, expense_date),
  KEY idx_expense_user_cat (user_id, category_id),
  CONSTRAINT chk_expense_amount CHECK (amount > 0),
  CONSTRAINT fk_expense_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_expense_category FOREIGN KEY (category_id) REFERENCES expense_categories (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Budget Allocations (Monthly category budgets)
CREATE TABLE IF NOT EXISTS budget_allocations (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  category_id BIGINT UNSIGNED NOT NULL,
  budget_month TINYINT UNSIGNED NOT NULL,
  budget_year SMALLINT UNSIGNED NOT NULL,
  allocated_amount DECIMAL(12,2) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_budget_user_cat_period (user_id, category_id, budget_year, budget_month),
  KEY idx_budget_user_period (user_id, budget_year, budget_month),
  CONSTRAINT chk_budget_month CHECK (budget_month BETWEEN 1 AND 12),
  CONSTRAINT chk_budget_amount CHECK (allocated_amount >= 0),
  CONSTRAINT fk_budget_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_budget_category FOREIGN KEY (category_id) REFERENCES expense_categories (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Salary Plans & Bucket Items
CREATE TABLE IF NOT EXISTS salary_plans (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  plan_month TINYINT UNSIGNED NOT NULL,
  plan_year SMALLINT UNSIGNED NOT NULL,
  monthly_salary DECIMAL(12,2) NOT NULL,
  notes VARCHAR(500) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_salary_user_period (user_id, plan_year, plan_month),
  CONSTRAINT chk_salary_month CHECK (plan_month BETWEEN 1 AND 12),
  CONSTRAINT chk_salary_amount CHECK (monthly_salary >= 0),
  CONSTRAINT fk_salary_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS salary_plan_items (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  plan_id BIGINT UNSIGNED NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL,
  bucket_key ENUM(
    'essential_expenses',
    'household_expenses',
    'savings',
    'investments_goals',
    'emergency_fund',
    'personal_expenses'
  ) NOT NULL,
  bucket_label VARCHAR(80) NOT NULL,
  percentage DECIMAL(5,2) NOT NULL,
  allocated_amount DECIMAL(12,2) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_plan_bucket (plan_id, bucket_key),
  KEY idx_plan_items_user (user_id),
  CONSTRAINT chk_plan_pct CHECK (percentage >= 0 AND percentage <= 100),
  CONSTRAINT chk_plan_amt CHECK (allocated_amount >= 0),
  CONSTRAINT fk_plan_item_plan FOREIGN KEY (plan_id) REFERENCES salary_plans (id) ON DELETE CASCADE,
  CONSTRAINT fk_plan_item_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Financial Goals
CREATE TABLE IF NOT EXISTS financial_goals (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  name VARCHAR(140) NOT NULL,
  target_amount DECIMAL(12,2) NOT NULL,
  saved_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
  monthly_contribution DECIMAL(12,2) NOT NULL DEFAULT 0.00,
  target_date DATE NULL,
  bucket_key ENUM('savings','investments_goals','emergency_fund') NOT NULL DEFAULT 'investments_goals',
  status ENUM('active','completed','paused') NOT NULL DEFAULT 'active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_goals_user (user_id),
  CONSTRAINT chk_goal_target CHECK (target_amount > 0),
  CONSTRAINT chk_goal_saved CHECK (saved_amount >= 0),
  CONSTRAINT chk_goal_monthly CHECK (monthly_contribution >= 0),
  CONSTRAINT fk_goal_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. Utility & Recurring Bills
CREATE TABLE IF NOT EXISTS bills (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  title VARCHAR(140) NOT NULL,
  bill_type ENUM('electricity','water','internet','gas','rent','subscription','insurance','other') NOT NULL DEFAULT 'other',
  amount DECIMAL(12,2) NOT NULL,
  due_date DATE NOT NULL,
  recurrence_type ENUM('one_time','monthly','quarterly','yearly','custom') NOT NULL DEFAULT 'monthly',
  recurrence_interval_days INT UNSIGNED NULL,
  status ENUM('pending','paid') NOT NULL DEFAULT 'pending',
  notes VARCHAR(400) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_bills_user_due (user_id, due_date, status),
  CONSTRAINT chk_bill_amount CHECK (amount > 0),
  CONSTRAINT fk_bill_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9. Loan EMI Records
CREATE TABLE IF NOT EXISTS emi_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  lender_name VARCHAR(140) NOT NULL,
  loan_name VARCHAR(140) NULL,
  principal_amount DECIMAL(12,2) NOT NULL,
  interest_rate DECIMAL(5,2) NOT NULL,
  tenure_months INT UNSIGNED NOT NULL,
  emi_amount DECIMAL(12,2) NOT NULL,
  start_date DATE NOT NULL,
  due_day TINYINT UNSIGNED NOT NULL,
  next_due_date DATE NOT NULL,
  remaining_instalments INT UNSIGNED NOT NULL,
  status ENUM('active','completed') NOT NULL DEFAULT 'active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_emi_user_due (user_id, next_due_date, status),
  CONSTRAINT chk_emi_principal CHECK (principal_amount > 0),
  CONSTRAINT chk_emi_rate CHECK (interest_rate >= 0),
  CONSTRAINT chk_emi_tenure CHECK (tenure_months > 0),
  CONSTRAINT chk_emi_amount CHECK (emi_amount > 0),
  CONSTRAINT chk_emi_due_day CHECK (due_day BETWEEN 1 AND 31),
  CONSTRAINT fk_emi_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 10. Payment History (for Bills and EMIs)
CREATE TABLE IF NOT EXISTS payment_history (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  obligation_type ENUM('bill','emi') NOT NULL,
  bill_id BIGINT UNSIGNED NULL,
  emi_id BIGINT UNSIGNED NULL,
  title VARCHAR(160) NOT NULL,
  paid_amount DECIMAL(12,2) NOT NULL,
  paid_date DATE NOT NULL,
  due_date_covered DATE NULL,
  linked_expense_id BIGINT UNSIGNED NULL,
  notes VARCHAR(400) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_pay_hist_user_date (user_id, paid_date),
  CONSTRAINT chk_pay_amount CHECK (paid_amount > 0),
  CONSTRAINT fk_pay_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_pay_bill FOREIGN KEY (bill_id) REFERENCES bills (id) ON DELETE SET NULL,
  CONSTRAINT fk_pay_emi FOREIGN KEY (emi_id) REFERENCES emi_records (id) ON DELETE SET NULL,
  CONSTRAINT fk_pay_expense FOREIGN KEY (linked_expense_id) REFERENCES expense_records (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 11. Government Welfare Schemes & Normalized Rules/Documents
CREATE TABLE IF NOT EXISTS government_schemes (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  scheme_code VARCHAR(80) NOT NULL,
  name VARCHAR(220) NOT NULL,
  category VARCHAR(80) NOT NULL,
  level ENUM('central','state') NOT NULL DEFAULT 'central',
  state_name VARCHAR(80) NULL,
  ministry_or_dept VARCHAR(200) NULL,
  description TEXT NOT NULL,
  benefits_summary TEXT NULL,
  eligibility_summary TEXT NULL,
  application_procedure TEXT NULL,
  official_url VARCHAR(500) NULL,
  source_url VARCHAR(500) NOT NULL,
  last_verified DATE NOT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_scheme_code (scheme_code),
  KEY idx_scheme_cat_level (category, level)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS scheme_criteria (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  scheme_id BIGINT UNSIGNED NOT NULL,
  field_name VARCHAR(64) NOT NULL,
  operator ENUM('eq','neq','lte','gte','in','bool_true','bool_false') NOT NULL,
  expected_value VARCHAR(500) NOT NULL,
  criterion_label VARCHAR(255) NOT NULL,
  is_required TINYINT(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  KEY idx_criteria_scheme (scheme_id),
  CONSTRAINT fk_criteria_scheme FOREIGN KEY (scheme_id) REFERENCES government_schemes (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS scheme_documents (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  scheme_id BIGINT UNSIGNED NOT NULL,
  document_name VARCHAR(200) NOT NULL,
  is_mandatory TINYINT(1) NOT NULL DEFAULT 1,
  notes VARCHAR(255) NULL,
  PRIMARY KEY (id),
  KEY idx_docs_scheme (scheme_id),
  CONSTRAINT fk_docs_scheme FOREIGN KEY (scheme_id) REFERENCES government_schemes (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 12. Eligibility Assessments & Results
CREATE TABLE IF NOT EXISTS eligibility_assessments (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  profile_json JSON NOT NULL,
  assessed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_assess_user_date (user_id, assessed_at),
  CONSTRAINT fk_assess_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS eligibility_assessment_results (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  assessment_id BIGINT UNSIGNED NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL,
  scheme_id BIGINT UNSIGNED NOT NULL,
  status ENUM('Potentially Eligible','Not Eligible','Insufficient Information') NOT NULL,
  failing_criteria JSON NULL,
  missing_fields JSON NULL,
  PRIMARY KEY (id),
  KEY idx_assess_res_assess (assessment_id),
  KEY idx_assess_res_user (user_id),
  CONSTRAINT fk_assess_res_assessment FOREIGN KEY (assessment_id) REFERENCES eligibility_assessments (id) ON DELETE CASCADE,
  CONSTRAINT fk_assess_res_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_assess_res_scheme FOREIGN KEY (scheme_id) REFERENCES government_schemes (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 13. Fraud Analysis History
CREATE TABLE IF NOT EXISTS fraud_analysis_history (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  message_hash CHAR(64) NOT NULL,
  message_length INT UNSIGNED NOT NULL,
  stored_message TEXT NULL,
  store_text_opt_in TINYINT(1) NOT NULL DEFAULT 0,
  model_label VARCHAR(80) NOT NULL,
  model_probability DECIMAL(6,4) NULL,
  risk_level VARCHAR(40) NOT NULL,
  model_version VARCHAR(80) NOT NULL,
  red_flags_json JSON NOT NULL,
  advice_json JSON NOT NULL,
  analyzed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_fraud_user_date (user_id, analyzed_at),
  CONSTRAINT fk_fraud_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 14. Security Audit Log
CREATE TABLE IF NOT EXISTS audit_log (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NULL,
  event_type VARCHAR(80) NOT NULL,
  ip_address VARCHAR(64) NULL,
  user_agent VARCHAR(255) NULL,
  details VARCHAR(500) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_audit_user_date (user_id, created_at),
  CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
