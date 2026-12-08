DECLARE
    v_count NUMBER;
    v_persona NUMBER;
    v_vehiculo NUMBER;
    v_estacion NUMBER;
    v_operador NUMBER;
    v_tanque NUMBER;
    v_saldo NUMBER;
    v_alerta NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_count FROM alerta WHERE tipo='DEMO_SIGES_DIFERENCIA';
    IF v_count=0 THEN
        SELECT id_persona INTO v_persona FROM persona WHERE ci='DEMO-SIG-0008';
        SELECT id_vehiculo INTO v_vehiculo FROM vehiculo WHERE placa='DS-0008';
        SELECT id_estacion INTO v_estacion FROM estacion_servicio WHERE codigo='DEMO-SIG-01';
        SELECT id_usuario INTO v_operador FROM usuario_sistema WHERE usuario='hist_siges_01';
        SELECT id_tanque,saldo_estimado_l INTO v_tanque,v_saldo FROM tanque_estacion
         WHERE id_estacion=v_estacion AND codigo='T1';
        INSERT INTO medicion_inventario(id_tanque,id_usuario,saldo_fisico_l,observaciones)
        VALUES(v_tanque,v_operador,v_saldo-700,'Escenario sintético');
        INSERT INTO alerta(id_persona,id_vehiculo,id_estacion,tipo,severidad,descripcion)
        VALUES(v_persona,v_vehiculo,v_estacion,'DEMO_SIGES_DIFERENCIA','MEDIA','Medición académica con diferencia de 700 L')
        RETURNING id_alerta INTO v_alerta;
        INSERT INTO historial_alerta(id_alerta,estado_nuevo,observacion)
        VALUES(v_alerta,'PENDIENTE','Escenario sintético');
        INSERT INTO bloqueo(id_persona,id_vehiculo,id_alerta,tipo,motivo)
        VALUES(v_persona,v_vehiculo,v_alerta,'ADMINISTRATIVO','Bloqueo académico para demostración');
        SELECT id_persona INTO v_persona FROM persona WHERE ci='DEMO-SIG-0001';
        INSERT INTO reclamo(id_persona,id_estacion,tipo,descripcion)
        VALUES(v_persona,v_estacion,'ATENCION','Reclamo de ejemplo para la demostración.');
    END IF;
END;
/
