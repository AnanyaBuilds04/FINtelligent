-- Default Household Expense Categories mapped to Salary Planner Buckets
-- user_id IS NULL marks system-wide defaults (read-only for users; user-defined categories have user_id set)

INSERT IGNORE INTO expense_categories (user_id, name, slug, planner_bucket, is_default) VALUES
  (NULL, 'Food and groceries', 'food-and-groceries', 'household_expenses', 1),
  (NULL, 'Rent', 'rent', 'essential_expenses', 1),
  (NULL, 'Education', 'education', 'essential_expenses', 1),
  (NULL, 'Healthcare', 'healthcare', 'essential_expenses', 1),
  (NULL, 'Transportation', 'transportation', 'essential_expenses', 1),
  (NULL, 'Utilities', 'utilities', 'essential_expenses', 1),
  (NULL, 'Entertainment', 'entertainment', 'personal_expenses', 1),
  (NULL, 'Household requirements', 'household-requirements', 'household_expenses', 1),
  (NULL, 'Other', 'other', 'personal_expenses', 1);
