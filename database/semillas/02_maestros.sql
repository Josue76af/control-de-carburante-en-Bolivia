DECLARE
    TYPE strings IS TABLE OF VARCHAR2(80);
    TYPE numbers IS TABLE OF NUMBER;
    departamentos strings := strings('Cochabamba','La Paz','Santa Cruz','Chuquisaca','Oruro','Potosí','Tarija','Beni','Pando');
    municipios strings := strings('Cochabamba','La Paz','Santa Cruz de la Sierra','Sucre','Oruro','Potosí','Tarija','Trinidad','Cobija');
    latitudes numbers := numbers(-17.39,-16.50,-17.78,-19.04,-17.96,-19.58,-21.53,-14.83,-11.03);
    longitudes numbers := numbers(-66.15,-68.15,-63.18,-65.26,-67.11,-65.75,-64.73,-64.90,-68.77);
    nombres strings := strings('Micaela','Joaquín','Alicia','Simón','Elena','Mateo','Camila','David','Rebeca','Rafael','Julia');
    apellidos strings := strings('Quispe','Rojas','Mamani','Torrico','Vargas','Flores','Mendoza','Vedia','Siles','Aruquipa','Ticona','Paz','Cruz');
    marcas strings := strings('Toyota','Nissan','Suzuki','Hyundai','Kia','Renault');
    modelos strings := strings('Corolla','Versa','Baleno','Accent','Rio','Logan');
    v_exists NUMBER;
    v_persona NUMBER;
    v_vehiculo NUMBER;
    v_estacion NUMBER;
    v_surtidor NUMBER;
    v_tanque NUMBER;
    v_lote NUMBER;
    v_recepcion NUMBER;
    v_operador NUMBER;
    v_rol NUMBER;
    v_pos NUMBER;
    v_cod VARCHAR2(60);
    v_comb VARCHAR2(20);
    v_fuel NUMBER;
    v_marca VARCHAR2(60);
    v_modelo VARCHAR2(60);
    v_nombre VARCHAR2(80);
    v_apellido VARCHAR2(80);
    v_departamento VARCHAR2(80);
    v_municipio VARCHAR2(80);
    v_latitud NUMBER;
    v_longitud NUMBER;
    v_owner NUMBER;
