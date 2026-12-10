-- Sprints 4 y 5: compras, cotizaciones, entregas, mediciones de desgaste, corte de caja y recordatorios.
-- Todo con IF NOT EXISTS: es seguro ejecutarlo varias veces (lo hace migrar.py).

CREATE TABLE IF NOT EXISTS compra (
    id_compra     SERIAL PRIMARY KEY,
    id_proveedor  INT          NOT NULL REFERENCES proveedor (id_proveedor),
    id_usuario    INT          NOT NULL REFERENCES usuario (id_usuario),
    fecha         TIMESTAMP    NOT NULL DEFAULT now(),
    referencia    VARCHAR(40),            -- folio de la factura o remisión del proveedor
    observaciones VARCHAR(300)
);
CREATE TABLE IF NOT EXISTS detalle_compra (
    id_detalle      SERIAL PRIMARY KEY,
    id_compra       INT           NOT NULL REFERENCES compra (id_compra) ON DELETE CASCADE,
    id_producto     INT           NOT NULL REFERENCES producto (id_producto),
    cantidad        INT           NOT NULL CHECK (cantidad > 0),
    costo_unitario  NUMERIC(12,2) NOT NULL CHECK (costo_unitario >= 0)
);

CREATE TABLE IF NOT EXISTS cotizacion (
    id_cotizacion  SERIAL PRIMARY KEY,
    id_cliente     INT         REFERENCES cliente (id_cliente),
    id_usuario     INT         NOT NULL REFERENCES usuario (id_usuario),
    fecha          TIMESTAMP   NOT NULL DEFAULT now(),
    vigencia_dias  SMALLINT    NOT NULL DEFAULT 15 CHECK (vigencia_dias BETWEEN 1 AND 90),
    estatus        VARCHAR(12) NOT NULL DEFAULT 'vigente' CHECK (estatus IN ('vigente', 'convertida', 'cancelada')),
    id_venta       INT         REFERENCES venta (id_venta),
    observaciones  VARCHAR(300)
);
CREATE TABLE IF NOT EXISTS detalle_cotizacion (
    id_detalle       SERIAL PRIMARY KEY,
    id_cotizacion    INT           NOT NULL REFERENCES cotizacion (id_cotizacion) ON DELETE CASCADE,
    id_producto      INT           REFERENCES producto (id_producto),
    id_servicio      INT           REFERENCES servicio (id_servicio),
    cantidad         INT           NOT NULL CHECK (cantidad > 0),
    precio_unitario  NUMERIC(12,2) NOT NULL CHECK (precio_unitario >= 0),
    CHECK ((id_producto IS NOT NULL) <> (id_servicio IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS entrega (
    id_entrega      SERIAL PRIMARY KEY,
    id_venta        INT          NOT NULL REFERENCES venta (id_venta),
    id_repartidor   INT          NOT NULL REFERENCES usuario (id_usuario),
    id_vehiculo     INT          REFERENCES vehiculo (id_vehiculo),   -- vehículo de reparto (para actualizar su kilometraje)
    destino         VARCHAR(150) NOT NULL,
    estatus         VARCHAR(12)  NOT NULL DEFAULT 'pendiente' CHECK (estatus IN ('pendiente', 'entregada', 'no_entregada')),
    fecha_asignacion TIMESTAMP   NOT NULL DEFAULT now(),
    fecha_entrega   TIMESTAMP,
    kilometraje     INT          CHECK (kilometraje >= 0),
    observaciones   VARCHAR(300)
);

CREATE TABLE IF NOT EXISTS medicion_desgaste (
    id_medicion    SERIAL PRIMARY KEY,
    id_vehiculo    INT           NOT NULL REFERENCES vehiculo (id_vehiculo),
    id_componente  INT           NOT NULL REFERENCES componente (id_componente),
    id_usuario     INT           NOT NULL REFERENCES usuario (id_usuario),
    fecha          TIMESTAMP     NOT NULL DEFAULT now(),
    valor          NUMERIC(8,2)  NOT NULL CHECK (valor >= 0),
    unidad         VARCHAR(10)   NOT NULL DEFAULT 'mm',
    nota           VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS corte_caja (
    id_corte          SERIAL PRIMARY KEY,
    fecha             DATE          NOT NULL,
    id_usuario        INT           NOT NULL REFERENCES usuario (id_usuario),
    creado            TIMESTAMP     NOT NULL DEFAULT now(),
    total_sistema     NUMERIC(12,2) NOT NULL CHECK (total_sistema >= 0),
    efectivo_sistema  NUMERIC(12,2) NOT NULL CHECK (efectivo_sistema >= 0),
    efectivo_contado  NUMERIC(12,2) NOT NULL CHECK (efectivo_contado >= 0),
    diferencia        NUMERIC(12,2) NOT NULL,
    observaciones     VARCHAR(300)
);

ALTER TABLE recordatorio ADD COLUMN IF NOT EXISTS creado TIMESTAMP NOT NULL DEFAULT now();
ALTER TABLE recordatorio ADD COLUMN IF NOT EXISTS redactado_con VARCHAR(10) NOT NULL DEFAULT 'plantilla'
    CHECK (redactado_con IN ('plantilla', 'ia'));
CREATE INDEX IF NOT EXISTS ix_recordatorio_seg ON recordatorio (id_seguimiento);
ALTER TABLE recordatorio ADD COLUMN IF NOT EXISTS detalle_envio VARCHAR(300);

-- Qué servicio renueva qué componente: al entregar una orden, el semáforo del vehículo se actualiza solo.
CREATE TABLE IF NOT EXISTS servicio_componente (
    id_servicio    INT NOT NULL REFERENCES servicio (id_servicio) ON DELETE CASCADE,
    id_componente  INT NOT NULL REFERENCES componente (id_componente) ON DELETE CASCADE,
    PRIMARY KEY (id_servicio, id_componente)
);
INSERT INTO servicio_componente (id_servicio, id_componente)
SELECT s.id_servicio, c.id_componente FROM servicio s JOIN componente c ON
      (c.nombre = 'Aceite de motor'   AND (s.nombre ILIKE 'Cambio de aceite%' OR s.nombre ILIKE 'Afinación general%'))
   OR (c.nombre = 'Balatas'           AND (s.nombre ILIKE 'Cambio de balatas%' OR s.nombre ILIKE 'Servicio de frenos completo%'))
   OR (c.nombre = 'Bujías'            AND (s.nombre ILIKE 'Cambio de bujías%' OR s.nombre ILIKE 'Afinación general%'))
   OR (c.nombre = 'Bandas'            AND s.nombre ILIKE 'Cambio de banda%')
   OR (c.nombre = 'Amortiguadores'    AND s.nombre ILIKE 'Cambio de amortiguadores%')
   OR (c.nombre = 'Neumáticos'        AND s.nombre ILIKE 'Cambio de llantas%')
ON CONFLICT DO NOTHING;

-- ---------------------------------------------------------------------
-- Stock estándar y notificaciones de existencias.
-- Todas las refacciones tienen el mismo stock mínimo: 3 piezas (no se captura por producto). Cuando la existencia
-- baja al mínimo (3 o menos) o llega a cero, la base de datos deja un aviso pendiente y la aplicación lo muestra en una
-- ventana emergente ("hay que comprar más de ..."); al recuperarse la existencia, el aviso se resuelve solo.
-- ---------------------------------------------------------------------
ALTER TABLE producto ALTER COLUMN stock_minimo SET DEFAULT 3;
UPDATE producto SET stock_minimo = 3 WHERE stock_minimo <> 3;

CREATE TABLE IF NOT EXISTS notificacion (
    id_notificacion SERIAL PRIMARY KEY,
    id_producto     INT          NOT NULL REFERENCES producto (id_producto) ON DELETE CASCADE,
    tipo            VARCHAR(10)  NOT NULL CHECK (tipo IN ('agotado', 'minimo')),
    mensaje         VARCHAR(250) NOT NULL,
    stock_actual    INT          NOT NULL,
    stock_minimo    INT          NOT NULL,
    creada          TIMESTAMP    NOT NULL DEFAULT now(),
    leida           BOOLEAN      NOT NULL DEFAULT FALSE,
    resuelta        BOOLEAN      NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS ix_notificacion_abiertas ON notificacion (resuelta, leida);

CREATE OR REPLACE FUNCTION fn_notificar_stock() RETURNS TRIGGER AS $$
DECLARE
    t VARCHAR(10);
BEGIN
    IF NEW.stock_actual = 0 THEN
        t := 'agotado';
    ELSIF NEW.stock_actual <= NEW.stock_minimo THEN
        t := 'minimo';
    ELSE
        UPDATE notificacion SET resuelta = TRUE WHERE id_producto = NEW.id_producto AND NOT resuelta;
        RETURN NEW;
    END IF;
    IF EXISTS (SELECT 1 FROM notificacion WHERE id_producto = NEW.id_producto AND tipo = t AND NOT resuelta) THEN
        UPDATE notificacion SET stock_actual = NEW.stock_actual, stock_minimo = NEW.stock_minimo
         WHERE id_producto = NEW.id_producto AND tipo = t AND NOT resuelta;
        RETURN NEW;
    END IF;
    UPDATE notificacion SET resuelta = TRUE WHERE id_producto = NEW.id_producto AND NOT resuelta;
    INSERT INTO notificacion (id_producto, tipo, mensaje, stock_actual, stock_minimo)
    VALUES (NEW.id_producto, t,
            CASE WHEN t = 'agotado'
                 THEN format('Hay que comprar más de %s (%s): está agotado.', NEW.nombre, NEW.codigo)
                 ELSE format('Hay que comprar más de %s (%s): quedan %s y el mínimo es %s.', NEW.nombre, NEW.codigo, NEW.stock_actual, NEW.stock_minimo) END,
            NEW.stock_actual, NEW.stock_minimo);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_notificar_stock ON producto;
CREATE TRIGGER trg_notificar_stock AFTER INSERT OR UPDATE OF stock_actual, stock_minimo ON producto
    FOR EACH ROW EXECUTE FUNCTION fn_notificar_stock();

-- Avisos de lo que ya está en el mínimo o agotado al actualizar la base de datos
UPDATE producto SET stock_actual = stock_actual
 WHERE stock_actual <= stock_minimo
   AND NOT EXISTS (SELECT 1 FROM notificacion n WHERE n.id_producto = producto.id_producto AND NOT n.resuelta);
