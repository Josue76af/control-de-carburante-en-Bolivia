-- Read-only scan. Report counts only, including historical text and audit fields.
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET SERVEROUTPUT ON SIZE UNLIMITED
SET SQLBLANKLINES ON
DECLARE
    n NUMBER;
    total NUMBER := 0;
    patron VARCHAR2(100) := UNISTR('\FFFD|\00C3[\0080-\00BF]|\00C2\00B0|\00EF\00BF\00BD');
BEGIN
    FOR c IN (
        SELECT t.table_name, c.column_name
          FROM user_tables t JOIN user_tab_columns c ON c.table_name=t.table_name
         WHERE c.data_type IN ('VARCHAR2','NVARCHAR2','CHAR','NCHAR','CLOB','NCLOB')
           AND t.nested='NO' AND t.secondary='N'
         ORDER BY t.table_name,c.column_id
    ) LOOP
        EXECUTE IMMEDIATE 'SELECT COUNT(*) FROM '||DBMS_ASSERT.ENQUOTE_NAME(c.table_name,FALSE)||
            ' WHERE REGEXP_LIKE('||DBMS_ASSERT.ENQUOTE_NAME(c.column_name,FALSE)||',:patron,''c'')'
            INTO n USING patron;
        IF n>0 THEN
            DBMS_OUTPUT.PUT_LINE(c.table_name||'.'||c.column_name||' = '||n);
            total := total+n;
        END IF;
    END LOOP;
    DBMS_OUTPUT.PUT_LINE('Valores de texto para revisar = '||total);
END;
/
