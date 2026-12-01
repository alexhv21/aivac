/* Formulario de refacción: marca con lista (más «Otra…») y compatibilidad como lista de vehículos. */
(function () {
  'use strict';
  var $ = function (i) { return document.getElementById(i); };
  var MAX = 1000;

  // --- marca ---
  var sel = $('marca_sel'), txt = $('marca');
  sel.addEventListener('change', function () {
    if (sel.value === '__otra') { txt.style.display = ''; txt.value = ''; txt.focus(); }
    else { txt.style.display = 'none'; txt.value = sel.value; AIVAC.mostrar(txt, ''); }
  });
  if (sel.value !== '__otra' && sel.value) txt.value = sel.value;

  // --- compatibilidad ---
  var items = ($('compatibilidad').value || '').split(';').map(function (x) { return x.trim(); }).filter(Boolean);
  var marca = $('cv_marca'), modelo = $('cv_modelo'), desde = $('cv_desde'), hasta = $('cv_hasta'), uni = $('cv_universal');
  var hoy = new Date().getFullYear() + 1;
  function opciones(s, ini, fin, rotulo) {
    s.innerHTML = '<option value="">' + rotulo + '</option>';
    for (var a = fin; a >= ini; a--) s.insertAdjacentHTML('beforeend', '<option>' + a + '</option>');
  }
  opciones(desde, 1980, hoy, 'Año desde'); opciones(hasta, 1980, hoy, 'Año hasta');
  marca.addEventListener('change', function () {
    modelo.innerHTML = '<option value="">Modelo…</option>';
    (window.VEHICULOS[marca.value] || []).forEach(function (m) { modelo.insertAdjacentHTML('beforeend', '<option>' + m + '</option>'); });
    modelo.disabled = !marca.value; desde.disabled = hasta.disabled = true; desde.value = hasta.value = '';
  });
  modelo.addEventListener('change', function () { desde.disabled = hasta.disabled = !modelo.value; });

  function guardar() { $('compatibilidad').value = items.join('; '); }
  function pintar() {
    var c = $('cv_lista'); c.innerHTML = '';
    items.forEach(function (t, i) {
      var s = document.createElement('span'); s.className = 'chip'; s.textContent = t + ' ';
      var b = document.createElement('button'); b.type = 'button'; b.setAttribute('data-libre', '1'); b.textContent = '×';
      b.title = 'Quitar'; b.addEventListener('click', function () { items.splice(i, 1); pintar(); });
      s.appendChild(b); c.appendChild(s);
    });
    uni.checked = items.indexOf('Universal') >= 0;
    guardar();
  }
  function aviso(m) { var e = $('compatibilidad-err'); e.textContent = m; e.style.display = m ? 'block' : 'none'; }
  $('cv_add').addEventListener('click', function () {
    aviso('');
    if (!marca.value || !modelo.value) { aviso('Elija la marca y el modelo del vehículo.'); return; }
    var d = desde.value, h = hasta.value, rango = '';
    if (d && h && Number(d) > Number(h)) { aviso('El año inicial no puede ser mayor que el final.'); return; }
    if (d && h) rango = d === h ? ' ' + d : ' ' + d + '-' + h; else if (d) rango = ' ' + d + ' en adelante'; else if (h) rango = ' hasta ' + h;
    var t = marca.value + ' ' + modelo.value + rango;
    if (items.indexOf(t) >= 0) { aviso('Ese vehículo ya está en la lista.'); return; }
    if ((items.concat([t])).join('; ').length > MAX) { aviso('La lista de compatibilidad es demasiado larga.'); return; }
    items = items.filter(function (x) { return x !== 'Universal'; }); items.push(t); pintar();
    modelo.value = desde.value = hasta.value = '';
  });
  uni.addEventListener('change', function () { items = uni.checked ? ['Universal'] : []; pintar(); });
  pintar();
})();
