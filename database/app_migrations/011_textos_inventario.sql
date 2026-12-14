-- ASCII source so SQL*Plus cannot corrupt the repair literals.
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET SQLBLANKLINES ON
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM web_schema_version WHERE version_num=10;
    IF n<>1 THEN RAISE_APPLICATION_ERROR(-20898,'Se requiere la migracion 010'); END IF;

    UPDATE tipo_combustible
       SET nombre=UNISTR('Di\00E9sel')
     WHERE codigo='DIESEL'
       AND REGEXP_LIKE(nombre,UNISTR('^Di(\FFFD+|\00C3\00A9)sel$'),'c');

    UPDATE estacion_servicio
       SET nombre=UNISTR('Estaci\00F3n acad\00E9mica ')||LPAD(semilla_num,2,'0')
     WHERE semilla_num BETWEEN 1 AND 20
       AND codigo='DEMO-SIG-'||LPAD(semilla_num,2,'0')
       AND REGEXP_LIKE(nombre,UNISTR('^Estaci(\FFFD+|\00C3\00B3|\00F3)n acad(\FFFD+|\00C3\00A9|\00E9)mica ')
                       ||LPAD(semilla_num,2,'0')||'$','c')
       AND REGEXP_LIKE(nombre,UNISTR('[\FFFD\00C3]'));

    MERGE INTO web_schema_version v USING (SELECT 11 num FROM dual) s ON (v.version_num=s.num)
      WHEN NOT MATCHED THEN INSERT(version_num) VALUES(s.num);
END;
/
COMMIT;