BEGIN
    SELECT id_rol INTO v_rol FROM rol WHERE nombre='OPERADOR';
    FOR i IN 1..20 LOOP
        v_cod := 'DEMO-SIG-'||LPAD(i,2,'0');
        SELECT COUNT(*) INTO v_exists FROM estacion_servicio WHERE codigo=v_cod;
        IF v_exists=0 THEN
            v_pos := MOD(i-1,9)+1;
            v_departamento := departamentos(v_pos);
            v_municipio := municipios(v_pos);
            v_latitud := latitudes(v_pos)+TRUNC((i-1)/9)*0.017;
            v_longitud := longitudes(v_pos)+TRUNC((i-1)/9)*0.011;
            INSERT INTO estacion_servicio(semilla_num,codigo,nombre,departamento,municipio,latitud,longitud)
            VALUES(i,v_cod,'Estación '||v_municipio||' '||LPAD(i,2,'0'),v_departamento,v_municipio,v_latitud,v_longitud)
            RETURNING id_estacion INTO v_estacion;
            INSERT INTO usuario_sistema(usuario,nombre_completo,hash_credencial,estado,fecha_registro)
            VALUES('hist_siges_'||LPAD(i,2,'0'),'Operador histórico sintético '||i,'SIN_ACCESO','INACTIVO',
                   TIMESTAMP '2025-01-04 08:00:00') RETURNING id_usuario INTO v_operador;
            INSERT INTO usuario_rol(id_usuario,id_rol) VALUES(v_operador,v_rol);
            INSERT INTO asignacion_estacion(id_usuario,id_estacion,fecha_inicio,fecha_fin)
            VALUES(v_operador,v_estacion,DATE '2025-01-04',DATE '2025-07-31');
            INSERT INTO surtidor(id_estacion,codigo) VALUES(v_estacion,'S1') RETURNING id_surtidor INTO v_surtidor;
            FOR f IN 1..2 LOOP
                v_comb := CASE WHEN f=1 THEN 'GASOLINA' ELSE 'DIESEL' END;
                SELECT id_combustible INTO v_fuel FROM tipo_combustible WHERE codigo=v_comb;
                INSERT INTO tanque_estacion(id_estacion,id_combustible,codigo,capacidad_max_l,saldo_estimado_l)
                VALUES(v_estacion,v_fuel,'T'||f,80000,70000) RETURNING id_tanque INTO v_tanque;
                INSERT INTO manguera(id_surtidor,id_tanque,codigo) VALUES(v_surtidor,v_tanque,'M'||f);
                INSERT INTO lote_combustible(id_combustible,codigo_lote,proveedor,fecha_lote)
                VALUES(v_fuel,v_cod||'-L'||f,'Suministros Ficticios del Valle',DATE '2025-01-04') RETURNING id_lote INTO v_lote;
                INSERT INTO recepcion_combustible(id_lote,id_tanque,id_usuario,litros_recibidos,numero_documento,fecha_hora)
                VALUES(v_lote,v_tanque,v_operador,70000,v_cod||'-DOC'||f,TIMESTAMP '2025-01-05 08:00:00')
                RETURNING id_recepcion INTO v_recepcion;
                INSERT INTO movimiento_inventario(id_tanque,id_recepcion,tipo,litros,fecha_hora)
                VALUES(v_tanque,v_recepcion,'ENTRADA',70000,TIMESTAMP '2025-01-05 08:00:00');
            END LOOP;
        END IF;
    END LOOP;

    FOR i IN 1..1000 LOOP
        v_cod := TO_CHAR(i,'FM00000000');
        v_nombre := nombres(MOD(i-1,nombres.COUNT)+1);
        v_apellido := apellidos(MOD(TRUNC((i-1)/nombres.COUNT),apellidos.COUNT)+1)||' '||
                      apellidos(MOD(i*3,apellidos.COUNT)+1);
        MERGE INTO persona p USING(SELECT v_cod ci FROM dual) s ON(p.ci=s.ci)
        WHEN NOT MATCHED THEN INSERT(semilla_num,ci,nombres,apellidos,telefono,fecha_registro)
        VALUES(i,s.ci,v_nombre,v_apellido,TO_CHAR(70000000+i),TIMESTAMP '2025-01-03 08:00:00');
    END LOOP;

    FOR i IN 1..1500 LOOP
        v_cod := TO_CHAR(i,'FM0000')||'BOL';
        SELECT COUNT(*) INTO v_exists FROM vehiculo WHERE placa=v_cod;
        IF v_exists=0 THEN
            v_owner := CASE WHEN i=1500 THEN 1 ELSE MOD(i-1,1000)+1 END;
            SELECT id_persona INTO v_persona FROM persona WHERE ci=TO_CHAR(v_owner,'FM00000000');
            SELECT id_combustible INTO v_fuel FROM tipo_combustible WHERE codigo=CASE WHEN MOD(i,2)=1 THEN 'GASOLINA' ELSE 'DIESEL' END;
            v_marca := marcas(MOD(i-1,marcas.COUNT)+1);
            v_modelo := modelos(MOD(i-1,modelos.COUNT)+1);
            INSERT INTO vehiculo(semilla_num,id_persona,id_combustible,placa,rfid,numero_ruat,tipo_vehiculo,marca,modelo,
                                 anio_fabricacion,capacidad_tanque_l,cilindrada_cc,fecha_registro)
            VALUES(i,v_persona,v_fuel,v_cod,LPAD(TO_CHAR(i,'FMXXXX'),8,'0'),'DEMO-RUAT-'||LPAD(i,4,'0'),'AUTO',
                   v_marca,v_modelo,2007+MOD(i,17),42+MOD(i,20),CASE v_modelo WHEN 'Corolla' THEN 1800 WHEN 'Baleno' THEN 1400 WHEN 'Rio' THEN 1400 ELSE 1600 END,TIMESTAMP '2025-01-03 10:00:00')
            RETURNING id_vehiculo INTO v_vehiculo;
            IF i<>1500 THEN
                INSERT INTO habilitacion_vehiculo(id_persona,id_vehiculo,habilitado_desde,motivo)
                VALUES(v_persona,v_vehiculo,TIMESTAMP '2025-01-04 00:00:00','Escenario académico reproducible');
            END IF;
        END IF;
    END LOOP;
END;
/
