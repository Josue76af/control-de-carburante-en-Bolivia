WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
SET SQLBLANKLINES ON
-- Ejecutar como propietario del esquema en mantenimiento, con respaldo previo.
DECLARE
    n NUMBER;
    charset VARCHAR2(100);
BEGIN
    SELECT COUNT(*) INTO n FROM web_schema_version WHERE version_num=8;
    IF n<>1 OR USER<>'CARBURANTES' THEN RAISE_APPLICATION_ERROR(-20890,'Se requiere CARBURANTES con versión 8'); END IF;
    SELECT value INTO charset FROM nls_database_parameters WHERE parameter='NLS_CHARACTERSET';
    IF charset<>'AL32UTF8' OR ASCIISTR('ñ')<>'\00F1' THEN
        RAISE_APPLICATION_ERROR(-20891,'Verifique AL32UTF8 y NLS_LANG antes de continuar');
    END IF;
END;
/
-- Cada ALTER es atómico y se puede retomar tras una interrupción.
DECLARE
    PROCEDURE agregar(tabla VARCHAR2, reglas VARCHAR2) IS
        n NUMBER;
    BEGIN
        SELECT COUNT(*) INTO n FROM user_tab_columns WHERE table_name=tabla AND column_name='SEMILLA_NUM';
        IF n=0 THEN EXECUTE IMMEDIATE 'ALTER TABLE '||tabla||' ADD (semilla_num NUMBER(4) UNIQUE, '||reglas||')'; END IF;
    END;
BEGIN
    agregar('PERSONA',q'[CHECK (semilla_num IS NULL OR REGEXP_LIKE(ci,'^[0-9]{8}$','c'))]');
    agregar('VEHICULO',q'[CHECK (semilla_num IS NULL OR (REGEXP_LIKE(placa,'^[0-9]{4}[A-Z]{3}$','c') AND rfid IS NOT NULL AND REGEXP_LIKE(rfid,'^[0-9A-F]{8}$','c')))]');
    agregar('ESTACION_SERVICIO','CHECK (semilla_num IS NULL OR semilla_num BETWEEN 1 AND 20)');
END;
/
-- Solo se reconoce la huella de la semilla de 2025. La clave técnica nunca cambia.
DECLARE
    TYPE textos IS TABLE OF VARCHAR2(80);
    nombres_src textos := textos('Micaela','Joaquín','Alicia','Simón','Elena','Mateo','Camila','David','Rebeca','Rafael','Julia');
    ciudades textos := textos('Cochabamba','La Paz','Santa Cruz de la Sierra','Sucre','Oruro','Potosí','Tarija','Trinidad','Cobija');
    deptos textos := textos('Cochabamba','La Paz','Santa Cruz','Chuquisaca','Oruro','Potosí','Tarija','Beni','Pando');
    nom VARCHAR2(80); ciudad VARCHAR2(80); depto VARCHAR2(80); n NUMBER;
BEGIN
    FOR i IN 1..1000 LOOP
        nom := nombres_src(MOD(i-1,11)+1);
        UPDATE persona SET semilla_num=i, ci=TO_CHAR(i,'FM00000000'),
          nombres=CASE WHEN REGEXP_LIKE(nombres,'[�Ã]') THEN nom ELSE nombres END,
          telefono=COALESCE(telefono,TO_CHAR(70000000+i))
        WHERE ci='DEMO-SIG-'||LPAD(i,4,'0') AND fecha_registro=TIMESTAMP '2025-01-03 08:00:00'
          AND EXISTS (SELECT 1 FROM vehiculo v WHERE v.id_persona=persona.id_persona
                      AND v.numero_ruat='DEMO-RUAT-'||LPAD(i,4,'0') AND v.placa='DS-'||LPAD(i,4,'0'));
    END LOOP;
    FOR i IN 1..1500 LOOP
        UPDATE vehiculo SET semilla_num=i, placa=TO_CHAR(i,'FM0000')||'BOL',rfid=LPAD(TO_CHAR(i,'FMXXXX'),8,'0')
        WHERE placa='DS-'||LPAD(i,4,'0') AND rfid='DEMO-RFID-'||LPAD(i,4,'0')
          AND numero_ruat='DEMO-RUAT-'||LPAD(i,4,'0') AND fecha_registro=TIMESTAMP '2025-01-03 10:00:00'
          AND id_persona=(SELECT id_persona FROM persona WHERE semilla_num=CASE WHEN i=1500 THEN 1 ELSE MOD(i-1,1000)+1 END);
    END LOOP;
    FOR i IN 1..20 LOOP
        ciudad := ciudades(MOD(i-1,9)+1); depto := deptos(MOD(i-1,9)+1);
        UPDATE estacion_servicio e SET semilla_num=i,
          nombre=CASE WHEN nombre='Estación académica '||LPAD(i,2,'0') OR REGEXP_LIKE(nombre,'[�Ã]') THEN 'Estación '||ciudad||' '||LPAD(i,2,'0') ELSE nombre END,
          municipio=CASE WHEN REGEXP_LIKE(municipio,'[�Ã]') THEN ciudad ELSE municipio END,
          departamento=CASE WHEN REGEXP_LIKE(departamento,'[�Ã]') THEN depto ELSE departamento END
        WHERE codigo='DEMO-SIG-'||LPAD(i,2,'0') AND EXISTS (
          SELECT 1 FROM asignacion_estacion a JOIN usuario_sistema u ON u.id_usuario=a.id_usuario
          WHERE a.id_estacion=e.id_estacion AND u.usuario='hist_siges_'||LPAD(i,2,'0') AND u.fecha_registro=TIMESTAMP '2025-01-04 08:00:00');
    END LOOP;
    SELECT COUNT(*) INTO n FROM persona WHERE ci LIKE 'DEMO-SIG-%';
    IF n>0 THEN RAISE_APPLICATION_ERROR(-20892,'Propietarios sin procedencia verificable'); END IF;
    SELECT COUNT(*) INTO n FROM vehiculo WHERE placa LIKE 'DS-%';
    IF n>0 THEN RAISE_APPLICATION_ERROR(-20893,'Vehículos sin procedencia verificable'); END IF;
    SELECT COUNT(*) INTO n FROM estacion_servicio WHERE codigo LIKE 'DEMO-SIG-%' AND semilla_num IS NULL;
    IF n>0 THEN RAISE_APPLICATION_ERROR(-20894,'Estaciones sin procedencia verificable'); END IF;
    MERGE INTO web_schema_version v USING (SELECT 9 num FROM dual) s ON(v.version_num=s.num)
      WHEN NOT MATCHED THEN INSERT(version_num) VALUES(s.num);
END;
/
COMMIT;
