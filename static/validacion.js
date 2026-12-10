/* Validación de formularios AIVAC, campo por campo.
 *
 * - Mientras se escribe se bloquean los caracteres no permitidos (por ejemplo, letras en un teléfono).
 * - Al salir de un campo se valida; si está mal, se muestra el aviso debajo y no se puede avanzar:
 *   al intentar pasar a un campo posterior (con Tab, Enter o el ratón) el cursor regresa al primer campo
 *   obligatorio o inválido.
 * - Al guardar se revisa todo otra vez. El servidor repite las mismas reglas (validar.py).
 *
 * Uso: <form class="validar"> con inputs que tengan data-v="tipo" (nombre, texto, marca, telefono, correo,
 * placas, codigo, entero, importe, libre, usuario), data-et="Etiqueta del campo" y, según el tipo,
 * required, minlength, maxlength, data-min y data-max.
 */
(function () {
  'use strict';
  var LETRAS = 'A-Za-zÁÉÍÓÚÜÑáéíóúüñ';
  var RE = {
    texto: new RegExp('^[' + LETRAS + '0-9][' + LETRAS + "0-9 .,'&()/\\-]*$"),
    ubicacion: new RegExp('^[' + LETRAS + '0-9][' + LETRAS + '0-9 ./\\-]*$'),
    correo: /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$/,
    placas: /^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]+(-[A-Z0-9]+)*$/,
    codigo: /^[A-Z0-9][A-Z0-9._\-]*$/,
    marca: new RegExp('^[' + LETRAS + '][' + LETRAS + ' .\\-]*$'),
    usuario: /^[A-Za-z0-9._\-]+$/
  };
  // caracteres que se eliminan al escribir, por tipo
  var FILTRO = {
    nombre: new RegExp("[^" + LETRAS + "0-9 .,'&()/\\-]", 'g'),
    texto: new RegExp("[^" + LETRAS + "0-9 .,'&()/\\-]", 'g'),
    ubicacion: new RegExp('[^' + LETRAS + '0-9 ./\\-]', 'g'),
    marca: new RegExp('[^' + LETRAS + ' .\\-]', 'g'),
    telefono: /[^0-9]/g,
    entero: /[^0-9]/g,
    placas: /[^A-Za-z0-9\-]/g,
    codigo: /[^A-Za-z0-9._\-]/g,
    usuario: /[^A-Za-z0-9._\-]/g,
    correo: /[^A-Za-z0-9._%+\-@]/g,
    libre: /[<>]/g
  };

  function tipoDe(el) { return el.getAttribute('data-v') || ''; }
  function etiqueta(el) {
    if (el.getAttribute('data-et')) return el.getAttribute('data-et');
    var l = el.id && document.querySelector('label[for="' + el.id + '"]');
    return l ? l.textContent.trim() : 'Este campo';
  }
  function num(el, attr) { var v = el.getAttribute(attr); return v === null || v === '' ? null : Number(v); }

  function filtrar(el) {
    var t = tipoDe(el), v = el.value, orig = v;
    if (t === 'importe') {
      v = v.replace(/[^0-9.]/g, '');
      var p = v.split('.');
      if (p.length > 1) v = p[0] + '.' + p.slice(1).join('').slice(0, 2);
    } else if (FILTRO[t]) {
      v = v.replace(FILTRO[t], '');
    }
    if (t === 'placas' || t === 'codigo') v = v.toUpperCase();
    if (t === 'correo') v = v.toLowerCase();
    if (t === 'nombre' || t === 'texto' || t === 'marca') v = v.replace(/^\s+/, '').replace(/ {2,}/g, ' ');
    var max = el.maxLength > 0 ? el.maxLength : 0;
    if (max && v.length > max) v = v.slice(0, max);
    if (v !== orig) { el.value = v; return true; }
    return false;
  }

  function error(el) {
    var t = tipoDe(el), v = (el.value || '').trim(), et = etiqueta(el);
    var oblig = el.required || el.getAttribute('data-oblig') === '1';
    if (el.tagName === 'SELECT') return (oblig && !el.value) ? 'Seleccione ' + et.toLowerCase() + '.' : '';
    if (!v) return oblig ? 'Es obligatorio capturar ' + et.charAt(0).toLowerCase() + et.slice(1) + '.' : '';
    var min = el.minLength > 0 ? el.minLength : 0;
    if (t === 'nombre' || t === 'texto') {
      if (v.length < min) return et + ' debe tener al menos ' + min + ' caracteres.';
      if (!RE.texto.test(v)) return et + ' contiene caracteres no permitidos.';
      if (t === 'nombre' && (v.match(new RegExp('[' + LETRAS + ']', 'g')) || []).length < 2) return et + ' debe contener letras.';
    } else if (t === 'marca') {
      if (v.length < min) return et + ' debe tener al menos ' + min + ' caracteres.';
      if (!RE.marca.test(v) || (v.match(new RegExp('[' + LETRAS + ']', 'g')) || []).length < 2) return et + ' solo puede llevar letras (por ejemplo Nissan o Mercedes-Benz); no use números ni símbolos.';
      if (new RegExp('([' + LETRAS + '])\\1\\1', 'i').test(v)) return et + ' no parece válida: tiene la misma letra repetida tres veces seguidas.';
    } else if (t === 'ubicacion') {
      if (!RE.ubicacion.test(v)) return et + ' contiene caracteres no permitidos.';
    } else if (t === 'telefono') {
      if (v.length !== 10) return et + ' debe tener exactamente 10 dígitos (lleva ' + v.length + ').';
    } else if (t === 'correo') {
      if (!RE.correo.test(v)) return et + ' no es válido (ejemplo: nombre@dominio.com).';
    } else if (t === 'placas') {
      if (v.length < 5) return et + ' deben tener al menos 5 caracteres.';
      if (!RE.placas.test(v.toUpperCase())) return et + ' no tienen un formato válido: letras, números y guiones, con al menos una letra y un número (ejemplo: ABC-123-D).';
    } else if (t === 'codigo') {
      if (v.length < 3) return et + ' debe tener al menos 3 caracteres.';
      if (!RE.codigo.test(v.toUpperCase())) return et + ' no es válido.';
    } else if (t === 'usuario') {
      if (!RE.usuario.test(v)) return et + ' no es válido.';
    } else if (t === 'entero') {
      var n = Number(v), mn = num(el, 'data-min'), mx = num(el, 'data-max');
      if (mn !== null && n < mn) return et + ' debe ser al menos ' + mn.toLocaleString('es-MX') + '.';
      if (mx !== null && n > mx) return et + ' no puede ser mayor a ' + mx.toLocaleString('es-MX') + '.';
    } else if (t === 'importe') {
      if (!/^[0-9]+(\.[0-9]{1,2})?$/.test(v)) return et + ' debe ser un importe válido (máximo dos decimales).';
      var n2 = Number(v), mn2 = num(el, 'data-min'), mx2 = num(el, 'data-max');
      if (mn2 !== null && n2 < mn2) return et + ' debe ser al menos $' + mn2.toFixed(2) + '.';
      if (mx2 !== null && n2 > mx2) return et + ' no puede ser mayor a $' + mx2.toLocaleString('es-MX') + '.';
    }
    if (t === 'texto' || t === 'nombre' || t === 'libre') {
      if (min && v.length < min) return et + ' debe tener al menos ' + min + ' caracteres.';
    }
    var extra = el.__regla && el.__regla(el);
    return extra || '';
  }

  function mostrar(el, msg) {
    var id = (el.id || el.name) + '-err', aviso = document.getElementById(id);
    if (!aviso) {
      aviso = document.createElement('div');
      aviso.id = id; aviso.className = 'err-campo'; aviso.setAttribute('role', 'alert');
      el.parentNode.insertBefore(aviso, el.nextSibling);
    }
    aviso.textContent = msg || '';
    aviso.style.display = msg ? 'block' : 'none';
    el.classList.toggle('invalido', !!msg);
    el.setAttribute('aria-invalid', msg ? 'true' : 'false');
  }

  function campos(form) {
    return Array.prototype.filter.call(form.querySelectorAll('input,select,textarea'), function (e) {
      return !e.disabled && e.type !== 'hidden' && e.type !== 'checkbox' && e.type !== 'submit' && e.type !== 'button' &&
             e.getAttribute('data-v') !== 'off';
    });
  }

  function primerInvalido(form, hasta) {
    var lista = campos(form);
    for (var i = 0; i < lista.length && lista[i] !== hasta; i++) {
      var m = error(lista[i]);
      if (m) return {el: lista[i], msg: m};
    }
    return null;
  }

  function activar(form) {
    var regresando = false;
    campos(form).forEach(function (el) {
      if (el.tagName !== 'SELECT') el.setAttribute('autocomplete', el.getAttribute('autocomplete') || 'off');
      var t = tipoDe(el);
      if (t === 'telefono') { el.setAttribute('inputmode', 'numeric'); }
      if (t === 'entero') { el.setAttribute('inputmode', 'numeric'); }
      if (t === 'importe') { el.setAttribute('inputmode', 'decimal'); }
      el.addEventListener('input', function () {
        var cambio = filtrar(el);
        if (cambio) mostrar(el, 'Carácter no permitido en este campo.');
        else if (el.classList.contains('invalido')) mostrar(el, error(el));
      });
      el.addEventListener('change', function () { mostrar(el, error(el)); });
      el.addEventListener('blur', function () {
        if (t === 'nombre' || t === 'texto') el.value = el.value.trim().replace(/ {2,}/g, ' ');
        mostrar(el, error(el));
      });
    });
    // No se puede saltar un campo pendiente: al entrar a uno posterior se regresa al primero que falte.
    form.addEventListener('focusin', function (ev) {
      var el = ev.target;
      if (regresando || campos(form).indexOf(el) < 0) return;
      var p = primerInvalido(form, el);
      if (p) {
        regresando = true;
        mostrar(p.el, p.msg);
        setTimeout(function () { p.el.focus(); regresando = false; }, 0);
      }
    });
    form.addEventListener('submit', function (ev) {
      var p = primerInvalido(form, null);
      if (p) { ev.preventDefault(); mostrar(p.el, p.msg); p.el.focus(); return; }
      var b = form.querySelector('button[type=submit]:not([data-libre])');
      if (b) setTimeout(function () { b.disabled = true; }, 0);   // evita doble envío
    });
  }

  window.AIVAC = {error: error, mostrar: mostrar, filtrar: filtrar, activar: activar};
  document.addEventListener('DOMContentLoaded', function () {
    Array.prototype.forEach.call(document.querySelectorAll('form.validar'), activar);
    var primero = document.querySelector('form.validar [autofocus]');
    if (primero) primero.focus();
  });
})();
