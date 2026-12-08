-- ============================================================================
-- Ticket: RITM00002 (Intentional Negative-Test / Fast-Fail Demo Script)
-- Location: sql/migrations/RITM00002_failing_demo.sql
-- Purpose: Showcase Scenario A during live technical interviews by triggering
--          application naming/DDL standards (STD-01..STD-05) and DBRE
--          operational risk guardrails (RISK-01..RISK-03) BEFORE touching RDS.
-- ============================================================================

-- 1. Triggers STD-01 (Table & Constraint > 30 chars), STD-02 (Column > 30 chars),
--    and STD-03 (Invalid column suffix '_DATE' instead of _ID/_NAME/_TEXT/_QTY)
CREATE TABLE CUSTOMER_ORDER_AUDIT_HISTORY_ARCHIVE (
    AUDIT_ID                                NUMBER(12)      NOT NULL,
    EXTERNAL_WAREHOUSE_REFERENCE_NUMBER_ID  NUMBER(12)      NOT NULL,
    CREATED_DATE                            DATE            NOT NULL,
    CONSTRAINT PK_CUSTOMER_ORDER_AUDIT_HIST_ARCHIVE PRIMARY KEY (AUDIT_ID)
);

-- 2. Triggers STD-04: ALTER TABLE ... ADD with NOT NULL but missing DEFAULT
--    (Would fail on non-empty tables or force table lock in older Oracle versions)
ALTER TABLE CUSTOMER_ORDER ADD (
    PRIORITY_TEXT VARCHAR2(20) NOT NULL
);

-- 3. Triggers STD-05: CREATE INDEX without a preceding 'DROP INDEX' statement
CREATE INDEX IDX_ORDER_PRIORITY ON CUSTOMER_ORDER (PRIORITY_TEXT);

-- 4. Triggers RISK-03 (Warning / Review Required): Locking DDL & full-table scan
--    validation (MODIFY column + ADD CONSTRAINT without NOVALIDATE)
ALTER TABLE CUSTOMER_ORDER MODIFY (NOTES_TEXT VARCHAR2(500));

ALTER TABLE CUSTOMER_ORDER ADD CONSTRAINT CHK_ORDER_ITEM_QTY
    CHECK (ITEM_QTY > 0);

-- 5. Triggers RISK-02 (High Risk - Blocks PR): Unbounded UPDATE missing WHERE clause
--    (Prevents accidental full-table data corruption and UNDO exhaustion)
UPDATE CUSTOMER_ACCT
   SET STATUS_TEXT = 'SUSPENDED';

-- 6. Triggers RISK-01 (High Risk - Blocks PR): Destructive DDL (TRUNCATE / DROP TABLE)
TRUNCATE TABLE CUSTOMER_ORDER;