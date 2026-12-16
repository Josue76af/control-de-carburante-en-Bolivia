-- Ejecutar como CARBURANTES con NLS_LANG=AMERICAN_AMERICA.AL32UTF8
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET DEFINE OFF
SET SQLBLANKLINES ON
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM web_schema_version WHERE version_num=12;
    IF USER<>'CARBURANTES' OR n<>1 THEN
        RAISE_APPLICATION_ERROR(-20900,'Se requiere CARBURANTES y la migracion 012');
    END IF;
END;
/
CREATE OR REPLACE PROCEDURE prc_siges_gestion (
    p_token IN VARCHAR2, p_accion IN VARCHAR2, p_id IN NUMBER,
    p_nombre IN VARCHAR2, p_apellidos IN VARCHAR2, p_telefono IN VARCHAR2,
    p_correo IN VARCHAR2, p_ci IN VARCHAR2, p_usuario IN VARCHAR2,
    p_rol IN VARCHAR2, p_estacion IN NUMBER, p_hash IN VARCHAR2,
    p_estado IN VARCHAR2, p_ip IN VARCHAR2, p_resultado OUT NUMBER
) AUTHID DEFINER AS
    actor_id NUMBER;
    persona_id NUMBER;
    rol_id NUMBER;
    n NUMBER;
    objeto_destino VARCHAR2(30);
    anterior VARCHAR2(15);
    rol_actual VARCHAR2(60);
    hoy DATE := TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'America/La_Paz' AS DATE));
    PROCEDURE revocar(cuenta NUMBER) IS
        bloqueada NUMBER;
    BEGIN
        SELECT id_usuario INTO bloqueada FROM usuario_sistema WHERE id_usuario=cuenta FOR UPDATE;
        UPDATE web_sesion SET revocada_en=SYSTIMESTAMP WHERE id_usuario=cuenta AND revocada_en IS NULL;
        DELETE FROM web_recuperacion WHERE id_usuario=cuenta;
    END;
