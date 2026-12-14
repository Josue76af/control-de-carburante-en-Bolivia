WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK
SET DEFINE OFF

ALTER TABLE estacion_servicio ADD (
    responsable VARCHAR2(150 CHAR),
    horario VARCHAR2(100 CHAR),
    telefono VARCHAR2(25 CHAR),
    correo VARCHAR2(254 CHAR)
);

-- Los cambios de catálogo pasan por procedimientos de propietario del esquema.
-- El precio previo se cierra y el nuevo se abre en la misma transacción.
CREATE OR REPLACE PROCEDURE prc_siges_precio (
    p_combustible IN NUMBER, p_tarifa IN VARCHAR2, p_precio IN NUMBER, p_inicio IN DATE
) AS
    v_id NUMBER;
    v_desde DATE;
    v_hasta DATE;
    v_hoy DATE := TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE));
BEGIN
    SAVEPOINT catalogo_precio;
    IF p_inicio IS NULL OR p_inicio<=v_hoy OR p_inicio<>TRUNC(p_inicio)
        OR p_precio IS NULL OR p_precio<=0 OR ROUND(p_precio,2)<>p_precio
        OR p_tarifa IS NULL OR p_tarifa NOT IN ('SUBVENCIONADO','INTERNACIONAL') THEN
        RAISE_APPLICATION_ERROR(-20821,'El precio y la fecha futura de vigencia deben ser válidos');
    END IF;

    SELECT id_combustible INTO v_id FROM tipo_combustible
     WHERE id_combustible=p_combustible AND estado='A' FOR UPDATE;

    BEGIN
        SELECT id_precio,vigencia_desde,vigencia_hasta INTO v_id,v_desde,v_hasta
          FROM precio_combustible WHERE id_combustible=p_combustible AND tarifa=p_tarifa
         ORDER BY vigencia_desde DESC,id_precio DESC FETCH FIRST 1 ROW ONLY;
        IF p_inicio<=v_desde OR (v_hasta IS NOT NULL AND p_inicio<v_hasta) THEN
            RAISE_APPLICATION_ERROR(-20822,'El nuevo precio se superpone con el último período registrado');
        END IF;
        IF v_hasta IS NULL THEN
            UPDATE precio_combustible SET vigencia_hasta=p_inicio WHERE id_precio=v_id;
        END IF;
    EXCEPTION WHEN NO_DATA_FOUND THEN NULL;
    END;

    INSERT INTO precio_combustible(id_combustible,tarifa,precio_litro,vigencia_desde)
    VALUES(p_combustible,p_tarifa,p_precio,p_inicio);
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO catalogo_precio;
        RAISE_APPLICATION_ERROR(-20823,'Combustible activo no encontrado');
    WHEN OTHERS THEN
        ROLLBACK TO catalogo_precio;
        RAISE;
END prc_siges_precio;
/
SHOW ERRORS PROCEDURE prc_siges_precio

CREATE OR REPLACE PROCEDURE prc_siges_politica (
    p_litros IN NUMBER, p_maximo IN NUMBER, p_inicio IN DATE, p_motivo IN VARCHAR2
) AS
    v_id NUMBER;
    v_desde DATE;
    v_hasta DATE;
    v_hoy DATE := TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE));
BEGIN
    SAVEPOINT catalogo_politica;
    IF p_inicio IS NULL OR p_inicio<=v_hoy OR p_inicio<>TRUNC(p_inicio)
        OR p_litros IS NULL OR p_litros<=0 OR ROUND(p_litros,2)<>p_litros
        OR p_maximo IS NULL OR p_maximo NOT BETWEEN 1 AND 999
        OR p_maximo<>TRUNC(p_maximo) OR TRIM(p_motivo) IS NULL THEN
        RAISE_APPLICATION_ERROR(-20824,'La política requiere valores válidos y una vigencia futura');
    END IF;

    SELECT version_num INTO v_id FROM web_schema_version WHERE version_num=7 FOR UPDATE;
    BEGIN
        SELECT id_politica,vigencia_desde,vigencia_hasta INTO v_id,v_desde,v_hasta
          FROM politica_subvencion
         ORDER BY vigencia_desde DESC,id_politica DESC FETCH FIRST 1 ROW ONLY;
        IF p_inicio<=v_desde OR (v_hasta IS NOT NULL AND p_inicio<v_hasta) THEN
            RAISE_APPLICATION_ERROR(-20825,'La nueva política se superpone con la última vigencia');
        END IF;
        IF v_hasta IS NULL THEN
            UPDATE politica_subvencion SET vigencia_hasta=p_inicio WHERE id_politica=v_id;
        END IF;
    EXCEPTION WHEN NO_DATA_FOUND THEN NULL;
    END;
    INSERT INTO politica_subvencion(vigencia_desde,litros_semanales,max_vehiculos,motivo)
    VALUES (p_inicio,p_litros,p_maximo,p_motivo);
EXCEPTION WHEN OTHERS THEN
    ROLLBACK TO catalogo_politica;
    RAISE;
END prc_siges_politica;
/
SHOW ERRORS PROCEDURE prc_siges_politica

DECLARE
    v_errores NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_errores FROM user_errors
     WHERE name IN ('PRC_SIGES_PRECIO','PRC_SIGES_POLITICA') AND type='PROCEDURE' AND attribute='ERROR';
    IF v_errores>0 THEN
        RAISE_APPLICATION_ERROR(-20826, 'Procedimientos de catálogo inválidos');
    END IF;
END;
/
GRANT SELECT ON precio_combustible TO CARBURANTES_API;
GRANT EXECUTE ON prc_siges_precio TO CARBURANTES_API;
GRANT EXECUTE ON prc_siges_politica TO CARBURANTES_API;
GRANT INSERT ON estacion_servicio TO CARBURANTES_API;
GRANT UPDATE (nombre,departamento,municipio,direccion,latitud,longitud,estado,responsable,horario,telefono,correo)
    ON estacion_servicio TO CARBURANTES_API;
INSERT INTO web_schema_version(version_num) VALUES (8);
COMMIT;
