WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK
SET DEFINE OFF

-- Respuesta visible al propietario. Las transiciones anteriores se conservan en auditoría.
ALTER TABLE reclamo ADD (respuesta VARCHAR2(500 CHAR));

CREATE OR REPLACE PROCEDURE prc_m2_registrar_recepcion (
    p_id_lote IN NUMBER,
    p_id_tanque IN NUMBER,
    p_id_usuario IN NUMBER,
    p_litros IN NUMBER,
    p_num_documento IN VARCHAR2
) AS
    v_comb_lote lote_combustible.id_combustible%TYPE;
    v_comb_tanque tanque_estacion.id_combustible%TYPE;
    v_proveedor lote_combustible.proveedor%TYPE;
    v_saldo tanque_estacion.saldo_estimado_l%TYPE;
    v_capacidad tanque_estacion.capacidad_max_l%TYPE;
    v_estacion tanque_estacion.id_estacion%TYPE;
    v_estado tanque_estacion.estado%TYPE;
    v_id_recepcion recepcion_combustible.id_recepcion%TYPE;
    v_permisos NUMBER;
    v_hoy DATE := TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE));
BEGIN
    SAVEPOINT m2_recepcion;
    IF p_litros IS NULL OR p_litros<=0 OR p_litros<>ROUND(p_litros,2) THEN
        RAISE_APPLICATION_ERROR(-20601, 'Los litros deben ser positivos y tener hasta dos decimales');
    END IF;
    IF TRIM(p_num_documento) IS NULL OR LENGTH(TRIM(p_num_documento))>80 THEN
        RAISE_APPLICATION_ERROR(-20607, 'El documento de recepción es obligatorio');
    END IF;

    SELECT id_combustible, saldo_estimado_l, capacidad_max_l, id_estacion, estado
      INTO v_comb_tanque, v_saldo, v_capacidad, v_estacion, v_estado
      FROM tanque_estacion WHERE id_tanque=p_id_tanque FOR UPDATE;

    SELECT COUNT(*) INTO v_permisos
      FROM asignacion_estacion a JOIN usuario_sistema u ON u.id_usuario=a.id_usuario
      JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario JOIN rol r ON r.id_rol=ur.id_rol
      JOIN estacion_servicio e ON e.id_estacion=a.id_estacion
     WHERE a.id_estacion=v_estacion AND a.id_usuario=p_id_usuario
       AND a.fecha_inicio<=v_hoy AND (a.fecha_fin IS NULL OR a.fecha_fin>v_hoy)
       AND u.estado='ACTIVO' AND r.nombre='ADMIN_ESTACION' AND e.estado='ACTIVA';
    IF v_permisos=0 THEN
        RAISE_APPLICATION_ERROR(-20604, 'Se requiere administración vigente de una estación activa');
    END IF;
    IF v_estado<>'ACTIVO' THEN
        RAISE_APPLICATION_ERROR(-20608, 'El tanque no está activo');
    END IF;

    SELECT id_combustible, proveedor INTO v_comb_lote, v_proveedor
      FROM lote_combustible WHERE id_lote=p_id_lote;
    IF v_comb_tanque<>v_comb_lote OR TRIM(v_proveedor) IS NULL THEN
        RAISE_APPLICATION_ERROR(-20602, 'El lote debe tener proveedor y corresponder al combustible del tanque');
    END IF;
    IF v_saldo+p_litros>v_capacidad THEN
        RAISE_APPLICATION_ERROR(-20603, 'La recepción excede la capacidad del tanque');
    END IF;

    INSERT INTO recepcion_combustible
        (id_lote,id_tanque,id_usuario,litros_recibidos,numero_documento)
    VALUES (p_id_lote,p_id_tanque,p_id_usuario,p_litros,TRIM(p_num_documento))
    RETURNING id_recepcion INTO v_id_recepcion;
    UPDATE tanque_estacion SET saldo_estimado_l=v_saldo+p_litros WHERE id_tanque=p_id_tanque;
    INSERT INTO movimiento_inventario(id_tanque,id_recepcion,tipo,litros)
    VALUES (p_id_tanque,v_id_recepcion,'ENTRADA',p_litros);
EXCEPTION
    WHEN DUP_VAL_ON_INDEX THEN
        ROLLBACK TO m2_recepcion;
        RAISE_APPLICATION_ERROR(-20605, 'El documento de recepción ya existe');
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO m2_recepcion;
        RAISE_APPLICATION_ERROR(-20606, 'Lote o tanque inexistente');
    WHEN OTHERS THEN
        ROLLBACK TO m2_recepcion;
        RAISE;
END prc_m2_registrar_recepcion;
/
SHOW ERRORS PROCEDURE prc_m2_registrar_recepcion

DECLARE
    v_errores NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_errores FROM user_errors
     WHERE name='PRC_M2_REGISTRAR_RECEPCION' AND type='PROCEDURE' AND attribute='ERROR';
    IF v_errores>0 THEN
        RAISE_APPLICATION_ERROR(-20816, 'Procedimiento de recepción inválido');
    END IF;
END;
/

GRANT EXECUTE ON prc_m2_registrar_recepcion TO CARBURANTES_API;
GRANT SELECT ON lote_combustible TO CARBURANTES_API;
GRANT SELECT ON recepcion_combustible TO CARBURANTES_API;
GRANT SELECT ON medicion_inventario TO CARBURANTES_API;
GRANT INSERT ON medicion_inventario TO CARBURANTES_API;
GRANT SELECT ON historial_alerta TO CARBURANTES_API;
GRANT INSERT ON historial_alerta TO CARBURANTES_API;
GRANT INSERT ON alerta TO CARBURANTES_API;
GRANT UPDATE (estado, fecha_resolucion) ON alerta TO CARBURANTES_API;
GRANT INSERT ON reclamo TO CARBURANTES_API;
GRANT UPDATE (estado, fecha_cierre, respuesta) ON reclamo TO CARBURANTES_API;

INSERT INTO web_schema_version(version_num) VALUES (6);
COMMIT;