BEGIN
    -- Serializar cambios administrativos antes de validar la sesion y contar administradores.
    SELECT version_num INTO n FROM web_schema_version WHERE version_num=12 FOR UPDATE;
    BEGIN
        SELECT u.id_usuario INTO actor_id FROM web_sesion s
        JOIN usuario_sistema u ON s.id_usuario=u.id_usuario
        JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario JOIN rol r ON r.id_rol=ur.id_rol
        WHERE s.token_hash=p_token AND s.revocada_en IS NULL AND s.vence_en>SYSTIMESTAMP
          AND u.estado='ACTIVO' AND r.nombre='ADMIN_CENTRAL';
    EXCEPTION WHEN NO_DATA_FOUND THEN RAISE_APPLICATION_ERROR(-20901,'Sesion no autorizada');
    END;
    p_resultado := p_id;
    IF p_accion IN ('CREAR_CUENTA','CLAVE') AND (p_hash IS NULL OR p_hash NOT LIKE '$argon2id$%') THEN
        RAISE_APPLICATION_ERROR(-20902,'Credencial invalida');
    END IF;
    IF p_accion IN ('ALTA_PERSONA','EDITAR_PERSONA') THEN
        objeto_destino := 'PERSONA';
        IF p_accion='ALTA_PERSONA' THEN
            IF p_ci IS NULL OR NOT REGEXP_LIKE(p_ci,'^[0-9]{8}$') THEN
                RAISE_APPLICATION_ERROR(-20902,'CI invalido');
            END IF;
            SELECT COUNT(*) INTO n FROM usuario_sistema WHERE usuario=p_ci;
            IF n>0 THEN RAISE_APPLICATION_ERROR(-20903,'CI en uso'); END IF;
            INSERT INTO persona(ci,nombres,apellidos,telefono,correo)
                VALUES(p_ci,p_nombre,p_apellidos,p_telefono,p_correo) RETURNING id_persona INTO p_resultado;
        ELSE
            UPDATE persona SET nombres=p_nombre,apellidos=p_apellidos,telefono=p_telefono,correo=p_correo
                WHERE id_persona=p_id;
            IF SQL%ROWCOUNT=0 THEN RAISE NO_DATA_FOUND; END IF;
            FOR cuenta IN (SELECT id_usuario FROM web_usuario_persona WHERE id_persona=p_id) LOOP
                DELETE FROM web_recuperacion WHERE id_usuario=cuenta.id_usuario;
            END LOOP;
        END IF;
    ELSIF p_accion='ESTADO_PERSONA' THEN
        objeto_destino := 'PERSONA';
        SELECT estado INTO anterior FROM persona WHERE id_persona=p_id FOR UPDATE;
        UPDATE persona SET estado=p_estado WHERE id_persona=p_id;
        IF p_estado<>'ACTIVO' THEN
            FOR cuenta IN (SELECT id_usuario FROM web_usuario_persona WHERE id_persona=p_id) LOOP
                revocar(cuenta.id_usuario);
            END LOOP;
        END IF;
    ELSIF p_accion='CREAR_CUENTA' THEN
        objeto_destino := 'USUARIO_SISTEMA';
        IF p_rol IS NULL OR p_rol NOT IN ('ADMIN_CENTRAL','PROPIETARIO','ADMIN_ESTACION','OPERADOR','SUPERVISOR','AUDITOR')
           OR p_usuario IS NULL OR NOT REGEXP_LIKE(p_usuario,'^[a-z][a-z0-9_.-]{2,59}$','c') THEN
            RAISE_APPLICATION_ERROR(-20902,'Usuario o rol invalido');
        END IF;
        SELECT COUNT(*) INTO n FROM usuario_sistema WHERE LOWER(usuario)=p_usuario;
        IF n>0 THEN RAISE_APPLICATION_ERROR(-20904,'Usuario duplicado'); END IF;
        SELECT id_rol INTO rol_id FROM rol WHERE nombre=p_rol;
        IF p_rol='PROPIETARIO' THEN
            SELECT id_persona INTO persona_id FROM persona WHERE ci=p_ci AND estado='ACTIVO' FOR UPDATE;
            SELECT COUNT(*) INTO n FROM web_usuario_persona WHERE id_persona=persona_id;
            IF n>0 THEN RAISE_APPLICATION_ERROR(-20905,'Persona vinculada'); END IF;
        ELSIF p_ci IS NOT NULL THEN RAISE_APPLICATION_ERROR(-20902,'Vinculo invalido');
        END IF;
        IF p_rol IN ('ADMIN_CENTRAL','PROPIETARIO') THEN
            IF p_estacion IS NOT NULL THEN RAISE_APPLICATION_ERROR(-20902,'Estacion no aplicable'); END IF;
        ELSE
            SELECT id_estacion INTO n FROM estacion_servicio WHERE id_estacion=p_estacion AND estado='ACTIVA' FOR UPDATE;
        END IF;
        INSERT INTO usuario_sistema(usuario,nombre_completo,correo,hash_credencial)
            VALUES(p_usuario,p_nombre,p_correo,p_hash) RETURNING id_usuario INTO p_resultado;
        INSERT INTO usuario_rol(id_usuario,id_rol) VALUES(p_resultado,rol_id);
        IF persona_id IS NOT NULL THEN
            INSERT INTO web_usuario_persona(id_usuario,id_persona) VALUES(p_resultado,persona_id);
        ELSIF p_estacion IS NOT NULL THEN
            INSERT INTO asignacion_estacion(id_usuario,id_estacion,fecha_inicio) VALUES(p_resultado,p_estacion,hoy);
        END IF;
    ELSIF p_accion IN ('EDITAR_CUENTA','ESTADO_CUENTA','CLAVE') THEN
        objeto_destino := 'USUARIO_SISTEMA';
        SELECT u.estado,r.nombre INTO anterior,rol_actual FROM usuario_sistema u
          JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario JOIN rol r ON r.id_rol=ur.id_rol
          WHERE u.id_usuario=p_id AND u.hash_credencial LIKE '$argon2%' FOR UPDATE OF u.estado;
        IF p_accion='EDITAR_CUENTA' THEN
            UPDATE usuario_sistema SET nombre_completo=p_nombre,correo=p_correo WHERE id_usuario=p_id;
            DELETE FROM web_recuperacion WHERE id_usuario=p_id;
        ELSIF p_accion='CLAVE' THEN
            UPDATE usuario_sistema SET hash_credencial=p_hash WHERE id_usuario=p_id;
            revocar(p_id);
        ELSE
            IF rol_actual='ADMIN_CENTRAL' AND anterior='ACTIVO' AND p_estado<>'ACTIVO' THEN
                SELECT COUNT(*) INTO n FROM usuario_sistema u JOIN usuario_rol ur ON ur.id_usuario=u.id_usuario
                  JOIN rol r ON r.id_rol=ur.id_rol WHERE r.nombre='ADMIN_CENTRAL' AND u.estado='ACTIVO'
                  AND u.hash_credencial LIKE '$argon2%' AND u.id_usuario<>p_id;
                IF n=0 THEN RAISE_APPLICATION_ERROR(-20906,'Ultimo administrador'); END IF;
            END IF;
            UPDATE usuario_sistema SET estado=p_estado WHERE id_usuario=p_id;
            IF p_estado<>'ACTIVO' THEN revocar(p_id); END IF;
        END IF;
    ELSE RAISE_APPLICATION_ERROR(-20902,'Accion invalida');
    END IF;
    INSERT INTO auditoria_funcional(id_usuario,usuario_bd,accion,objeto,id_registro,rol_aplicacion,
        ip_origen,motivo_evento,valor_antes,valor_despues)
    VALUES(actor_id,SYS_CONTEXT('USERENV','SESSION_USER'),
        CASE WHEN p_accion IN ('ALTA_PERSONA','CREAR_CUENTA') THEN 'INSERT' ELSE 'UPDATE' END,
        objeto_destino,TO_CHAR(p_resultado),'ADMIN_CENTRAL',p_ip,p_accion,
        JSON_OBJECT('estado' VALUE anterior),
        JSON_OBJECT('estado' VALUE p_estado,'rol' VALUE p_rol,'estacion' VALUE p_estacion,'persona' VALUE persona_id));
EXCEPTION
    WHEN NO_DATA_FOUND THEN RAISE_APPLICATION_ERROR(-20907,'Registro no disponible');
    WHEN DUP_VAL_ON_INDEX THEN
        IF p_accion='ALTA_PERSONA' THEN RAISE_APPLICATION_ERROR(-20903,'CI duplicado'); END IF;
        RAISE_APPLICATION_ERROR(-20904,'Usuario duplicado');
END;
/
SHOW ERRORS PROCEDURE prc_siges_gestion
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM user_objects WHERE object_name='PRC_SIGES_GESTION'
      AND object_type='PROCEDURE' AND status='VALID';
    IF n<>1 THEN RAISE_APPLICATION_ERROR(-20908,'Revise USER_ERRORS'); END IF;
END;
/
GRANT EXECUTE ON prc_siges_gestion TO CARBURANTES_API;
MERGE INTO web_schema_version v USING (SELECT 13 num FROM dual) s ON (v.version_num=s.num)
WHEN NOT MATCHED THEN INSERT(version_num) VALUES(s.num);
COMMIT;
