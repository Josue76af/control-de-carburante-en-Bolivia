-- El historial de movimientos es inmutable. Correcciones futuras deben
-- registrarse como nuevos movimientos de ajuste en un modulo posterior.
CREATE OR REPLACE TRIGGER TRG_M3_MOV_INMUTABLE
BEFORE UPDATE OR DELETE ON MOVIMIENTO_INVENTARIO
FOR EACH ROW
BEGIN
    RAISE_APPLICATION_ERROR(-20750,'Movimiento de inventario inmutable: no editar ni borrar');
END;
/
SHOW ERRORS TRIGGER TRG_M3_MOV_INMUTABLE;
