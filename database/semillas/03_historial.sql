-- La historia se genera en orden cronológico. Las semillas describen estados históricos
-- y no sirven como evidencia de ejecución de las validaciones del POS.
DECLARE
    v_codigo VARCHAR2(80);
    v_placa VARCHAR2(15);
    v_estacion_cod VARCHAR2(30);
    v_fecha TIMESTAMP;
    v_semana DATE;
    v_estacion NUMBER;
    v_persona NUMBER;
    v_vehiculo NUMBER;
    v_manguera NUMBER;
    v_tanque NUMBER;
    v_operador NUMBER;
    v_fuel NUMBER;
    v_politica NUMBER;
    v_precio_sub NUMBER;
    v_precio_int NUMBER;
    v_tarifa_sub NUMBER;
    v_tarifa_int NUMBER;
    v_cupo NUMBER;
    v_consumido NUMBER;
    v_litros NUMBER;
    v_sub NUMBER;
    v_int NUMBER;
    v_solicitud NUMBER;
    v_carga NUMBER;
    v_count NUMBER;
    v_round NUMBER;
    v_owner NUMBER;
BEGIN
    SELECT id_politica INTO v_politica FROM politica_subvencion WHERE vigencia_desde=DATE '2024-01-01';
    SELECT COUNT(*) INTO v_count FROM solicitud_carga WHERE codigo_operacion LIKE 'SIG-H-%';
    IF v_count NOT IN (0,50000) THEN
        RAISE_APPLICATION_ERROR(-20837,'Se encontró historia sintética parcial. Revise antes de volver a sembrar');
    END IF;
    IF v_count=0 THEN
        FOR i IN 1..50000 LOOP
            v_round := TRUNC((i-1)/1000);
            v_owner := MOD(i-1,1000)+1;
            v_codigo := 'SIG-H-'||LPAD(i,6,'0');
            v_placa := TO_CHAR(v_owner+CASE WHEN v_owner<500 AND MOD(v_round,2)=1 THEN 1000 ELSE 0 END,'FM0000')||'BOL';
            v_estacion_cod := 'DEMO-SIG-'||LPAD(MOD(i-1,20)+1,2,'0');
            v_fecha := TIMESTAMP '2025-01-06 00:00:00' + NUMTODSINTERVAL((i-1)*184/50000,'DAY');
            v_semana := TRUNC(CAST(v_fecha AS DATE),'IW');
            v_litros := CASE WHEN MOD(i,10)=0 THEN 22.50 ELSE 10+MOD(i,7) END;
            SELECT id_vehiculo,id_persona,id_combustible INTO v_vehiculo,v_persona,v_fuel
              FROM vehiculo WHERE placa=v_placa;
            SELECT e.id_estacion,t.id_tanque,m.id_manguera INTO v_estacion,v_tanque,v_manguera
              FROM estacion_servicio e JOIN tanque_estacion t ON t.id_estacion=e.id_estacion
              JOIN manguera m ON m.id_tanque=t.id_tanque
             WHERE e.codigo=v_estacion_cod AND t.id_combustible=v_fuel;
            SELECT id_usuario INTO v_operador FROM usuario_sistema WHERE usuario='hist_siges_'||LPAD(MOD(i-1,20)+1,2,'0');
            SELECT id_precio,precio_litro INTO v_precio_sub,v_tarifa_sub FROM precio_combustible
             WHERE id_combustible=v_fuel AND tarifa='SUBVENCIONADO' AND vigencia_desde=DATE '2024-01-01';
            SELECT id_precio,precio_litro INTO v_precio_int,v_tarifa_int FROM precio_combustible
             WHERE id_combustible=v_fuel AND tarifa='INTERNACIONAL' AND vigencia_desde=DATE '2024-01-01';
            BEGIN
                SELECT id_cupo,litros_consumidos INTO v_cupo,v_consumido FROM cupo_semanal
                 WHERE id_persona=v_persona AND fecha_inicio_semana=v_semana;
            EXCEPTION WHEN NO_DATA_FOUND THEN
                INSERT INTO cupo_semanal(id_persona,id_politica,fecha_inicio_semana,litros_asignados)
                VALUES(v_persona,v_politica,v_semana,30) RETURNING id_cupo INTO v_cupo;
                v_consumido := 0;
            END;
            v_sub := LEAST(v_litros,30-v_consumido);
            v_int := v_litros-v_sub;
            INSERT INTO solicitud_carga
                (codigo_operacion,id_persona,id_vehiculo,id_estacion,id_manguera,id_operador,litros_solicitados,estado,fecha_hora)
            VALUES(v_codigo,v_persona,v_vehiculo,v_estacion,v_manguera,v_operador,v_litros,'COMPLETADA',v_fecha)
            RETURNING id_solicitud INTO v_solicitud;
            INSERT INTO carga_combustible(id_solicitud,litros_reales,monto_total_bs,fecha_fin)
            VALUES(v_solicitud,v_litros,ROUND(v_sub*v_tarifa_sub,2)+ROUND(v_int*v_tarifa_int,2),v_fecha)
            RETURNING id_carga INTO v_carga;
            IF v_sub>0 THEN
                INSERT INTO detalle_carga(id_carga,id_precio,id_cupo,tarifa_aplicada,litros,precio_unitario_bs,subtotal_bs)
                VALUES(v_carga,v_precio_sub,v_cupo,'SUBVENCIONADO',v_sub,v_tarifa_sub,ROUND(v_sub*v_tarifa_sub,2));
                UPDATE cupo_semanal SET litros_consumidos=litros_consumidos+v_sub WHERE id_cupo=v_cupo;
            END IF;
            IF v_int>0 THEN
                INSERT INTO detalle_carga(id_carga,id_precio,tarifa_aplicada,litros,precio_unitario_bs,subtotal_bs)
                VALUES(v_carga,v_precio_int,'INTERNACIONAL',v_int,v_tarifa_int,ROUND(v_int*v_tarifa_int,2));
            END IF;
            UPDATE tanque_estacion SET saldo_estimado_l=saldo_estimado_l-v_litros WHERE id_tanque=v_tanque;
            INSERT INTO movimiento_inventario(id_tanque,id_carga,tipo,litros,fecha_hora)
            VALUES(v_tanque,v_carga,'SALIDA',v_litros,v_fecha);
            IF MOD(i,100)=1 THEN
                INSERT INTO auditoria_funcional(id_usuario,usuario_bd,accion,objeto,id_registro,fecha_hora,motivo_evento)
                VALUES(v_operador,USER,'INSERT','CARGA_COMBUSTIBLE',TO_CHAR(v_carga),v_fecha,'HISTORIA_SINTETICA');
            END IF;
        END LOOP;
    END IF;
END;
/
