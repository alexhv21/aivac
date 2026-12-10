/* Ventana emergente de existencias: cuando una refacción llega al stock mínimo o se agota, avisa que hay que comprar más.
 * Se revisa al abrir cada pantalla (así sale justo después de una venta) y cada 20 segundos por si otra persona vendió.
 * Se queda en pantalla hasta pulsar «Entendido». */
(function () {
  'use strict';
  var fondo = null, vistos = [];
  function txt(tag, texto, clase) {
    var e = document.createElement(tag); e.textContent = texto; if (clase) e.className = clase; return e;
  }
  function cerrar() {
    if (!fondo) return;
    var ids = vistos.join(',');
    fondo.remove(); fondo = null; vistos = [];
    document.removeEventListener('keydown', teclado);
    if (ids) fetch('/alerta-stock/enterado', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: 'ids=' + encodeURIComponent(ids) }).catch(function () {});
  }
  function teclado(ev) { if (ev.key === 'Escape') cerrar(); }
  function mostrar(j) {
    var caja = document.createElement('div'); caja.className = 'modal-caja';
    caja.setAttribute('role', 'alertdialog'); caja.setAttribute('aria-modal', 'true'); caja.setAttribute('aria-labelledby', 'alerta-titulo');
    var h = txt('h2', 'Hay que comprar más producto'); h.id = 'alerta-titulo'; caja.appendChild(h);
    caja.appendChild(txt('p', 'Estas refacciones se agotaron o llegaron al stock mínimo (' + j.minimo + ' piezas):'));
    var ul = document.createElement('ul');
    vistos = [];
    j.alertas.forEach(function (a) {
      vistos.push(a.id);
      var li = document.createElement('li');
      li.appendChild(txt('b', a.nombre + ' (' + a.codigo + ')'));
      li.appendChild(document.createTextNode(a.agotado ? 'AGOTADO: no queda ninguna pieza. Se necesita comprar más.'
        : 'Quedan ' + a.existencia + ' (mínimo ' + a.minimo + '). Se necesita comprar más.'));
      ul.appendChild(li);
    });
    caja.appendChild(ul);
    var acc = document.createElement('div'); acc.className = 'modal-acciones';
    var ir = txt('a', 'Registrar compra', 'boton sec'); ir.href = j.compras; acc.appendChild(ir);
    var ok = txt('button', 'Entendido'); ok.type = 'button'; ok.onclick = cerrar; acc.appendChild(ok);
    caja.appendChild(acc);
    if (fondo) fondo.remove();
    fondo = document.createElement('div'); fondo.className = 'modal-fondo'; fondo.appendChild(caja);
    document.body.appendChild(fondo);
    document.addEventListener('keydown', teclado);
    ok.focus();
  }
  function revisar() {
    fetch('/alerta-stock', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.alertas.length) return;
      var nuevos = j.alertas.map(function (a) { return a.id; }).join(',');
      if (!fondo || nuevos !== vistos.join(',')) mostrar(j);
    }).catch(function () {});
  }
  revisar(); setInterval(revisar, 20000);
})();
