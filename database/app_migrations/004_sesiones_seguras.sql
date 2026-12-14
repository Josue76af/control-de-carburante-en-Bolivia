-- Ejecutar como CARBURANTES en FREEPDB1. Respaldar antes de cambios DDL.
WHENEVER SQLERROR EXIT SQL.SQLCODE ROLLBACK
SET DEFINE OFF

-- Detenerse si hay asignaciones heredadas que requieren una decisión explícita.
DECLARE
    v_conflictos NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_conflictos FROM (
        SELECT id_usuario FROM usuario_rol GROUP BY id_usuario HAVING COUNT(*) > 1
    );
    IF v_conflictos > 0 THEN
        RAISE_APPLICATION_ERROR(-20804, 'Revisar cuentas heredadas con más de un rol');
    END IF;
END;
/

ALTER TABLE usuario_rol ADD CONSTRAINT ux_usuario_rol_unico UNIQUE (id_usuario);

ALTER TABLE usuario_sistema ADD (correo VARCHAR2(254 CHAR));
ALTER TABLE persona ADD (correo VARCHAR2(254 CHAR));

CREATE TABLE web_sesion (
    token_hash CHAR(64) PRIMARY KEY,
    id_usuario NUMBER(12) NOT NULL REFERENCES usuario_sistema(id_usuario),
    creada_en TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    vence_en TIMESTAMP WITH TIME ZONE NOT NULL,
    revocada_en TIMESTAMP WITH TIME ZONE
);
CREATE INDEX ix_web_sesion_usuario ON web_sesion(id_usuario);
CREATE INDEX ix_web_sesion_vence ON web_sesion(vence_en);

CREATE TABLE web_intento_acceso (
    clave CHAR(64) PRIMARY KEY,
    intentos NUMBER(4) DEFAULT 0 NOT NULL CHECK (intentos >= 0),
    vence_en TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL
);
CREATE INDEX ix_web_intento_vence ON web_intento_acceso(vence_en);

CREATE TABLE web_recuperacion (
    token_hash CHAR(64) PRIMARY KEY,
    id_usuario NUMBER(12) NOT NULL UNIQUE REFERENCES usuario_sistema(id_usuario),
    vence_en TIMESTAMP WITH TIME ZONE NOT NULL
);

ALTER TABLE auditoria_funcional ADD (
    rol_aplicacion VARCHAR2(30 CHAR),
    ip_origen VARCHAR2(64 CHAR),
    motivo_evento VARCHAR2(100 CHAR)
);

GRANT SELECT, INSERT, UPDATE ON web_sesion TO CARBURANTES_API;
GRANT SELECT, INSERT, UPDATE, DELETE ON web_intento_acceso TO CARBURANTES_API;
GRANT SELECT, INSERT, DELETE ON web_recuperacion TO CARBURANTES_API;
GRANT UPDATE (hash_credencial) ON usuario_sistema TO CARBURANTES_API;
GRANT SELECT ON bloqueo TO CARBURANTES_API;
GRANT SELECT ON habilitacion_vehiculo TO CARBURANTES_API;
GRANT SELECT ON reclamo TO CARBURANTES_API;

INSERT INTO web_schema_version(version_num) VALUES (4);
COMMIT;
