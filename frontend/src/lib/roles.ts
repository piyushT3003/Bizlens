/** Column roles understood by the backend (backend/app/services/role_inferrer.py ROLE_TAXONOMY). */
export const COLUMN_ROLES = [
  "date",
  "revenue",
  "profit",
  "cost",
  "quantity",
  "category",
  "region",
  "product",
  "customer",
  "margin",
  "discount",
  "id",
  "text",
  "other",
] as const;

export type ColumnRole = (typeof COLUMN_ROLES)[number];
