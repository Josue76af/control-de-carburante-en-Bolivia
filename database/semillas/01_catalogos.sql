MERGE INTO rol r USING (
    SELECT 'OPERADOR' nombre,'Operador de surtidor' descripcion FROM dual
    UNION ALL SELECT 'ADMIN_CENTRAL','Administrador central' FROM dual
    UNION ALL SELECT 'AUDITOR','Auditor funcional' FROM dual
) s ON (r.nombre=s.nombre)
WHEN NOT MATCHED THEN INSERT(nombre,descripcion) VALUES(s.nombre,s.descripcion);

MERGE INTO tipo_combustible t USING (
    SELECT 'GASOLINA' codigo,'Gasolina' nombre FROM dual
    UNION ALL SELECT 'DIESEL','Diésel' FROM dual
) s ON(t.codigo=s.codigo)
WHEN NOT MATCHED THEN INSERT (codigo,nombre) VALUES(s.codigo,s.nombre);

DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_count FROM politica_subvencion WHERE vigencia_desde=DATE '2024-01-01'
        AND litros_semanales=30 AND max_vehiculos=2 AND vigencia_hasta IS NULL;
    IF v_count=0 THEN
        SELECT COUNT(*) INTO v_count FROM politica_subvencion;
        IF v_count>0 THEN
            RAISE_APPLICATION_ERROR(-20835,'La semilla necesita un catálogo de políticas vacío o el catálogo sintético');
        END IF;
        INSERT INTO politica_subvencion(vigencia_desde,litros_semanales,max_vehiculos,motivo)
        VALUES(DATE '2024-01-01',30,2,'Política académica sintética SIGES');
    END IF;
    SELECT COUNT(*) INTO v_count FROM precio_combustible WHERE vigencia_desde<>DATE '2024-01-01';
    IF v_count>0 THEN
        RAISE_APPLICATION_ERROR(-20836,'La semilla necesita un catálogo de precios vacío o el catálogo sintético');
    END IF;
END;
/

MERGE INTO precio_combustible p USING (
    SELECT c.id_combustible,t.tarifa,
           CASE c.codigo WHEN 'GASOLINA' THEN t.gasolina ELSE t.diesel END AS monto
      FROM tipo_combustible c CROSS JOIN (
        SELECT 'SUBVENCIONADO' tarifa,3.70 gasolina,3.50 diesel FROM dual
        UNION ALL SELECT 'INTERNACIONAL',8.00,8.50 FROM dual
      ) t WHERE c.codigo IN ('GASOLINA','DIESEL')
) s ON(p.id_combustible=s.id_combustible AND p.tarifa=s.tarifa AND p.vigencia_desde=DATE '2024-01-01')
WHEN NOT MATCHED THEN INSERT (id_combustible,tarifa,precio_litro,vigencia_desde)
VALUES (s.id_combustible,s.tarifa,s.monto,DATE '2024-01-01');
