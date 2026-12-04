-- ============================================================================
-- Ticket: RITM00001
-- Purpose: Add fulfillment tracking column, create shipment audit table,
--          index foreign key, and update baseline seed record safely.
-- ============================================================================

-- 1. Compliant ALTER TABLE ADD with NOT NULL + DEFAULT (STD-01..STD-04)
ALTER TABLE CUSTOMER_ORDER ADD (
    CHANNEL_NAME VARCHAR2(30) DEFAULT 'DIRECT' NOT NULL
);

-- 2. Compliant new table with <=30 char names and valid suffixes (STD-01..STD-03)
CREATE TABLE ORDER_SHIPMENT (
    SHIPMENT_ID     NUMBER(12)      NOT NULL,
    ORDER_ID        NUMBER(12)      NOT NULL,
    CARRIER_NAME    VARCHAR2(60)    NOT NULL,
    TRACKING_TEXT   VARCHAR2(80),
    PACKAGE_QTY     NUMBER(6)       DEFAULT 1 NOT NULL,
    CONSTRAINT PK_ORDER_SHIPMENT PRIMARY KEY (SHIPMENT_ID),
    CONSTRAINT FK_SHIP_ORDER FOREIGN KEY (ORDER_ID)
        REFERENCES CUSTOMER_ORDER (ORDER_ID)
);

-- 3. Index lifecycle compliance: DROP INDEX precedes CREATE INDEX (STD-05)
--    Also prevents unindexed FK locking issues in Oracle!
DROP INDEX IDX_SHIP_ORDER_ID;
CREATE INDEX IDX_SHIP_ORDER_ID ON ORDER_SHIPMENT (ORDER_ID);

-- 4. Safe DML with explicit WHERE clause (avoids RISK-02 unbounded DML block)
UPDATE CUSTOMER_ORDER
   SET NOTES_TEXT = 'UPDATED VIA RITM00001 PIPELINE'
 WHERE CUSTOMER_ID = 1 ;