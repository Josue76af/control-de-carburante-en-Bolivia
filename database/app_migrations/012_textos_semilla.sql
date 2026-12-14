WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET SQLBLANKLINES ON
SET DEFINE OFF
DECLARE
    n NUMBER;
BEGIN
    SELECT COUNT(*) INTO n FROM web_schema_version WHERE version_num=11;
    IF USER<>'CARBURANTES' OR n<>1 THEN
        RAISE_APPLICATION_ERROR(-20898,'Se requiere CARBURANTES con la migracion 011');
    END IF;

    UPDATE alerta SET descripcion=TO_CHAR(UNISTR('Medici\00F3n acad\00E9mica con diferencia de 700 L'))
     WHERE tipo='DEMO_SIGES_DIFERENCIA'
       AND REGEXP_LIKE(descripcion,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(descripcion,UNISTR('^Medici(\00F3|\FFFD+|\00C3\00B3)n acad(\00E9|\FFFD+|\00C3\00A9)mica con diferencia de 700 L$'),'c');

    UPDATE medicion_inventario SET observaciones=TO_CHAR(UNISTR('Escenario sint\00E9tico'))
     WHERE id_usuario IN (SELECT id_usuario FROM usuario_sistema WHERE usuario='hist_siges_01')
       AND REGEXP_LIKE(observaciones,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(observaciones,UNISTR('^Escenario sint(\00E9|\FFFD+|\00C3\00A9)tico$'),'c');

    UPDATE historial_alerta SET observacion=TO_CHAR(UNISTR('Escenario sint\00E9tico'))
     WHERE id_alerta IN (SELECT id_alerta FROM alerta WHERE tipo='DEMO_SIGES_DIFERENCIA')
       AND REGEXP_LIKE(observacion,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(observacion,UNISTR('^Escenario sint(\00E9|\FFFD+|\00C3\00A9)tico$'),'c');

    UPDATE bloqueo SET motivo=TO_CHAR(UNISTR('Bloqueo acad\00E9mico para demostraci\00F3n'))
     WHERE id_alerta IN (SELECT id_alerta FROM alerta WHERE tipo='DEMO_SIGES_DIFERENCIA')
       AND REGEXP_LIKE(motivo,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(motivo,UNISTR('^Bloqueo acad(\00E9|\FFFD+|\00C3\00A9)mico para demostraci(\00F3|\FFFD+|\00C3\00B3)n$'),'c');

    UPDATE reclamo SET descripcion=TO_CHAR(UNISTR('Reclamo de ejemplo para la demostraci\00F3n.'))
     WHERE tipo='ATENCION' AND id_persona IN (SELECT id_persona FROM persona WHERE semilla_num=1)
       AND id_estacion IN (SELECT id_estacion FROM estacion_servicio WHERE semilla_num=1)
       AND REGEXP_LIKE(descripcion,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(descripcion,UNISTR('^Reclamo de ejemplo para la demostraci(\00F3|\FFFD+|\00C3\00B3)n[.]$'),'c');

    UPDATE politica_subvencion SET motivo=TO_CHAR(UNISTR('Pol\00EDtica acad\00E9mica sint\00E9tica SIGES'))
     WHERE vigencia_desde=DATE '2024-01-01'
       AND REGEXP_LIKE(motivo,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(motivo,UNISTR('^Pol(\00ED|\FFFD+|\00C3\00AD)tica acad(\00E9|\FFFD+|\00C3\00A9)mica sint(\00E9|\FFFD+|\00C3\00A9)tica SIGES$'),'c');

    UPDATE habilitacion_vehiculo SET motivo=TO_CHAR(UNISTR('Escenario acad\00E9mico reproducible'))
     WHERE habilitado_desde=TIMESTAMP '2025-01-04 00:00:00'
       AND id_vehiculo IN (SELECT id_vehiculo FROM vehiculo WHERE semilla_num IS NOT NULL)
       AND REGEXP_LIKE(motivo,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(motivo,UNISTR('^Escenario acad(\00E9|\FFFD+|\00C3\00A9)mico reproducible$'),'c');

    UPDATE persona SET nombres=TO_CHAR(UNISTR('Joaqu\00EDn'))
     WHERE MOD(semilla_num-1,11)=1
       AND REGEXP_LIKE(nombres,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(nombres,UNISTR('^Joaqu(\00ED|\FFFD+|\00C3\00AD)n$'),'c');

    UPDATE persona SET nombres=TO_CHAR(UNISTR('Sim\00F3n'))
     WHERE MOD(semilla_num-1,11)=3
       AND REGEXP_LIKE(nombres,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(nombres,UNISTR('^Sim(\00F3|\FFFD+|\00C3\00B3)n$'),'c');

    UPDATE estacion_servicio SET municipio=TO_CHAR(UNISTR('Potos\00ED'))
     WHERE MOD(semilla_num-1,9)=5
       AND REGEXP_LIKE(municipio,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(municipio,UNISTR('^Potos(\00ED|\FFFD+|\00C3\00AD)$'),'c');

    UPDATE estacion_servicio SET departamento=TO_CHAR(UNISTR('Potos\00ED'))
     WHERE MOD(semilla_num-1,9)=5
       AND REGEXP_LIKE(departamento,UNISTR('[\FFFD\00C3]'))
       AND REGEXP_LIKE(departamento,UNISTR('^Potos(\00ED|\FFFD+|\00C3\00AD)$'),'c');

    FOR i IN 1..20 LOOP
        UPDATE usuario_sistema SET nombre_completo=TO_CHAR(UNISTR('Operador hist\00F3rico sint\00E9tico '))||i
         WHERE usuario='hist_siges_'||LPAD(i,2,'0')
           AND REGEXP_LIKE(nombre_completo,UNISTR('[\FFFD\00C3]'))
           AND REGEXP_LIKE(nombre_completo,UNISTR('^Operador hist(\FFFD+|\00C3\00B3|\00F3)rico sint(\FFFD+|\00C3\00A9|\00E9)tico ')||i||'$','c');

        UPDATE estacion_servicio SET nombre=TO_CHAR(UNISTR('Estaci\00F3n '))||municipio||' '||LPAD(i,2,'0')
         WHERE semilla_num=i AND codigo='DEMO-SIG-'||LPAD(i,2,'0')
           AND REGEXP_LIKE(nombre,UNISTR('[\FFFD\00C3]'))
           AND REGEXP_LIKE(nombre,UNISTR('^Estaci(\FFFD+|\00C3\00B3|\00F3)n (Cochabamba|La Paz|Santa Cruz de la Sierra|Sucre|Oruro|Potos(\FFFD+|\00C3\00AD|\00ED)|Tarija|Trinidad|Cobija) ')||LPAD(i,2,'0')||'$','c')
           AND municipio IS NOT NULL;
    END LOOP;

    MERGE INTO web_schema_version v USING (SELECT 12 num FROM dual) s ON (v.version_num=s.num)
      WHEN NOT MATCHED THEN INSERT(version_num) VALUES(s.num);
END;
/
COMMIT;
