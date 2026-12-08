-- Aplicar como CARBURANTES en FREEPDB1 después de revisar conflictos heredados.
WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK
SET DEFINE OFF

DECLARE
    v_duplicados NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_duplicados
      FROM (SELECT UPPER(TRIM(placa)) FROM vehiculo
              GROUP BY UPPER(TRIM(placa)) HAVING COUNT(*) > 1);
    IF v_duplicados > 0 THEN
        RAISE_APPLICATION_ERROR(-20805, 'Hay placas duplicadas al normalizar; revisar antes de migrar');
    END IF;
END;
/

ALTER TABLE vehiculo ADD (rfid VARCHAR2(80 CHAR));
CREATE UNIQUE INDEX ux_vehiculo_placa_normal ON vehiculo(UPPER(TRIM(placa)));
CREATE UNIQUE INDEX ux_vehiculo_rfid_normal ON vehiculo(UPPER(TRIM(rfid)));
ALTER TABLE vehiculo DROP CONSTRAINT ck_vehiculo_estado;
ALTER TABLE vehiculo ADD CONSTRAINT ck_vehiculo_estado
    CHECK (estado IN ('ACTIVO','INACTIVO','BLOQUEADO','PENDIENTE','BAJA'));
ALTER TABLE estacion_servicio DROP CONSTRAINT ck_estacion_est;
ALTER TABLE estacion_servicio ADD CONSTRAINT ck_estacion_est
    CHECK (estado IN ('ACTIVA','INACTIVA','BLOQUEADA','MANTENIMIENTO','SUSPENDIDA'));

CREATE OR REPLACE TRIGGER trg_habilitacion_limite
FOR INSERT OR UPDATE OF id_persona,id_vehiculo,habilitado_desde,habilitado_hasta ON habilitacion_vehiculo
COMPOUND TRIGGER
    TYPE t_personas IS TABLE OF NUMBER INDEX BY PLS_INTEGER;
    g_ids t_personas;
    g_ahora TIMESTAMP;

    BEFORE STATEMENT IS
    BEGIN
        g_ahora := CAST(SYSTIMESTAMP AS TIMESTAMP);
    END BEFORE STATEMENT;

    BEFORE EACH ROW IS
        v_propietario vehiculo.id_persona%TYPE;
    BEGIN
        IF :NEW.habilitado_hasta IS NULL OR :NEW.habilitado_hasta > g_ahora THEN
            SELECT id_persona INTO v_propietario FROM persona WHERE id_persona=:NEW.id_persona FOR UPDATE;
            SELECT id_persona INTO v_propietario FROM vehiculo WHERE id_vehiculo=:NEW.id_vehiculo;
            IF v_propietario <> :NEW.id_persona THEN
                RAISE_APPLICATION_ERROR(-20811, 'La habilitación debe pertenecer al propietario vigente');
            END IF;
            g_ids(g_ids.COUNT+1) := :NEW.id_persona;
        END IF;
    END BEFORE EACH ROW;

    AFTER STATEMENT IS
        v_limite politica_subvencion.max_vehiculos%TYPE;
        v_pico NUMBER;
        v_persona NUMBER;
        v_fecha DATE := TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE));
    BEGIN
        IF g_ids.COUNT > 0 THEN
            BEGIN
                SELECT max_vehiculos INTO v_limite FROM politica_subvencion
                 WHERE vigencia_desde<=v_fecha AND (vigencia_hasta IS NULL OR vigencia_hasta>v_fecha)
                 ORDER BY vigencia_desde DESC, id_politica DESC FETCH FIRST 1 ROW ONLY;
            EXCEPTION WHEN NO_DATA_FOUND THEN
                RAISE_APPLICATION_ERROR(-20812, 'No hay una política de subvención vigente');
            END;
            FOR i IN 1..g_ids.COUNT LOOP
                v_persona := g_ids(i);
                SELECT NVL(MAX(total),0) INTO v_pico
                  FROM (
                    SELECT h.habilitado_desde,
                           (SELECT COUNT(*) FROM habilitacion_vehiculo x
                             WHERE x.id_persona=h.id_persona
                               AND x.habilitado_desde<=GREATEST(h.habilitado_desde,g_ahora)
                               AND (x.habilitado_hasta IS NULL
                                    OR x.habilitado_hasta>GREATEST(h.habilitado_desde,g_ahora))) total
                      FROM habilitacion_vehiculo h
                     WHERE h.id_persona=v_persona
                       AND (h.habilitado_hasta IS NULL OR h.habilitado_hasta>g_ahora)
                  );
                IF v_pico > v_limite THEN
                    RAISE_APPLICATION_ERROR(-20813, 'El número de habilitaciones supera la política vigente');
                END IF;
                SELECT COUNT(*) INTO v_pico
                  FROM habilitacion_vehiculo x JOIN habilitacion_vehiculo y
                    ON y.id_vehiculo=x.id_vehiculo AND y.id_habilitacion>x.id_habilitacion
                 WHERE (x.id_persona=v_persona OR y.id_persona=v_persona)
                   AND (x.habilitado_hasta IS NULL OR x.habilitado_hasta>GREATEST(y.habilitado_desde,g_ahora))
                   AND (y.habilitado_hasta IS NULL OR y.habilitado_hasta>GREATEST(x.habilitado_desde,g_ahora));
                IF v_pico > 0 THEN
                    RAISE_APPLICATION_ERROR(-20814, 'Las vigencias de habilitación se superponen');
                END IF;
            END LOOP;
        END IF;
    END AFTER STATEMENT;
END trg_habilitacion_limite;
/
SHOW ERRORS TRIGGER trg_habilitacion_limite

DECLARE
    v_errores NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_errores FROM user_errors
     WHERE name='TRG_HABILITACION_LIMITE' AND type='TRIGGER' AND attribute='ERROR';
    IF v_errores > 0 THEN
        RAISE_APPLICATION_ERROR(-20815, 'Trigger de habilitaciones inválido');
    END IF;
END;
/
ALTER TRIGGER trg_vehiculo_max_dos DISABLE;

INSERT INTO web_schema_version(version_num) VALUES (5);
COMMIT;
