-- Aceptación de la semilla nacional en la copia aislada, con datos históricos de V1 o V2.
WHENEVER SQLERROR EXIT FAILURE ROLLBACK
SET SQLBLANKLINES ON
SET SERVEROUTPUT ON
DECLARE
  n NUMBER;
BEGIN
  SELECT COUNT(*) INTO n FROM persona WHERE semilla_num BETWEEN 1 AND 1000 AND ci=TO_CHAR(semilla_num,'FM00000000');
  IF n<>1000 THEN RAISE_APPLICATION_ERROR(-20897,'CI o cantidad de propietarios incorrectos'); END IF;
  SELECT COUNT(*) INTO n FROM vehiculo v JOIN persona p ON p.id_persona=v.id_persona
  WHERE v.semilla_num BETWEEN 1 AND 1500 AND v.placa=TO_CHAR(v.semilla_num,'FM0000')||'BOL'
    AND v.rfid=LPAD(TO_CHAR(v.semilla_num,'FMXXXX'),8,'0')
    AND p.semilla_num=CASE WHEN v.semilla_num=1500 THEN 1 ELSE MOD(v.semilla_num-1,1000)+1 END;
  IF n<>1500 THEN RAISE_APPLICATION_ERROR(-20897,'Cambió la relación propietario, vehículo o RFID'); END IF;
  SELECT COUNT(*) INTO n FROM solicitud_carga s JOIN persona p ON p.id_persona=s.id_persona
   JOIN vehiculo v ON v.id_vehiculo=s.id_vehiculo AND v.id_persona=p.id_persona
   JOIN estacion_servicio e ON e.id_estacion=s.id_estacion
   JOIN carga_combustible c ON c.id_solicitud=s.id_solicitud
   JOIN movimiento_inventario m ON m.id_carga=c.id_carga AND m.tipo='SALIDA' AND m.litros=c.litros_reales
  WHERE REGEXP_LIKE(s.codigo_operacion,'^SIG-H-[0-9]{6}$') AND s.estado='COMPLETADA'
    AND p.semilla_num=MOD(TO_NUMBER(SUBSTR(s.codigo_operacion,7) DEFAULT NULL ON CONVERSION ERROR)-1,1000)+1
    AND e.semilla_num=MOD(TO_NUMBER(SUBSTR(s.codigo_operacion,7) DEFAULT NULL ON CONVERSION ERROR)-1,20)+1;
  IF n<>50000 THEN RAISE_APPLICATION_ERROR(-20897,'Correspondencia histórica incompleta'); END IF;
  SELECT COUNT(*) INTO n FROM user_objects WHERE status='INVALID';
  IF n<>0 THEN RAISE_APPLICATION_ERROR(-20897,'Hay objetos inválidos'); END IF;
  SELECT COUNT(*) INTO n FROM persona WHERE semilla_num IS NOT NULL AND REGEXP_LIKE(nombres||apellidos,'[�Ã]');
  IF n<>0 THEN RAISE_APPLICATION_ERROR(-20897,'Revise los nombres con codificación dañada'); END IF;
  DBMS_OUTPUT.PUT_LINE('OK: 1.000 propietarios; 1.500 vínculos; 50.000 cargas y salidas; cero objetos inválidos.');
END;
/
